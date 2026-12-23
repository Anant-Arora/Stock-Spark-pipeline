<div align="center">

# Market bars · Structured Streaming

Replay a five-event fixture locally, then switch the same validation logic to Kafka.

![PySpark 3.5.6](https://img.shields.io/badge/PySpark%203.5.6-103350?style=flat-square) ![Kafka](https://img.shields.io/badge/Kafka-007F83?style=flat-square) ![Parquet](https://img.shields.io/badge/Parquet-4656A0?style=flat-square) ![SQL Server](https://img.shields.io/badge/SQL%20Server-30566A?style=flat-square)

</div>

[Quick start](#quick-start) · [Data contract](#data-contract) · [Live input](#live-input) · [Operations](#operations)

## Architecture

```mermaid
flowchart LR
  A[JSONL replay] --> C[Parse and validate]
  B[Kafka] --> C
  C -->|invalid| D[Quarantine Parquet]
  C -->|valid| E[30 min watermark]
  E --> F[Deduplicate symbol + time]
  F --> G[Daily Parquet]
  F -->|optional instead| H[JDBC staging]
  G --> I[Spark SQL]
```

## Quick start

Use Python 3.11 or 3.12 and a local Java installation. Run from the repository root in a POSIX shell. The fixture needs no cloud account.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
spark-submit --master 'local[2]' --conf spark.sql.shuffle.partitions=2 pipeline.py --input sample --once
spark-sql -f summary.sql
python test_pipeline.py
```

| Input | Valid bars | Rejected | Duplicate | Volume | Volume-weighted close |
|---:|---:|---:|---:|---:|---:|
| 5 | 2 | 2 | 1 | 60 | 11.5000 |

The test runs two passes against one temporary checkpoint root and checks both output counts and rejection reasons. The SQL query weights each bar's closing price by volume. Individual trade prices are unavailable.

## Data contract

```json
{"symbol":"DEMO","timestamp":"2026-01-02T10:00:00Z","open":10,"low":9,"high":12,"close":11,"volume":45}
```

| Field | Storage | Rule |
|---|---|---|
| symbol | String | 1–20 uppercase ticker characters, digits or . ^ _ - |
| timestamp | UTC timestamp | Send ISO 8601 with an offset. Unparseable timestamps go to quarantine. |
| open, high, low, close | Decimal(20,6) | Positive low, with open and close inside the range |
| volume | Long | Nonnegative integer |

Each rejected row keeps its raw input and first rejection reason. Two independent queries read the source, so monitor both checkpoints. The first accepted bar wins for a symbol and timestamp. Late records beyond the watermark can be dropped, and upstream corrections require a separate backfill.

## Live input

Create a Kafka topic named `stock-data` on your own broker. Install the extra dependencies, then run the producer and streaming job from the same environment.

```bash
python -m pip install -r requirements-live.txt
export BROKERS=localhost:9092 TOPIC=stock-data
python producer.py --symbol GOOG
spark-submit --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.6 pipeline.py --root warehouse/live
```

The producer publishes one day of two-minute bars per invocation. Repeated snapshots overlap. New Kafka checkpoints start at the earliest retained offset. Add `--once` to drain available data and exit. The [previous Kafka lab](https://github.com/Anant-Arora/Kafka-Stocks-Market-Pipeline) has a different payload and topic.

### SQL Server staging

Supply a compatible Microsoft JDBC driver via `--jars` before the script name. Inject `JDBC_URL`, `JDBC_USER` and `JDBC_PASSWORD` through the runtime. Use a TLS-verified connection. Pass `--jdbc --root warehouse/sql` after the script name. The accepted stream appends to `dbo.stock_data_stage` with a batch ID. Quarantine remains in Parquet. Retries can repeat JDBC writes. Deduplicate on symbol and event time before publishing downstream tables.

## Operations

| Symptom | Check |
|---|---|
| Empty second replay | Checkpoints retain file progress. Choose a fresh root for an independent run. |
| Missing bars | Inspect rejected rows, event-time watermark and source offsets. |
| Driver or connector unavailable | Match Spark, Scala and JDBC artifacts to the runtime. |
| Changing source or sink | Use a separate root with durable shared storage on a cluster. |

## Repository map

| Path | Responsibility |
|---|---|
| [pipeline.py](pipeline.py) | Sources, validation, stateful processing and sinks |
| [producer.py](producer.py) | Bounded Kafka publisher |
| [sample/bars.jsonl](sample/bars.jsonl) · [test_pipeline.py](test_pipeline.py) | Synthetic replay and restart checks |
| [summary.sql](summary.sql) | Daily aggregation |
| requirements.txt · requirements-live.txt | Local and publisher dependencies |
| Spark Integration.py · consumer.py.py | Legacy entry points forwarding to the shared job |

<details><summary>Original cloud architecture · historical reference</summary>

![Original deployment diagram](https://github.com/user-attachments/assets/9fb2b9bc-ab41-4b02-b4a0-4b7d0f6c6ff1)

</details>
