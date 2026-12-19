import json
import urllib.request
from pyspark.sql import SparkSession
from pyspark.sql.functions import col, from_json, when
from pyspark.sql.types import StructType, StringType, DoubleType

spark = SparkSession.builder.appName("TrafficKafkaToClickHouse").getOrCreate()

schema = StructType() \
    .add("timestamp", StringType()) \
    .add("road_id", StringType()) \
    .add("vehicle_count", DoubleType()) \
    .add("avg_speed", DoubleType()) \
    .add("congestion_level", StringType())

raw_df = spark.readStream \
    .format("kafka") \
    .option("kafka.bootstrap.servers", "traffic-kafka:9092") \
    .option("subscribe", "traffic-metrics") \
    .option("startingOffsets", "earliest") \
    .load()

parsed_df = raw_df.selectExpr("CAST(value AS STRING) as json_str") \
    .select(from_json(col("json_str"), schema).alias("data")) \
    .select(
        col("data.road_id").alias("road_id"),
        col("data.vehicle_count").cast("int").alias("vehicle_count"),
        col("data.avg_speed").cast("float").alias("avg_speed"),
        when(col("data.congestion_level").isNotNull(), col("data.congestion_level"))
        .when(col("data.avg_speed") < 25, "HIGH")
        .when(col("data.avg_speed") < 50, "MEDIUM")
        .otherwise("LOW")
        .alias("congestion_level")
    ) \
    .filter(col("road_id").isNotNull())

def write_to_clickhouse(batch_df, batch_id):
    rows = batch_df.collect()
    if not rows:
        return
    payload = "\n".join(json.dumps(r.asDict()) for r in rows) + "\n"
    url = "http://traffic-clickhouse:8123/?query=INSERT%20INTO%20traffic_db.traffic_metrics%20(road_id,vehicle_count,avg_speed,congestion_level)%20FORMAT%20JSONEachRow"
    req = urllib.request.Request(url, data=payload.encode("utf-8"), method="POST")
    req.add_header("X-ClickHouse-User", "admin")
    req.add_header("X-ClickHouse-Key", "admin123")
    with urllib.request.urlopen(req, timeout=10) as resp:
        resp.read()

query = parsed_df.writeStream \
    .foreachBatch(write_to_clickhouse) \
    .start()

query.awaitTermination()