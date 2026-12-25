from pyspark.sql.functions import lit
from argparse import Namespace
from tempfile import TemporaryDirectory
from pyspark.sql import SparkSession
from pipeline import run
from insights import publish, daily

if __name__ == "__main__":
    spark = (SparkSession.builder.master("local[2]").config("spark.sql.shuffle.partitions", 2)
             .config("spark.sql.session.timeZone", "UTC").getOrCreate())
    try:
        with TemporaryDirectory() as root:
            args = Namespace(root=root, input="sample", jdbc=False, once=True, audit=True)
            run(spark, args)
            assert not publish(spark, root, .05)["passed"]
            assert not publish(spark, root, .4, 60, 0)["passed"]
            from telemetry import profile
            series = spark.sql("""SELECT 'TEST' symbol, current_date() day,
                    timestamp_seconds(id * 60) event_time,
                    IF(id=10, 500, 10) volume FROM range(12)""")
            assert profile(series).filter("outlier").count() == 1
            audit = publish(spark, root, .4)
            assert audit["gaps"] == 1 and audit["passed"] and audit["duplicate_or_late"] == 1
            row = spark.read.parquet(root + "/daily").first()
            assert (row.open, row.high, row.low, row.close, row.volume, row.weighted_close) == (10,14,9,13,60,11.5)
            empty_volume = spark.read.parquet(root + "/bars").withColumn("volume", lit(0))
            assert daily(empty_volume).first().weighted_close is None
            print("Audit checks passed")
    finally:
        spark.stop()
