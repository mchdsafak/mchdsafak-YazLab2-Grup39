"""Kafka'daki trafik verisini 10 saniyelik pencerelerde işler.

traffic.raw      -> pencere göstergeleri -> traffic.metrics (Kafka) + traffic_metrics (ClickHouse)
traffic.applied  -> uygulanan kararlar   -> signal_decisions (ClickHouse)
Akışın hızı      -> stream_progress (ClickHouse)

Sinyal kararı burada verilmez; onu control/decision_service.py verir.
Bütün ayarlar docker-compose.yml içindeki ortam değişkenlerinden gelir.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

from pyspark.sql import SparkSession
from pyspark.sql.functions import (avg, col, count, from_json, max as spark_max, max_by,
                                   struct, to_json, to_timestamp, window)
from pyspark.sql.streaming import StreamingQueryListener
from pyspark.sql.types import DoubleType, IntegerType, StringType, StructType

KAFKA_SERVERS = os.environ["KAFKA_BOOTSTRAP_SERVERS"]
RAW_TOPIC = os.environ["KAFKA_RAW_TOPIC"]
METRICS_TOPIC = os.environ["KAFKA_METRICS_TOPIC"]
APPLIED_TOPIC = os.environ["KAFKA_APPLIED_TOPIC"]
CLICKHOUSE_URL = os.environ["CLICKHOUSE_URL"]
CLICKHOUSE_DB = os.environ["CLICKHOUSE_DB"]
CLICKHOUSE_USER = os.environ["CLICKHOUSE_USER"]
CLICKHOUSE_PASSWORD = os.environ["CLICKHOUSE_PASSWORD"]
WINDOW_DURATION = os.environ["WINDOW_DURATION"]
WATERMARK_DELAY = os.environ["WATERMARK_DELAY"]
CHECKPOINT_DIR = os.environ["CHECKPOINT_DIR"]

RAW_SCHEMA = (
    StructType()
    .add("run_id", StringType())
    .add("junction_id", StringType())
    .add("approach", StringType())
    .add("produced_at", StringType())
    .add("signal_plan", StringType())
    .add("vehicle_count", IntegerType())
    .add("queue_length", IntegerType())
    .add("mean_speed", DoubleType())
    .add("mean_waiting_time", DoubleType())
    .add("occupancy", DoubleType())
)


def insert_clickhouse(table: str, lines: list) -> None:
    """JSON satırlarını tabloya ekler."""
    url = f"{CLICKHOUSE_URL}/?" + urllib.parse.urlencode({
        "database": CLICKHOUSE_DB,
        "query": f"INSERT INTO {table} FORMAT JSONEachRow",
        "date_time_input_format": "best_effort",  # ISO 8601 zamanlar
        "input_format_skip_unknown_fields": 1,
    })
    request = urllib.request.Request(url, data="\n".join(lines).encode("utf-8"), headers={
        "X-ClickHouse-User": CLICKHOUSE_USER, "X-ClickHouse-Key": CLICKHOUSE_PASSWORD})
    try:
        with urllib.request.urlopen(request, timeout=10):
            pass
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"ClickHouse: {error.read().decode('utf-8', 'replace')}") from error


def read_topic(spark: SparkSession, topic: str):
    return (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", KAFKA_SERVERS)
        .option("subscribe", topic)
        .option("startingOffsets", "latest")
        .option("failOnDataLoss", "false")  # Kafka sıfırlanırsa akış durmasın
        .load()
        .selectExpr("CAST(value AS STRING) AS json")
    )


def window_metrics(raw):
    """Kavşak, kol ve pencere başına ortalama göstergeler."""
    events = (
        raw.select(from_json("json", RAW_SCHEMA).alias("d")).select("d.*")
        .withColumn("event_time", to_timestamp("produced_at"))
        .filter(col("junction_id").isNotNull() & col("event_time").isNotNull())
    )
    return (
        events.withWatermark("event_time", WATERMARK_DELAY)
        .groupBy("run_id", "junction_id", "approach", window("event_time", WINDOW_DURATION))
        .agg(
            spark_max("event_time").alias("last_produced_at"),
            count("*").alias("record_count"),
            max_by("signal_plan", "event_time").alias("signal_plan"),
            avg("vehicle_count").alias("avg_vehicle_count"),
            avg("queue_length").alias("avg_queue_length"),
            avg("mean_speed").alias("avg_speed"),  # araç yokken null; ortalamaya girmez
            avg("mean_waiting_time").alias("avg_waiting_time"),
            avg("occupancy").alias("avg_occupancy"),
        )
        .withColumn("window_start", col("window.start"))
        .withColumn("window_end", col("window.end"))
        .drop("window")
    )


def write_metrics(batch, batch_id: int) -> None:
    # JSON'u Spark üretir; satırları Python'dan geri göndermek her gruba ~1 sn ekliyordu
    messages = batch.select(
        col("junction_id").alias("key"),
        to_json(struct("*"), {"ignoreNullFields": "false"}).alias("value"),
    ).coalesce(1).persist()
    try:
        # Önce Kafka: karar servisi veritabanını beklemesin
        (
            messages.write.format("kafka")
            .option("kafka.bootstrap.servers", KAFKA_SERVERS)
            .option("topic", METRICS_TOPIC)
            .save()
        )
        lines = [row["value"] for row in messages.collect()]
    finally:
        messages.unpersist()
    if lines:
        insert_clickhouse("traffic_metrics", lines)


def write_applied(batch, batch_id: int) -> None:
    lines = [row["json"] for row in batch.collect()]
    if lines:
        insert_clickhouse("signal_decisions", lines)


class ProgressListener(StreamingQueryListener):
    """traffic.raw akışının işleme hızını kaydeder."""

    def onQueryStarted(self, event) -> None:
        pass

    def onQueryProgress(self, event) -> None:
        progress = event.progress
        if progress.name != "metrics" or not progress.numInputRows:
            return
        try:
            insert_clickhouse("stream_progress", [json.dumps({
                "batch_time": progress.timestamp,
                "batch_id": progress.batchId,
                "input_rows": progress.numInputRows,
                "input_rows_per_second": progress.inputRowsPerSecond,
                "processed_rows_per_second": progress.processedRowsPerSecond,
                "batch_duration_ms": progress.batchDuration,
            })])
        except (OSError, RuntimeError) as error:
            print(f"Akış hızı kaydedilemedi: {error}", flush=True)

    def onQueryIdle(self, event) -> None:
        pass

    def onQueryTerminated(self, event) -> None:
        pass


def main() -> None:
    spark = (
        SparkSession.builder.appName("TrafficStructuredStreaming")
        .config("spark.sql.shuffle.partitions", os.environ["SHUFFLE_PARTITIONS"])
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    spark.streams.addListener(ProgressListener())

    (
        window_metrics(read_topic(spark, RAW_TOPIC)).writeStream
        .queryName("metrics").outputMode("update").foreachBatch(write_metrics)
        .option("checkpointLocation", f"{CHECKPOINT_DIR}/metrics").start()
    )
    (
        read_topic(spark, APPLIED_TOPIC).writeStream
        .queryName("applied").foreachBatch(write_applied)
        .option("checkpointLocation", f"{CHECKPOINT_DIR}/applied").start()
    )
    # Biri durursa program hatayla kapanır; Compose yeniden başlatır
    spark.streams.awaitAnyTermination()


if __name__ == "__main__":
    main()
