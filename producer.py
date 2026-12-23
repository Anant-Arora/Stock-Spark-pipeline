"""Publish a bounded snapshot. Run periodically for incremental ingestion."""
import argparse
import json
import os
import re

from kafka import KafkaProducer
import yfinance as yf


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol", default="GOOG")
    args = parser.parse_args()
    symbol = args.symbol.upper()
    if not re.fullmatch(r"[A-Z0-9.^_-]{1,20}", symbol):
        parser.error("Invalid symbol")
    data = yf.Ticker(symbol).history(period="1d", interval="2m", auto_adjust=False)
    if data.empty:
        raise SystemExit("No bars returned")
    producer = KafkaProducer(bootstrap_servers=os.getenv("BROKERS", "localhost:9092").split(","),
                             acks="all", retries=3)
    try:
        for stamp, row in data.dropna(subset=["Open", "High", "Low", "Close", "Volume"]).iterrows():
            event = dict(symbol=symbol, timestamp=stamp.tz_convert("UTC").isoformat(),
                         volume=int(row.Volume))
            event.update({k.lower(): float(row[k]) for k in ("Open", "High", "Low", "Close")})
            producer.send(os.getenv("TOPIC", "stock-data"), key=symbol.encode(),
                          value=json.dumps(event, allow_nan=False).encode()).get(timeout=30)
    finally:
        producer.close()


if __name__ == "__main__":
    main()
