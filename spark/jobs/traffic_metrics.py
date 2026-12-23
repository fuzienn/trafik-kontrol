"""Spark Structured Streaming işi: ham kavşak verisinden pencere bazlı göstergeler üretir.

TOPIC_RAW -> WINDOW_SECONDS'lik pencereler -> TOPIC_METRICS (karar servisi) + ClickHouse (dashboard).
Bu katman yalnızca analiz yapar; plan kararı vermez.
"""
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import clickhouse_connect
import yaml
from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.streaming import StreamingQueryListener


def env(name):
    """Zorunlu ortam değişkeni; değerler .env dosyasından gelir."""
    if not os.environ.get(name):
        sys.exit(f"Eksik ortam değişkeni: {name}")
    return os.environ[name]


RAW_SCHEMA = """
    run_id STRING, scenario STRING, control_mode STRING, seed INT, intersection STRING,
    sim_time DOUBLE, plan STRING, produced_at LONG,
    approaches ARRAY<STRUCT<edge: STRING, `group`: STRING, vehicles: INT, queue: INT,
                            waiting_time: DOUBLE, speed: DOUBLE, occupancy: DOUBLE>>
"""
KEYS = ["run_id", "scenario", "control_mode", "seed", "intersection"]
GROUPS = ("main", "side")
TIME_COLUMNS = ("window_start", "window_end", "produced_at", "processed_at")
READY_FILE = Path(os.environ.get("READY_FILE", "/tmp/ready"))


def clickhouse():
    return clickhouse_connect.get_client(
        host=env("CLICKHOUSE_HOST"), port=8123, database=env("CLICKHOUSE_DB"),
        username=env("CLICKHOUSE_USER"), password=env("CLICKHOUSE_PASSWORD"))


def per_step_columns(group):
    """Bir simülasyon adımında, bir yöndeki (ana/yan) yaklaşım yollarının toplamı."""
    own = f"filter(approaches, a -> a.`group` = '{group}')"
    return [
        F.expr(f"aggregate({own}, 0, (s, a) -> s + a.queue)").alias(f"{group}_q"),
        F.expr(f"aggregate({own}, 0, (s, a) -> s + a.vehicles)").alias(f"{group}_n"),
        F.expr(f"aggregate({own}, 0D, (s, a) -> s + a.waiting_time)").alias(f"{group}_w"),
        F.expr(f"aggregate({own}, 0D, (s, a) -> s + a.speed * a.vehicles)").alias(f"{group}_v"),
        F.expr(f"array_max(transform({own}, a -> a.speed))").alias(f"{group}_vfree"),
        F.expr(f"array_max(transform({own}, a -> a.occupancy))").alias(f"{group}_o"),
    ]


def window_aggregates(group):
    n = F.sum(f"{group}_n")
    return [
        F.avg(f"{group}_q").alias(f"{group}_queue"),
        # Araç başına ortalama; pencerede hiç araç yoksa bekleme 0, hız serbest akış hızıdır.
        F.when(n > 0, F.sum(f"{group}_w") / n).otherwise(0.0).alias(f"{group}_wait"),
        F.when(n > 0, F.sum(f"{group}_v") / n).otherwise(F.avg(f"{group}_vfree")).alias(f"{group}_speed"),
        F.avg(f"{group}_o").alias(f"{group}_occupancy"),
    ]


def level(group, levels):
    """Doluluk ve kuyruktan biri sınırı aşarsa bir üst seviyeye geçer."""
    occ, queue = F.col(f"{group}_occupancy"), F.col(f"{group}_queue")
    within = {name: (occ <= lim["max_occupancy"]) & (queue <= lim["max_queue"])
              for name, lim in levels.items()}
    return F.when(within["low"], "low").when(within["medium"], "medium").otherwise("high")


def build_metrics(raw, seconds, watermark, levels):
    parsed = (raw.select(F.from_json(F.col("value").cast("string"), RAW_SCHEMA).alias("r")).select("r.*")
              .where(F.col("run_id").isNotNull() & F.col("approaches").isNotNull())
              .withColumn("event_time", F.timestamp_millis("produced_at")))
    steps = parsed.select(*KEYS, "sim_time", "plan", "produced_at", "event_time",
                          *[c for g in GROUPS for c in per_step_columns(g)])
    agg = (steps.withWatermark("event_time", f"{watermark} seconds")
           .groupBy(*KEYS, F.window("event_time", f"{seconds} seconds").alias("w"))
           .agg(*[c for g in GROUPS for c in window_aggregates(g)],
                F.max("sim_time").alias("sim_time"),
                F.max(F.struct("sim_time", "plan")).getField("plan").alias("plan"),
                F.count("*").alias("records"),
                F.max("produced_at").alias("produced_at")))
    return (agg.withColumn("window_start", F.unix_millis("w.start"))
            .withColumn("window_end", F.unix_millis("w.end")).drop("w")
            .withColumn("main_level", level("main", levels))
            .withColumn("side_level", level("side", levels))
            .withColumn("level", F.expr(
                "CASE WHEN 'high' IN (main_level, side_level) THEN 'high' "
                "WHEN 'medium' IN (main_level, side_level) THEN 'medium' ELSE 'low' END")))


def make_writer(db, bootstrap, topic):
    def write(batch, _batch_id):
        # processed_at bir kez hesaplanır; Kafka ve ClickHouse aynı değeri görür.
        out = batch.withColumn("processed_at", F.lit(time.time_ns() // 1_000_000)).persist()
        try:
            (out.select(F.concat_ws("|", "run_id", "intersection").alias("key"),
                        F.to_json(F.struct(*out.columns)).alias("value"))
             .write.format("kafka").option("kafka.bootstrap.servers", bootstrap).option("topic", topic).save())
            rows = [r.asDict() for r in out.collect()]
            if rows:
                for r in rows:
                    for c in TIME_COLUMNS:
                        r[c] = datetime.fromtimestamp(r[c] / 1000, tz=timezone.utc)
                db.insert("intersection_metrics", [list(r.values()) for r in rows],
                          column_names=list(rows[0]))
        finally:
            out.unpersist()
    return write


class StatsListener(StreamingQueryListener):
    """Her mikro grubun kayıt sayısını ve işleme hızını stream_stats tablosuna yazar."""

    def __init__(self):
        self.db = clickhouse()

    def onQueryStarted(self, event):
        READY_FILE.touch()

    def onQueryProgress(self, event):
        p = event.progress
        try:
            self.db.insert("stream_stats", [[
                datetime.now(timezone.utc), p.batchId, p.numInputRows, p.inputRowsPerSecond or 0.0,
                p.processedRowsPerSecond or 0.0, p.durationMs.get("triggerExecution", 0)]],
                column_names=["ts", "batch_id", "input_rows", "input_rows_per_s",
                              "processed_rows_per_s", "batch_duration_ms"])
        except Exception as exc:  # istatistik hatası akışı durdurmaz
            print(f"stream_stats yazılamadı: {exc}", file=sys.stderr)

    def onQueryIdle(self, event):
        pass

    def onQueryTerminated(self, event):
        READY_FILE.unlink(missing_ok=True)


def main():
    levels = yaml.safe_load(Path(env("THRESHOLDS_FILE")).read_text(encoding="utf-8"))["density_levels"]
    bootstrap = env("KAFKA_BOOTSTRAP")
    READY_FILE.unlink(missing_ok=True)

    spark = SparkSession.builder.appName("trafik-gostergeleri").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    spark.streams.addListener(StatsListener())

    raw = (spark.readStream.format("kafka").option("kafka.bootstrap.servers", bootstrap)
           .option("subscribe", env("TOPIC_RAW")).option("startingOffsets", "earliest")
           .option("failOnDataLoss", "false").load())
    metrics = build_metrics(raw, int(env("WINDOW_SECONDS")), int(env("WATERMARK_SECONDS")), levels)
    (metrics.writeStream.outputMode("append")
     .foreachBatch(make_writer(clickhouse(), bootstrap, env("TOPIC_METRICS")))
     .option("checkpointLocation", env("CHECKPOINT_DIR"))
     .trigger(processingTime=env("TRIGGER_INTERVAL")).start().awaitTermination())


if __name__ == "__main__":
    main()
