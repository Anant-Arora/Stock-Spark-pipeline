"""Batch projection over a closed replay. No raw payloads leave the data layer."""
import json
import os
from pathlib import Path
from pyspark.sql import functions as F


def daily(bars):
    return bars.groupBy("symbol", "day").agg(
        F.min_by("open", "event_time").alias("open"),
        F.max("high").alias("high"), F.min("low").alias("low"),
        F.max_by("close", "event_time").alias("close"),
        F.count("*").alias("bars"), F.sum("volume").alias("volume"),
        F.sum(F.col("close") * F.col("volume")).alias("weighted"),
        F.countDistinct("event_time").alias("times")
    ).withColumn("weighted_close", F.when(F.col("volume") > 0,
        F.round(F.col("weighted") / F.col("volume"), 4))).drop("weighted")


def read_layer(spark, root, name, schema):
    folder = root / name
    if not any(folder.rglob("*.parquet")):
        return spark.createDataFrame([], schema)
    return spark.read.parquet(str(folder))


def publish(spark, directory, limit):
    root = Path(directory)
    bronze = read_layer(spark, root, "bronze", "value string")
    rejected = read_layer(spark, root, "rejected", "reason string")
    bars = read_layer(spark, root, "bars", """symbol string, day date, event_time timestamp,
        open decimal(20,6), high decimal(20,6), low decimal(20,6), close decimal(20,6), volume bigint""")
    counts = {x.reason: x["count"] for x in rejected.groupBy("reason").count().collect()}
    total = bronze.count()
    bad = sum(counts.values())
    summary = daily(bars).cache()
    try:
        stats = summary.agg(F.sum("bars"), F.sum("times"), F.count("*")).first()
        kept = stats[0] or 0
        residual = total - bad - kept
        rate = bad / total if total else 0
        passed = total > 0 and residual >= 0 and stats[0] == stats[1] and rate <= limit
        audit = dict(input_rows=total, accepted=kept, rejected=bad, reasons=counts,
                     duplicate_or_late=residual, rejection_rate=rate, threshold=limit,
                     symbol_days=stats[2], passed=passed)
        root.mkdir(parents=True, exist_ok=True)
        temp = root / "quality.tmp"
        temp.write_text(json.dumps(audit, indent=2) + "\n")
        os.replace(temp, root / "quality.json")
        if passed:
            summary.drop("times").write.mode("overwrite").parquet(str(root / "daily"))
        print(json.dumps(audit))
        return audit
    finally:
        summary.unpersist()
