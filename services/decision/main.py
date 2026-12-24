"""Karar servisi: TOPIC_METRICS'i okur, eşik kurallarını uygular, plan komutunu TOPIC_CONTROL'e yazar.

SUMO'ya doğrudan bağlanmaz; planı sumo-bridge uygular.
"""
import json
import logging
import os
import sys
import time
from pathlib import Path

import yaml
from confluent_kafka import Consumer, Producer

from rules import IntersectionRules

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("decision")
READY_FILE = Path(os.environ.get("READY_FILE", "/tmp/ready"))


def env(name):
    """Zorunlu ortam değişkeni; değerler .env dosyasından gelir."""
    if not os.environ.get(name):
        sys.exit(f"Eksik ortam değişkeni: {name}")
    return os.environ[name]


def main():
    thresholds = yaml.safe_load(Path(env("THRESHOLDS_FILE")).read_text(encoding="utf-8"))
    control_topic, bootstrap = env("TOPIC_CONTROL"), env("KAFKA_BOOTSTRAP")
    producer = Producer({"bootstrap.servers": bootstrap, "linger.ms": 0})
    consumer = Consumer({"bootstrap.servers": bootstrap, "group.id": "decision-service",
                         "auto.offset.reset": "latest"})
    consumer.subscribe([env("TOPIC_METRICS")], on_assign=lambda *_: READY_FILE.touch())
    rules = {}  # (run_id, kavşak) -> IntersectionRules
    log.info("Karar servisi hazır: %s", thresholds["control"])

    def on_delivery(err, _msg):
        if err:
            log.error("Komut Kafka'ya yazılamadı: %s", err)

    try:
        while True:
            producer.poll(0)
            msg = consumer.poll(0.2)
            if msg is None:
                continue
            if msg.error():
                log.warning("Kafka: %s", msg.error())
                continue
            m = json.loads(msg.value())
            if m["control_mode"] != "adaptive":
                continue  # sabit kontrolde karar üretilmez
            key = (m["run_id"], m["intersection"])
            decision = rules.setdefault(key, IntersectionRules(thresholds)).update(m)
            if decision is None:
                continue
            plan, reason = decision
            command = {"run_id": m["run_id"], "intersection": m["intersection"], "plan": plan,
                       "reason": reason, "produced_at": m["produced_at"],
                       "processed_at": m["processed_at"], "decided_at": time.time_ns() // 1_000_000}
            producer.produce(control_topic, key="|".join(key), value=json.dumps(command),
                             callback=on_delivery)
            log.info("%s %s t=%.0f -> %s | %s", *key, m["sim_time"], plan, reason)
    finally:
        consumer.close()
        producer.flush(5)


if __name__ == "__main__":
    main()
