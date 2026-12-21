import json
import os
import urllib.request
from pyspark.sql import SparkSession
from pyspark.sql.functions import avg, col, count, from_json, max as spark_max, to_timestamp, window
from pyspark.sql.types import DoubleType, IntegerType, StringType, StructType

KAFKA_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "traffic-kafka:9092")
RAW_TOPIC = os.getenv("KAFKA_RAW_TOPIC", "traffic.raw")
METRICS_TOPIC = os.getenv("KAFKA_METRICS_TOPIC", "traffic.metrics")
CLICKHOUSE_URL = os.getenv("CLICKHOUSE_URL", "http://traffic-clickhouse:8123")
CLICKHOUSE_DB = os.getenv("CLICKHOUSE_DB", "traffic_db")
CLICKHOUSE_USER = os.getenv("CLICKHOUSE_USER", "default")
CLICKHOUSE_PASSWORD = os.getenv("CLICKHOUSE_PASSWORD", "clickhouse123")
WINDOW_DURATION = os.getenv("WINDOW_DURATION", "10 seconds")
WATERMARK_DELAY = os.getenv("WATERMARK_DELAY", "30 seconds")

spark = SparkSession.builder.appName("TrafficStructuredStreaming").getOrCreate()
spark.sparkContext.setLogLevel("WARN")

raw_schema = (
    StructType()
    .add("run_id", StringType())
    .add("junction_id", StringType())
    .add("approach", StringType())
    .add("sim_time", DoubleType())
    .add("produced_at", StringType())
    .add("signal_plan", StringType())
    .add("signal_phase", IntegerType())
    .add("vehicle_count", IntegerType())
    .add("queue_length", IntegerType())
    .add("mean_speed", DoubleType())
    .add("mean_waiting_time", DoubleType())
    .add("occupancy", DoubleType())
)

raw_df = (
    spark.readStream.format("kafka")
    .option("kafka.bootstrap.servers", KAFKA_SERVERS)
    .option("subscribe", RAW_TOPIC)
    .option("startingOffsets", "latest")
    .load()
)

events_df = (
    raw_df.selectExpr("CAST(value AS STRING) AS json_str")
    .select(from_json(col("json_str"), raw_schema).alias("d"))
    .select(
        col("d.run_id").alias("run_id"),
        col("d.junction_id").alias("junction_id"),
        col("d.approach").alias("approach"),
        to_timestamp(col("d.produced_at")).alias("event_time"),
        col("d.vehicle_count").cast("double").alias("vehicle_count"),
        col("d.queue_length").cast("double").alias("queue_length"),
        col("d.mean_speed").cast("double").alias("mean_speed"),
        col("d.mean_waiting_time").cast("double").alias("mean_waiting_time"),
        col("d.occupancy").cast("double").alias("occupancy"),
    )
    .filter(col("junction_id").isNotNull() & col("event_time").isNotNull())
)

windowed_df = (
    events_df.withWatermark("event_time", WATERMARK_DELAY)
    .groupBy(
        col("run_id"),
        col("junction_id"),
        col("approach"),
        window(col("event_time"), WINDOW_DURATION),
    )
    .agg(
        spark_max("event_time").alias("last_produced_at"),
        count("*").alias("record_count"),
        avg("queue_length").alias("avg_queue_length"),
        avg("mean_speed").alias("avg_speed"),
        avg("mean_waiting_time").alias("avg_waiting_time"),
        avg("occupancy").alias("avg_occupancy"),
    )
    .select(
        col("run_id"),
        col("junction_id"),
        col("approach"),
        col("window.start").alias("window_start"),
        col("window.end").alias("window_end"),
        col("last_produced_at"),
        col("record_count").cast("int").alias("record_count"),
        col("avg_queue_length").cast("double").alias("avg_queue_length"),
        col("avg_speed").cast("double").alias("avg_speed"),
        col("avg_waiting_time").cast("double").alias("avg_waiting_time"),
        col("avg_occupancy").cast("double").alias("avg_occupancy"),
    )
)

def write_batch(batch_df, batch_id):
    rows = batch_df.collect()
    if not rows:
        return

    kafka_payloads = []
    ch_lines = []
    for r in rows:
        obj = {
            "run_id": r["run_id"] or "",
            "junction_id": r["junction_id"] or "",
            "approach": r["approach"] or "",
            "window_start": r["window_start"].isoformat() if r["window_start"] else "",
            "window_end": r["window_end"].isoformat() if r["window_end"] else "",
            "last_produced_at": r["last_produced_at"].isoformat() if r["last_produced_at"] else "",
            "record_count": int(r["record_count"] or 0),
            "avg_queue_length": float(r["avg_queue_length"] or 0.0),
            "avg_speed": float(r["avg_speed"] or 0.0),
            "avg_waiting_time": float(r["avg_waiting_time"] or 0.0),
            "avg_occupancy": float(r["avg_occupancy"] or 0.0),
        }
        kafka_payloads.append((obj["junction_id"], json.dumps(obj)))
        ch_lines.append(json.dumps(obj))

    ch_query = (
        f"INSERT INTO {CLICKHOUSE_DB}.traffic_metrics_windowed "
        "(run_id,junction_id,approach,window_start,window_end,last_produced_at,record_count,avg_queue_length,avg_speed,avg_waiting_time,avg_occupancy) "
        "FORMAT JSONEachRow"
    )
    url = f"{CLICKHOUSE_URL}/?query=" + urllib.parse.quote(ch_query)
    req = urllib.request.Request(url, data=("\n".join(ch_lines)).encode("utf-8"), method="POST")
    req.add_header("X-ClickHouse-User", CLICKHOUSE_USER)
    req.add_header("X-ClickHouse-Key", CLICKHOUSE_PASSWORD)
    with urllib.request.urlopen(req, timeout=10):
        pass

    kafka_df = spark.createDataFrame(
        [(k, v) for k, v in kafka_payloads], ["key", "value"]
    )
    (
        kafka_df.write.format("kafka")
        .option("kafka.bootstrap.servers", KAFKA_SERVERS)
        .option("topic", METRICS_TOPIC)
        .save()
    )

query = (
    windowed_df.writeStream.outputMode("update")
    .foreachBatch(write_batch)
    .option("checkpointLocation", "/opt/spark-apps/.checkpoints/stream_traffic")
    .start()
)
query.awaitTermination()
