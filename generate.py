"""Generate deterministic, non-market data for a larger replay."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path


def events():
    start = datetime(2026, 1, 5, 9, tzinfo=timezone.utc)
    for day in range(5):
        for minute in range(120):
            for index in range(4):
                stamp = start + timedelta(days=day, minutes=minute)
                base = 100 + 10 * index + day + minute % 7
                row = dict(symbol=f"SIM{index}", timestamp=stamp.isoformat(), open=base,
                           low=base-2, high=base+2, close=base+1, volume=10+minute)
                yield row
                if minute % 20 == 0:
                    yield row
                if minute == 0:
                    yield dict(row, volume=-1)
                    yield dict(row, high=0)


if __name__ == "__main__":
    folder = Path("generated")
    folder.mkdir(exist_ok=True)
    with (folder / "bars.jsonl").open("x") as f:
        for event in events():
            print(json.dumps(event), file=f)
