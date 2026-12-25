<div align="center">

# Market data engineering · Spark Structured Streaming

Trace raw events through schema checks, event-time deduplication, quarantine and daily Parquet aggregates.

![PySpark 3.5.6](https://img.shields.io/badge/PySpark%203.5.6-103350?style=flat-square) ![Kafka](https://img.shields.io/badge/Kafka-007F83?style=flat-square) ![Parquet](https://img.shields.io/badge/Parquet-4656A0?style=flat-square) ![SQL Server](https://img.shields.io/badge/SQL%20Server-30566A?style=flat-square)

</div>

[Quick start](#quick-start) · [Data contract](#data-contract) · [Live input](#live-input) · [Operations](#operations)

![Local quality report from the 2,560-event replay](docs/replay.png)

## Reproduce the audit

Install the [local requirements](#quick-start) first. Run the following from the project root with a new output directory. The generator creates a deterministic synthetic file and refuses to overwrite it. Skip the first line on subsequent runs.

```bash
python generate.py
spark-submit --master 'local[2]' --conf spark.sql.shuffle.partitions=2 pipeline.py --input generated --root warehouse/audit --once --audit
python report.py warehouse/audit
```

Open `warehouse/audit/report.html` in a browser. The report reads only aggregate counts from `quality.json` and has no external dependencies.

| Stage | Local result | Artifact |
|---|---:|---|
| Bronze · raw lines with source paths | 2,560 | `bronze/` |
| Quarantine · invalid range or negative volume | 20 + 20 | `rejected/` |
| Silver · unique accepted bars | 2,400 | `bars/day=…/` |
| Duplicate or late residual | 120 | `quality.json` |
| Gold · four symbols over five days | 20 | `daily/` |

The residual is input minus accepted and rejected rows. The fixture deliberately repeats 120 events. On other inputs this calculation cannot separate duplicates from watermark drops. These counts describe correctness on the fixture, with no throughput claim.

### Event-time monitoring

[Windowed telemetry](telemetry.py) partitions by symbol and UTC day. Lag measures interval length and a preceding-only 30-bar window estimates volume mean and sample deviation. After ten earlier bars, a deviation beyond four standard deviations increments a diagnostic counter. These are review flags, with no automatic deletion.

```bash
spark-submit --master 'local[2]' --conf spark.sql.shuffle.partitions=2 pipeline.py --input sample --root warehouse/check-spacing --once --audit --cadence 120 --max-gaps 0 --max-reject-rate 0.4
python report.py warehouse/check-spacing
```

The sample has two valid bars 120 seconds apart. At a 60-second cadence the same pair creates one gap and fails a zero-gap budget. The default is 60 seconds with no gap limit. Gaps count long intervals, not inferred missing records. Irregular intervals include short spacings. Overnight boundaries are excluded. Daily Parquet adds gaps, irregular, longest_seconds and volume_outliers. The dashboard shows aggregate counters for new audits. Earlier screenshots predate this panel.

### Publication rules

The audit runs on a bounded local directory with no concurrent writers. Each source query has its own checkpoint. Use a fresh root when changing data sources or switching between audited and regular jobs. The gate requires at least one accepted bar, a nonnegative residual, unique accepted timestamps within each symbol-day and a rejection share at or below the threshold. The default is 5%.

A failed gate exits with an error after writing the audit JSON. Previously published daily files can remain, so check the exit code before reading them. The five-line smoke fixture deliberately fails at 5%. To exercise the passing boundary, add `--max-reject-rate 0.4` when auditing that fixture.

Daily open and close follow event timestamps. High and low use extrema. Total volume weights the closing prices, with a null result for zero total volume. Daily output is rebuilt from accepted history on each passing audit.

## Architecture

```mermaid
flowchart LR
  A[JSONL replay] --> C[Parse and validate]
  A -->|local audit| J[Bronze archive]
  J --> K[Quality gate]
  D --> K
  G --> K
  K -->|pass| L[Daily aggregates]
  K --> M[JSON and HTML report]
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

Each rejected row keeps its raw input and first rejection reason. Two standard queries and an optional bronze query read the source, so monitor both checkpoints. The first accepted bar wins for a symbol and timestamp. Late records beyond the watermark can be dropped, and upstream corrections require a separate backfill.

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

## Verification and container

```bash
python test_pipeline.py
python test_audit.py
docker build -t replay .
docker run --rm replay
```

The restart test reuses checkpoints. The audit test exercises both threshold outcomes, daily price ordering, volume aggregation and zero-volume handling. The container defaults to the local five-line audit and prints its JSON. [GitHub Actions](.github/workflows/checks.yml) defines both tests and a container smoke run.

## Repository map

| Path | Responsibility |
|---|---|
| [generate.py](generate.py) | Deterministic four-symbol workload with invalid and repeated messages |
| [insights.py](insights.py) | Quality gate, reconciliation and daily rollups |
| [report.py](report.py) | Standalone HTML report |
| [test_audit.py](test_audit.py) | Gate and aggregation integration checks |
| [pipeline.py](pipeline.py) | Sources, validation, stateful processing and sinks |
| [producer.py](producer.py) | Bounded Kafka publisher |
| [sample/bars.jsonl](sample/bars.jsonl) · [test_pipeline.py](test_pipeline.py) | Synthetic replay and restart checks |
| [summary.sql](summary.sql) | Daily aggregation |
| requirements.txt · requirements-live.txt | Local and publisher dependencies |
| Spark Integration.py · consumer.py.py | Legacy entry points forwarding to the shared job |

<details><summary>Original cloud architecture · historical reference</summary>

![Original deployment diagram](https://github.com/user-attachments/assets/9fb2b9bc-ab41-4b02-b4a0-4b7d0f6c6ff1)

</details>
