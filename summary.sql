-- Run from the project root using spark-sql after a Parquet replay.
SELECT symbol, day, COUNT(*) AS bars, SUM(volume) AS units,
       ROUND(SUM(close * volume) / NULLIF(SUM(volume), 0), 4) AS volume_weighted_close
FROM parquet.`warehouse/bars`
GROUP BY symbol, day ORDER BY day, symbol;
