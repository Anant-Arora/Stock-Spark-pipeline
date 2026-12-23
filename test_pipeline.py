import tempfile
from argparse import Namespace
from pyspark.sql import SparkSession
from pipeline import run


def test_replay():
    spark = (SparkSession.builder.master("local[2]").config("spark.sql.shuffle.partitions", 2)
             .config("spark.sql.session.timeZone", "UTC").getOrCreate())
    try:
        with tempfile.TemporaryDirectory() as root:
            options = Namespace(input="sample", root=root, once=True, jdbc=False)
            for _ in range(2):
                run(spark, options)
                assert spark.read.parquet(root + "/bars").count() == 2
                assert sorted(r.reason for r in spark.read.parquet(root + "/rejected").collect()) == ["range", "timestamp"]
    finally:
        spark.stop()


if __name__ == "__main__":
    test_replay()
