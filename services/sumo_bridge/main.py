"""SUMO köprüsü: TraCI bağlantısının tek sahibi.

Her simülasyon saniyesinde kavşak verisini Kafka'ya (TOPIC_RAW) yazar,
karar servisinden gelen plan değişikliklerini (TOPIC_CONTROL) SUMO'da uygular.
"""
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import clickhouse_connect
import traci
import yaml
from confluent_kafka import OFFSET_END, Consumer, Producer, TopicPartition

import summary

ROOT = Path(os.environ.get("APP_ROOT", "/app"))
sys.path.insert(0, str(ROOT / "sumo" / "scenarios"))
from build_scenario import build  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("sumo-bridge")

GROUPS = {"main": "main_edges", "side": "side_edges"}


def env(name):
    """Zorunlu ortam değişkeni; değerler .env dosyasından gelir."""
    if not os.environ.get(name):
        sys.exit(f"Eksik ortam değişkeni: {name}")
    return os.environ[name]


def now_ms():
    return time.time_ns() // 1_000_000


def to_dt(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc)


class ControlListener:
    """TOPIC_CONTROL'ü okur; yalnızca bu koşuya ait komutları döndürür."""

    def __init__(self, bootstrap, topic, run_id):
        self.run_id = run_id
        self.consumer = Consumer({"bootstrap.servers": bootstrap, "group.id": f"sumo-bridge-{run_id}",
                                  "enable.auto.commit": False})
        meta = self.consumer.list_topics(topic, timeout=30).topics[topic]
        if meta.error:
            sys.exit(f"Topic okunamadı: {topic}: {meta.error}")
        # Yalnızca bu andan sonraki kararlar geçerlidir.
        self.consumer.assign([TopicPartition(topic, p, OFFSET_END) for p in meta.partitions])

    def poll(self):
        while (msg := self.consumer.poll(0)) is not None:
            if msg.error():
                log.warning("Kontrol topic'i: %s", msg.error())
                continue
            cmd = json.loads(msg.value())
            if cmd["run_id"] == self.run_id:
                yield cmd


class Bridge:
    def __init__(self):
        self.scenario, self.mode = env("SCENARIO"), env("CONTROL_MODE")
        if self.mode not in ("fixed", "adaptive"):
            sys.exit(f"CONTROL_MODE fixed ya da adaptive olmalı: {self.mode}")
        self.seed = int(env("SEED"))
        self.duration, self.speed = int(env("SIM_DURATION")), float(env("SIM_SPEED"))
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        self.run_id = os.environ.get("RUN_ID") or f"{self.scenario}-{self.mode}-s{self.seed}-{stamp}"
        self.out = ROOT / "results" / "raw" / self.run_id

        self.net = yaml.safe_load((ROOT / "config" / "network.yaml").read_text(encoding="utf-8"))
        self.scenarios = yaml.safe_load((ROOT / "config" / "scenarios.yaml").read_text(encoding="utf-8"))
        control = yaml.safe_load(Path(env("THRESHOLDS_FILE")).read_text(encoding="utf-8"))["control"]
        self.plans = set(control["plans"])
        initial = control["default_plan"]
        if self.mode == "fixed":
            initial = os.environ.get("FIXED_PLAN") or initial
        if initial not in self.plans:
            sys.exit(f"Bilinmeyen plan: {initial}")
        self.initial_plan = initial
        self.plan = {k: initial for k in self.net["intersections"]}

        self.raw_topic = env("TOPIC_RAW")
        self.producer = Producer({"bootstrap.servers": env("KAFKA_BOOTSTRAP"), "linger.ms": 5})
        self.control = ControlListener(env("KAFKA_BOOTSTRAP"), env("TOPIC_CONTROL"), self.run_id)
        self.db = clickhouse_connect.get_client(
            host=env("CLICKHOUSE_HOST"), port=8123, database=env("CLICKHOUSE_DB"),
            username=env("CLICKHOUSE_USER"), password=env("CLICKHOUSE_PASSWORD"))
        self.queue_sum = 0
        self.failed_deliveries = 0

    # --- SUMO ---
    def start_sumo(self):
        self.out.mkdir(parents=True, exist_ok=True)
        trips, closures = build(self.scenarios, self.scenario, self.seed, self.out)
        additional = [str(ROOT / self.net["plans_file"])] + ([str(closures)] if closures else [])
        traci.start(["sumo", "-n", str(ROOT / self.net["net_file"]), "-r", str(trips),
                     "-a", ",".join(additional), "--seed", str(self.seed),
                     "--tripinfo-output", str(self.out / "tripinfo.xml"),
                     "--tripinfo-output.write-unfinished",
                     "--no-step-log", "--no-warnings", "--duration-log.disable"])
        for key, k in self.net["intersections"].items():
            traci.trafficlight.setProgram(k["tls_id"], self.plan[key])

    @staticmethod
    def read_approach(edge, group):
        return {"edge": edge, "group": group,
                "vehicles": traci.edge.getLastStepVehicleNumber(edge),
                "queue": traci.edge.getLastStepHaltingNumber(edge),
                "waiting_time": round(traci.edge.getWaitingTime(edge), 1),   # araçların toplamı, sn
                "speed": round(traci.edge.getLastStepMeanSpeed(edge), 3),    # m/sn
                "occupancy": round(100 * traci.edge.getLastStepOccupancy(edge), 2)}  # %

    def publish(self, sim_time):
        for key, k in self.net["intersections"].items():
            approaches = [self.read_approach(e, g) for g, field in GROUPS.items() for e in k[field]]
            self.queue_sum += sum(a["queue"] for a in approaches)
            record = {"run_id": self.run_id, "scenario": self.scenario, "control_mode": self.mode,
                      "seed": self.seed, "intersection": key, "sim_time": sim_time,
                      "plan": self.plan[key], "approaches": approaches, "produced_at": now_ms()}
            self.producer.produce(self.raw_topic, key=f"{self.run_id}|{key}",
                                  value=json.dumps(record), callback=self.on_delivery)
        self.producer.poll(0)

    def on_delivery(self, err, _msg):
        if err:
            self.failed_deliveries += 1
            log.error("Kafka'ya yazılamadı: %s", err)

    # --- Kontrol ---
    def apply_commands(self, sim_time):
        for cmd in self.control.poll():
            key, new = cmd["intersection"], cmd["plan"]
            if self.mode != "adaptive" or key not in self.plan or new not in self.plans:
                log.warning("Geçersiz komut yok sayıldı: %s", cmd)
                continue
            old = self.plan[key]
            if new == old:
                continue
            tls = self.net["intersections"][key]["tls_id"]
            # Planların faz sırası aynıdır; aynı fazdan devam edilir, sarı ışık atlanmaz.
            phase = traci.trafficlight.getPhase(tls)
            traci.trafficlight.setProgram(tls, new)
            traci.trafficlight.setPhase(tls, phase)
            applied = now_ms()
            self.plan[key] = new
            log.info("t=%.0f %s: %s -> %s (%s), gecikme %d ms", sim_time, key, old, new,
                     cmd["reason"], applied - cmd["produced_at"])
            self.save_change(cmd, old, sim_time, applied)

    def save_change(self, cmd, old, sim_time, applied):
        try:
            self.db.insert("plan_changes", [[
                self.run_id, self.scenario, self.seed, cmd["intersection"], sim_time, old, cmd["plan"],
                cmd["reason"], to_dt(cmd["produced_at"]), to_dt(cmd["processed_at"]),
                to_dt(cmd["decided_at"]), to_dt(applied)]],
                column_names=["run_id", "scenario", "seed", "intersection", "sim_time", "old_plan",
                              "new_plan", "reason", "produced_at", "processed_at", "decided_at", "applied_at"])
        except Exception as exc:  # kayıt hatası simülasyonu durdurmaz
            log.error("Plan değişikliği kaydedilemedi: %s", exc)

    def run(self):
        log.info("Koşu %s başlıyor (%d sn, %gx hız)", self.run_id, self.duration, self.speed)
        self.start_sumo()
        start, behind = time.monotonic(), 0
        try:
            for step in range(1, self.duration + 1):
                self.apply_commands(step - 1)
                traci.simulationStep()
                self.publish(float(step))
                delay = start + step / self.speed - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
                else:
                    behind += 1
                if step % 300 == 0:
                    log.info("t=%d planlar=%s", step, self.plan)
        finally:
            traci.close()
            self.producer.flush(10)
        if behind > self.duration * 0.05:
            log.warning("%d adım gerçek zamanın gerisinde kaldı; SIM_SPEED düşürülebilir", behind)
        result = {"run_id": self.run_id, "scenario": self.scenario, "control_mode": self.mode,
                  "seed": self.seed, "initial_plan": self.initial_plan, "duration": self.duration,
                  "mean_queue": round(self.queue_sum / self.duration, 3),
                  "steps_behind": behind, "failed_deliveries": self.failed_deliveries,
                  **summary.from_tripinfo(self.out / "tripinfo.xml")}
        (self.out / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        log.info("Koşu bitti: %s", json.dumps(result))


if __name__ == "__main__":
    Bridge().run()
