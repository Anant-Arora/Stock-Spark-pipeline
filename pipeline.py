"""Replay JSON lines or consume Kafka. Keep raw input for rejected records."""
import argparse
import os

from pyspark.sql import SparkSession, functions as F

SCHEMA = """symbol STRING, timestamp STRING, open DECIMAL(20,6),
high DECIMAL(20,6), low DECIMAL(20,6), close DECIMAL(20,6), volume BIGINT,
_corrupt_record STRING"""


def classify(source):
    rows = source.select("value", F.from_json("value", SCHEMA).alias("bar")).select(
        "value", "bar.*"
    ).withColumn("event_time", F.expr("try_cast(timestamp as timestamp)"))
    reason = (F.when(F.col("_corrupt_record").isNotNull(), "malformed")
              .when(~F.coalesce(F.col("symbol").rlike(r"^[A-Z0-9.^_-]{1,20}$"), F.lit(False)), "symbol")
              .when(F.col("event_time").isNull(), "timestamp")
              .when(F.expr("volume IS NULL OR volume < 0"), "volume")
              .when(F.expr("open IS NULL OR high IS NULL OR low IS NULL OR close IS NULL"), "missing_price")
              .when(F.expr("low <= 0 OR low > least(open, close) OR high < greatest(open, close)"), "range"))
    return rows.withColumn("reason", reason).drop("_corrupt_record", "timestamp")


def run(spark, args):
    if args.input:
        source = spark.readStream.text(args.input)
    else:
        source = (spark.readStream.format("kafka")
                  .option("kafka.bootstrap.servers", os.getenv("BROKERS", "localhost:9092"))
                  .option("subscribe", os.getenv("TOPIC", "stock-data"))
                  .option("startingOffsets", "earliest").load()
                  .selectExpr("CAST(value AS STRING) AS value"))
    rows = classify(source)
    valid = (rows.filter("reason IS NULL").drop("reason", "value")
             .withWatermark("event_time", "30 minutes")
             .dropDuplicates(["symbol", "event_time"])
             .withColumn("day", F.to_date("event_time")))
    rejected = rows.filter("reason IS NOT NULL").select("value", "reason")
    active = []
    try:
        for name, frame in [("rejected", rejected), ("bars", valid)]:
            writer = (frame.writeStream.queryName(name).outputMode("append")
                      .option("checkpointLocation", f"{args.root}/checkpoints/{name}"))
            if args.once:
                writer = writer.trigger(availableNow=True)
            if args.jdbc and name == "bars":
                writer = writer.foreachBatch(write_sql)
            else:
                writer = writer.format("parquet").option("path", f"{args.root}/{name}")
                if name == "bars":
                    writer = writer.partitionBy("day")
            active.append(writer.start())
        if args.once:
            for query in active:
                query.awaitTermination()
                print(query.name, query.lastProgress)
        else:
            spark.streams.awaitAnyTermination()
    finally:
        for query in active:
            if query.isActive:
                query.stop()


def write_sql(batch, batch_id):
    (batch.withColumn("batch_id", F.lit(batch_id)).write.format("jdbc")
     .option("driver", "com.microsoft.sqlserver.jdbc.SQLServerDriver")
     .option("url", os.environ["JDBC_URL"]).option("user", os.environ["JDBC_USER"])
     .option("password", os.environ["JDBC_PASSWORD"]).option("dbtable", "dbo.stock_data_stage")
     .option("batchsize", 1000).mode("append").save())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", help="Directory of JSON lines files, otherwise use Kafka")
    parser.add_argument("--root", default="warehouse")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--jdbc", action="store_true")
    args = parser.parse_args()
    if args.jdbc and not all(os.getenv(k) for k in ("JDBC_URL", "JDBC_USER", "JDBC_PASSWORD")):
        parser.error("Set JDBC_URL, JDBC_USER and JDBC_PASSWORD")
    spark = (SparkSession.builder.appName("MarketBars")
             .config("spark.sql.session.timeZone", "UTC").getOrCreate())
    try:
        run(spark, args)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
