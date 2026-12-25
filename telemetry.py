"""Event time integrity and causal volume anomaly monitoring."""
from pyspark.sql import Window, functions as F


def profile(bars):
    stream = Window.partitionBy("symbol", "day").orderBy("event_time")
    past = stream.rowsBetween(-30, -1)
    return (bars.withColumn("spacing", F.col("event_time").cast("long") -
                            F.lag("event_time").over(stream).cast("long"))
            .withColumn("history_size", F.count("*").over(past))
            .withColumn("baseline", F.avg("volume").over(past))
            .withColumn("spread", F.stddev_samp("volume").over(past))
            .withColumn("outlier", F.when(F.col("history_size") >= 10,
                        F.abs(F.col("volume") - F.col("baseline")) > 4 * F.col("spread"))
                        .otherwise(False)))


def rollup(frame, cadence):
    return frame.groupBy("symbol", "day").agg(
        F.sum(F.when(F.col("spacing") > cadence, 1).otherwise(0)).alias("gaps"),
        F.sum(F.when(F.col("spacing") != cadence, 1).otherwise(0)).alias("irregular"),
        F.max("spacing").alias("longest_seconds"),
        F.sum(F.col("outlier").cast("long")).alias("volume_outliers"))
