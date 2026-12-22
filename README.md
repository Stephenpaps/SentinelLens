# SentinelLens

Repository: <https://github.com/Stephenpaps/SentinelLens>

SentinelLens is a local, privacy-conscious software QA monitoring project. It
generates reproducible synthetic application telemetry, validates CSV files,
stores events in SQLite, and provides a foundation for later anomaly detection
and local AI explanations.

The project is being built incrementally as a learning project. Only the
telemetry foundation is implemented today; the Streamlit dashboard, machine
learning detection, and Ollama integration are planned future milestones.

## Project objectives

- Generate realistic, reproducible synthetic QA/application telemetry.
- Ingest and validate CSV telemetry safely.
- Store telemetry in a local SQLite database.
- Keep ground-truth evaluation labels separate from model input features.
- Later, detect anomalies with an Isolation Forest model.
- Later, evaluate detection quality using precision, recall, F1, false
  positives, and false negatives.
- Later, explain detected anomalies with a local Ollama model while clearly
  separating observed facts from hypotheses.
- Later, demonstrate end-to-end monitoring with a local instrumented demo web
  application.

## How SentinelLens works

The current data flow is:

```text
src/data/generate.py
        │
        ├── writes data/raw/telemetry.csv  (observable telemetry)
        └── writes data/raw/labels.csv     (evaluation labels only)
                    │
                    ▼
src/data/ingestion.py
        │  validates CSV header and rows
        │  reports malformed rows and duplicates
        ▼
src/data/importer.py
        │  orchestrates validation and import
        ▼
src/data/storage.py  ──►  data/sentinel_lens.db
                           ├── telemetry_events
                           └── evaluation_labels
```

Planned future layers:

```text
SQLite telemetry  ──►  Streamlit dashboard
        │
        ├──►  Feature engineering + Isolation Forest
        │              │
        │              ▼
        │      Evaluation using evaluation_labels
        │
        └──►  Grounded prompt builder ──► local Ollama explanations

Instrumented local demo application ──► telemetry collection ──► SQLite
```

Important boundary: **machine learning detects, and the LLM explains**. An LLM
must never invent anomaly scores or be treated as a verified source of truth.

## Current implementation status

### Completed

- Milestone 0: architecture review, baseline preservation, and generator tests.
- Milestone 1: synthetic telemetry generation, CSV ingestion and validation,
  separate label ingestion, SQLite storage, duplicate-safe imports, and tests.

### Planned and not yet implemented

- Streamlit monitoring dashboard (`app.py` is currently an empty placeholder).
- Isolation Forest anomaly detection.
- Automated model evaluation against ground-truth labels.
- Ollama explanation integration.
- Local demo web application with login and telemetry collection.

Anomaly detection, Streamlit, and Ollama are **not working features yet**.

## Current capabilities

- **Synthetic telemetry generation:** creates 5,000 events by default with a
  fixed seed, response time, error count, request volume, CPU utilization, and
  memory utilization.
- **Configurable anomaly injection:** injects a configurable proportion of
  simulated anomalies such as latency spikes, error bursts, traffic surges, and
  resource pressure.
- **CSV telemetry validation and ingestion:** checks headers, required fields,
  data types, ranges, timestamps, and malformed rows.
- **Separate ground-truth label ingestion:** reads labels from a separate CSV
  and stores them in a separate SQLite table. Labels are for evaluation only
  and must never be used as model input features.
- **SQLite storage:** stores telemetry and labels locally using Python's
  built-in `sqlite3` module.
- **Duplicate-safe imports:** primary keys, in-file duplicate detection, and
  `INSERT OR IGNORE` make repeated imports safe.
- **Invalid-row reporting:** malformed rows and orphan labels are skipped and
  reported with structured issue messages rather than aborting the whole file.
- **Automated tests:** pytest covers the generator, ingestion validation,
  storage operations, and CSV-to-SQLite import.

## Architecture and project folder structure

```text
SentinelLens/
├── AGENTS.md                    # Permanent instructions for AI development sessions
├── README.md                    # Project overview and usage guide
├── PROJECT_STATUS.md            # Current verified project status
├── app.py                       # Empty placeholder for the future Streamlit app
├── requirements.txt             # Test dependency (pytest)
├── .gitignore                   # Excludes local environments, data, caches, secrets
├── data/
│   ├── raw/                     # Generated CSV files (ignored by Git)
│   ├── processed/               # Reserved for future processed data (ignored)
│   └── sentinel_lens.db         # Local SQLite database (generated, ignored)
├── docs/
│   ├── learning_journal.md      # Chronological project and learning notes
│   └── SESSION_HANDOVER.md      # Detailed handover for the next session
├── src/
│   ├── data/
│   │   ├── generate.py          # Synthetic telemetry and label generator
│   │   ├── ingestion.py         # CSV validation and parsing
│   │   ├── storage.py           # SQLite repository
│   │   └── importer.py          # CSV-to-SQLite import workflow and CLI
│   ├── features/                # Reserved for future feature engineering
│   ├── models/                  # Reserved for future ML models
│   ├── llm/                     # Reserved for future Ollama integration
│   └── reports/                 # Reserved for future reports/analytics
├── tests/
│   ├── test_generate.py
│   ├── test_ingestion.py
│   ├── test_storage.py
│   └── test_importer.py
├── prompts/                     # Reserved for future prompt templates
├── notebooks/                   # Reserved for future experiments
├── screenshots/                 # Reserved for future UI screenshots
└── artifacts/                   # Local generated artifacts (ignored by Git)
```

## Technology stack

### Currently used

- Python 3 (developed and tested with Python 3.14.11)
- Python standard library:
  - `csv` for CSV parsing and writing
  - `sqlite3` for local database storage
  - `random`, `math`, `dataclasses`, `datetime`, `argparse`, `pathlib`
- `pytest` for automated tests

### Planned for later milestones

- Streamlit for the monitoring dashboard
- scikit-learn for Isolation Forest anomaly detection
- Local Ollama for anomaly explanations
- A local demo web application for instrumented telemetry collection

These planned tools are not yet installed or implemented.

## Prerequisites

- Linux or Kali Linux
- Python 3.10 or newer (tested with Python 3.14.11)
- `pip`
- Git
- A terminal

`sqlite3` command-line tooling is optional; database inspection instructions
below use Python's built-in `sqlite3` module and require no extra package.

## Installation instructions for Kali Linux/Linux

Clone the public repository:

```bash
git clone https://github.com/Stephenpaps/SentinelLens.git
cd SentinelLens
```

If you already have the project locally, simply change into its directory:

```bash
cd /path/to/SentinelLens
```

Check Python and Git:

```bash
python3 --version
git --version
```

If your system lacks `python3-venv` or `pip`, install the corresponding
packages with your system package manager before continuing.

## Virtual environment setup

From the project root:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Your shell prompt should now show the virtual environment name. To leave it:

```bash
deactivate
```

If you prefer not to activate the environment, run commands with

```bash
.venv/bin/python
```

instead of `python`.

## Dependency installation

With the virtual environment active:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Currently `requirements.txt` only declares `pytest>=8.0` because the runtime
implementation uses the Python standard library.

## How to generate or use sample data

Generate the default synthetic dataset:

```bash
python -m src.data.generate
```

This creates:

- `data/raw/telemetry.csv` — 5,000 observable telemetry events
- `data/raw/labels.csv` — 5,000 evaluation labels

The default anomaly rate is 5%, so the default dataset contains 250 injected
anomalies. Normal events use log-normal response times, Poisson error counts,
normal request volumes, and clipped normal CPU/memory utilization.

Telemetry columns:

| Column | Meaning |
|---|---|
| `event_id` | Deterministic event identifier |
| `timestamp` | UTC ISO 8601 timestamp |
| `response_time_ms` | Simulated response time in milliseconds |
| `error_count` | Simulated error count |
| `request_volume` | Simulated request volume |
| `cpu_utilization_pct` | CPU utilization percentage |
| `memory_utilization_pct` | Memory utilization percentage |

Label columns (evaluation only):

| Column | Meaning |
|---|---|
| `event_id` | Matching telemetry event identifier |
| `is_anomaly` | `1` for injected anomaly, `0` for normal |
| `anomaly_type` | `none` or the injected scenario name |

To customize generation:

```bash
python -m src.data.generate \
  --events 1000 \
  --anomaly-rate 0.10 \
  --seed 7 \
  --output-dir data/raw
```

The generated CSV files are ignored by Git. Regenerate them whenever needed;
the same seed and arguments produce reproducible output.

## How to import CSV files into SQLite

After generating CSV files, import them into the default database:

```bash
python -m src.data.importer
```

This validates both CSV files, stores telemetry in `telemetry_events`, and
stores evaluation labels in the separate `evaluation_labels` table. By default
the database is `data/sentinel_lens.db`.

Custom paths can be supplied:

```bash
python -m src.data.importer \
  --telemetry data/raw/telemetry.csv \
  --labels data/raw/labels.csv \
  --db data/sentinel_lens.db
```

Behavior:

- Malformed rows are skipped and reported.
- Duplicate event IDs are skipped; the first valid row is kept.
- Re-importing the same data is idempotent and reports duplicates as skipped.
- Labels without a matching stored telemetry event are skipped and reported.
- The SQLite database is local and ignored by Git.

## How to run the test suite

With the virtual environment active:

```bash
python -m pytest -q
```

Expected result for the current milestone:

```text
34 passed
```

The tests cover synthetic generation, CSV validation, malformed-row handling,
duplicate handling, SQLite storage, foreign-key constraints, and idempotent
imports.

## How to inspect the SQLite database

Run this Python command from the project root after importing the dataset:

```bash
python - <<'PY'
import sqlite3

connection = sqlite3.connect("data/sentinel_lens.db")
try:
    tables = connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
    ).fetchall()
    event_count = connection.execute(
        "SELECT COUNT(*) FROM telemetry_events"
    ).fetchone()[0]
    label_count = connection.execute(
        "SELECT COUNT(*) FROM evaluation_labels"
    ).fetchone()[0]
    sample = connection.execute(
        "SELECT event_id, timestamp, response_time_ms, error_count "
        "FROM telemetry_events ORDER BY timestamp LIMIT 5"
    ).fetchall()

    print("Tables:", tables)
    print("Telemetry events:", event_count)
    print("Evaluation labels:", label_count)
    print("Sample events:")
    for row in sample:
        print(" ", row)
finally:
    connection.close()
PY
```

The expected counts after importing the default dataset are 5,000 telemetry
events and 5,000 evaluation labels.

## Example commands

Complete current workflow from the project root:

```bash
source .venv/bin/activate
python -m src.data.generate
python -m src.data.importer
python -m pytest -q
```

If you have not generated the data yet, run the generator before the importer.
If the database already exists, the importer safely skips duplicate records.

## Data privacy and local-only design principles

- Use synthetic data only in this project.
- Do not connect to production systems or collect real user data.
- No credentials, API keys, or secrets belong in the repository.
- Telemetry and labels are stored in a local SQLite database.
- Generated data, databases, virtual environments, and secrets are excluded
  from Git.
- Ground-truth labels are for evaluation only and must never be included in
  model feature inputs.
- Future Ollama integration must use local inference only and must ground
  explanations in supplied event data.
- LLM output must be labelled as generated explanation, not verified fact.

## Current limitations

- No dashboard exists yet.
- No anomaly detection model exists yet.
- No automated evaluation reporting exists yet.
- No Ollama integration exists yet.
- No demo web application or live telemetry collection exists yet.
- Synthetic anomalies are injected simulation scenarios, not verified real
  application defects.
- CSV ingestion expects the exact documented headers and skips invalid rows
  rather than guessing or repairing them.
- Generated CSV files and the SQLite database are not tracked in Git; recreate
  them with the commands above.
- The public repository is published at
  <https://github.com/Stephenpaps/SentinelLens>; generated data remains local
  and untracked.

## Future roadmap

- **Milestone 2:** Streamlit monitoring dashboard backed by SQLite.
- **Milestone 3:** ML-based anomaly detection using Isolation Forest.
- **Milestone 4:** Evaluation using ground-truth labels, including precision,
  recall, F1, false positives, and false negatives.
- **Milestone 5:** Local Ollama-based anomaly explanations grounded in event
  data.
- **Milestone 6:** Local demo application with login and application telemetry
  collection.

## Contribution and development notes

Before changing code, read:

1. `AGENTS.md`
2. `PROJECT_STATUS.md`
3. `docs/SESSION_HANDOVER.md`
4. `docs/learning_journal.md`

Development expectations:

- Preserve the existing synthetic generator and its reproducibility.
- Keep telemetry features and evaluation labels separate in code and storage.
- Add or update automated tests for important behavior.
- Run the full test suite before considering a change complete.
- Use synthetic, non-sensitive data only.
- Do not commit generated CSVs, SQLite databases, virtual environments,
  secrets, or caches.
- Do not claim planned features are implemented.
- Update `PROJECT_STATUS.md`, `docs/SESSION_HANDOVER.md`, and
  `docs/learning_journal.md` when a milestone or material status changes.
