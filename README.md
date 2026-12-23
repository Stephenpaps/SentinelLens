# SentinelLens

Repository: <https://github.com/Stephenpaps/SentinelLens>

SentinelLens is a local, privacy-conscious software QA monitoring project. It
generates reproducible synthetic application telemetry, validates CSV files,
stores events in SQLite, and provides a foundation for later anomaly detection
and local AI explanations.

The project is being built incrementally as a learning project. The synthetic
telemetry foundation and the Streamlit monitoring dashboard are implemented
today; ML anomaly detection, evaluation, local Ollama explanations, the demo
application, automatic telemetry collection, Playwright QA integration, and QA
reporting remain planned future milestones.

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
src/data/ingestion.py + src/data/importer.py
        │  validates CSV files or in-memory upload streams
        │  reports malformed rows, duplicates, and orphan labels
        ▼
src/data/storage.py  ──►  data/sentinel_lens.db
                           ├── telemetry_events
                           └── evaluation_labels
                                    │
                                    ▼
src/dashboard/queries.py ──► src/dashboard/ui.py ──► app.py (Streamlit)
```

Future layers:

```text
SQLite telemetry  ──►  Feature engineering + Isolation Forest
                              │
                              ▼
                   Evaluation using evaluation_labels
                              │
                              ▼
              Grounded prompt builder ──► local Ollama explanations

Instrumented local demo application ──► telemetry collection ──► SQLite
```

Important boundary: **machine learning detects, and the LLM explains**. An LLM
must never invent anomaly scores or be treated as a verified source of truth.

## Current implementation status

### Completed

- Milestone 0: architecture review, baseline preservation, and generator tests.
- Milestone 1: synthetic telemetry generation, CSV ingestion and validation,
  separate label ingestion, SQLite storage, duplicate-safe imports, and tests.
- Milestone 2: read-only dashboard query layer, in-memory CSV stream upload
  adapter, and Streamlit dashboard interface with overview metrics, a filtered
  and paginated telemetry explorer, and separate telemetry/label uploads.
- Milestone 3, Task 3.1: validated telemetry feature-engineering layer in
  `src/features/engineering.py` with approved numeric features, immutable
  feature matrix, separate event-ID mapping, and structured validation issues.
- Milestone 3, Task 3.2: deterministic chronological train/evaluation feature
  splitting in `src/features/splitting.py` and in-memory scikit-learn Isolation
  Forest training with validated configuration in
  `src/models/isolation_forest.py`.
- Milestone 3, Task 3.3: immutable event-aligned anomaly predictions and scores
  via `PredictionResult` and `predict_isolation_forest()` in
  `src/models/isolation_forest.py`.

### Planned and not yet implemented

- Milestone 3, Task 3.4 onward: model artifact/metadata persistence,
  model-output database storage, and telemetry/dashboard integration.
- Milestone 4: ML evaluation against ground-truth labels with precision,
  recall, F1-score, confusion matrix, and false positive/negative reporting.
- Milestone 5: local Ollama AI explanations grounded in telemetry and ML
  results without letting the LLM generate or override predictions.
- Milestone 6: local login-based demo web application with synthetic workflows
  and request instrumentation independent from the SentinelLens dashboard.
- Milestone 7: automatic telemetry collection for the demo application,
  including a reviewed schema migration before adding endpoint, method, status,
  and test-run fields.
- Milestone 8: Playwright QA integration with test-run IDs and correlation
  between telemetry and test results.
- Milestone 9: QA intelligence and reporting with trends, anomaly summaries,
  run comparisons, grounded explanations, and downloadable reports.

Milestones 3–9 are not fully working features yet; Milestone 3 Tasks 3.1-3.3
feature preparation, splitting, in-memory Isolation Forest training, and
event-aligned prediction/scoring are implemented.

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
- **Streamlit monitoring dashboard:** shows telemetry overview metrics,
  evaluation-label counts in a separate section, a readable telemetry event
  table, event-ID filtering, UTC date-range filtering, error-state filtering,
  response-time bounds, and pagination. Uploaded telemetry and evaluation-label
  CSV files are validated in memory and imported separately with visible
  imported, skipped, and invalid-row counts and validation errors.
- **Feature engineering:** selects the five approved numeric telemetry features
  in a fixed order, validates missing/non-numeric/non-finite/domain-invalid
  records with structured issues, preserves event-ID row mapping separately,
  and returns an immutable feature matrix without modifying source records.
- **Train/evaluation splitting:** deterministically splits a feature matrix
  chronologically (default 80/20), preserving event-ID mapping and disjoint
  partitions without reading evaluation labels.
- **Isolation Forest training:** configures and fits scikit-learn Isolation
  Forest in memory on validated feature matrices, rejects invalid/insufficient
  input and configuration, supports reproducible seeds, and keeps evaluation
  labels out of training.
- **Anomaly prediction and scoring:** generates immutable event-aligned
  `PredictionResult` rows from a trained model and validated feature matrix.
  `predicted_anomalies` map scikit-learn `-1` outlier decisions to `True`, and
  `anomaly_scores` are negated `score_samples` values so higher means more
  anomalous. Evaluation labels are never accepted, and persistence is not
  implemented yet.
- **Automated tests:** pytest covers the generator, ingestion validation,
  storage operations, CSV-to-SQLite import, stream uploads, dashboard query
  helpers, Streamlit UI, feature engineering, feature splitting, Isolation
  Forest training, and anomaly prediction/scoring.

## Architecture and project folder structure

```text
SentinelLens/
├── AGENTS.md                    # Permanent instructions for AI development sessions
├── README.md                    # Project overview and usage guide
├── PROJECT_STATUS.md            # Current verified project status
├── app.py                       # Streamlit dashboard entry point
├── requirements.txt             # Python dependencies (pytest, scikit-learn, Streamlit)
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
│   ├── dashboard/
│   │   ├── queries.py           # Streamlit-free typed query helpers
│   │   └── ui.py                # Streamlit dashboard UI
│   ├── features/
│   │   ├── __init__.py          # Public feature-engineering exports
│   │   ├── engineering.py       # Telemetry feature selection and validation
│   │   └── splitting.py         # Chronological train/evaluation splitting
│   ├── models/
│   │   ├── __init__.py          # Public ML model exports
│   │   └── isolation_forest.py  # Isolation Forest training and prediction
│   ├── llm/                     # Reserved for future Ollama integration
│   └── reports/                 # Reserved for future reports/analytics
├── tests/
│   ├── test_generate.py
│   ├── test_ingestion.py
│   ├── test_storage.py
│   ├── test_importer.py
│   ├── test_dashboard_queries.py
│   ├── test_stream_upload.py
│   ├── test_dashboard_ui.py
│   ├── test_feature_engineering.py
│   ├── test_feature_splitting.py
│   ├── test_isolation_forest.py
│   └── test_anomaly_predictions.py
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
- `streamlit>=1.69,<2.0` for the monitoring dashboard (tested with 1.69.0)
- `scikit-learn>=1.8,<2.0` for Isolation Forest training (tested with 1.10.0)
- `pytest>=8.0` for automated tests

### Planned for later milestones

- Local Ollama for anomaly explanations
- A local demo web application for instrumented telemetry collection
- Playwright with Python for QA integration and test-run correlation
- Reporting tools for QA intelligence and downloadable reports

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

`requirements.txt` declares the direct dependencies:
`pytest>=8.0` for tests, `scikit-learn>=1.8,<2.0` for Isolation Forest
training, and `streamlit>=1.69,<2.0` for the monitoring dashboard. Each installs
its own transitive dependencies into the virtual environment.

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

## How to launch the dashboard

With the virtual environment active and dependencies installed, start the
dashboard from the project root:

```bash
streamlit run app.py
```

If you prefer not to activate the environment:

```bash
.venv/bin/streamlit run app.py
```

Streamlit prints a local URL (normally `http://localhost:8501`) and opens the
dashboard in your browser. Stop the server with `Ctrl+C`.

The dashboard uses `data/sentinel_lens.db` by default. If the database is empty
or has not been created yet, the overview shows zero counts and the telemetry
explorer reports that no events match.

Dashboard features:

- **Overview:** total telemetry events, average response time, total error
  count, events with errors, evaluation label count, and evaluation anomaly
  count. Evaluation-label metrics are displayed in a separate section.
- **Telemetry explorer:** readable telemetry-only table with event-ID filtering,
  UTC date-range filtering, error-state filtering, minimum and maximum
  response-time filters, rows-per-page selection, and pagination.
- **CSV upload:** separate telemetry and evaluation-label CSV uploaders using
  the in-memory stream importer. Uploaded files are validated without
  temporary files, imported/skipped/invalid-row counts are shown, validation
  errors appear in the page without crashing it, and the dashboard refreshes
  after a successful import. Re-uploading the same file is duplicate-safe.

## How to run the test suite

With the virtual environment active:

```bash
python -m pytest -q
```

Expected result for the current milestone:

```text
228 passed
```

The tests cover synthetic generation, CSV validation, malformed-row handling,
duplicate handling, SQLite storage, foreign-key constraints, idempotent
imports, stream-based uploads, dashboard query helpers, Streamlit dashboard
UI, feature engineering, chronological feature splitting, Isolation Forest
training, and anomaly predictions/scores.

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
streamlit run app.py
```

If you have not generated the data yet, run the generator before the importer.
If the database already exists, the importer safely skips duplicate records.
The last command launches the local dashboard.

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

- The dashboard provides overview metrics, a filtered telemetry explorer, and
  separate CSV uploads; it has no authentication and is intended for local use
  only.
- The dashboard does not yet chart time series or display a browsable
  evaluation-label table; evaluation labels appear only as separate overview
  counts and upload results/issues.
- Task 3.1 feature preparation, Task 3.2 in-memory Isolation Forest training,
  and Task 3.3 event-aligned predictions/scores exist, but there is no model
  artifact/metadata persistence, model-output database storage, dashboard
  integration, or model evaluation yet (Milestone 3 Tasks 3.4-3.5 and
  Milestone 4). No model accuracy claims have been made.
- No automated evaluation reporting exists yet (Milestone 4).
- No Ollama integration exists yet (Milestone 5).
- No demo web application exists yet (Milestone 6).
- No automatic telemetry collection or reviewed schema migration exists yet
  (Milestone 7).
- No Playwright QA integration or test-run correlation exists yet
  (Milestone 8).
- No QA intelligence reports or downloadable reports exist yet (Milestone 9).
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

- **Milestone 2:** Streamlit monitoring dashboard backed by SQLite — complete
  and verified (Tasks 2.1–2.3).
- **Milestone 3 — ML Anomaly Detection:** Tasks 3.1-3.3 validated feature
  preparation, Isolation Forest training, and event-aligned prediction/scoring
  are complete; Task 3.4 model artifact/metadata management is next (not yet
  implemented), followed by telemetry and dashboard integration and tests for
  persistence/invalid inputs/reproducibility. Model outputs will remain separate
  from telemetry and evaluation labels.
- **Milestone 4 — ML Evaluation:** evaluate predictions against ground-truth
  labels; calculate precision, recall, F1-score, and confusion matrix; report
  false positives and false negatives; prevent evaluation-label leakage; add
  model evaluation reporting to the dashboard.
- **Milestone 5 — Ollama AI Explanations:** integrate local Ollama inference;
  explain anomalies using actual telemetry and ML results; never let the LLM
  generate or override anomaly predictions; provide evidence-grounded summaries
  and recommendations; handle Ollama or model unavailability gracefully.
- **Milestone 6 — Local Demo Web Application:** build a local login-based demo
  application with realistic login, dashboard, profile, and search workflows
  using synthetic accounts/data; instrument normal request processing; keep the
  demo application independent from the SentinelLens dashboard UI.
- **Milestone 7 — Automatic Telemetry Collection:** add a collector for the
  local demo application covering timestamps, endpoint, HTTP method, response
  status, response duration, error information, and request volume where
  available; evaluate resource metrics where practical; use a reviewed schema
  migration before adding endpoint, method, status, and test-run fields;
  preserve CSV import compatibility and historical data; never collect
  passwords, tokens, cookies, or personal data.
- **Milestone 8 — Playwright QA Integration:** integrate Playwright with Python;
  associate telemetry with unique test-run IDs; correlate application telemetry
  with test execution results; support individual and suite-level reporting;
  compare telemetry across test runs; identify unusual performance and
  operational patterns.
- **Milestone 9 — QA Intelligence and Reporting:** add test-run-specific
  reports; show performance trends and anomaly summaries; compare normal and
  abnormal runs; include evidence-based Ollama explanations; provide
  downloadable reports.

Roadmap architecture principles:

- SQLite remains the canonical database, and CSV import/export remains
  supported.
- Ground-truth labels must never enter model feature inputs.
- ML is responsible for detection; Ollama is responsible for explanation.
- Local inference is preferred.
- Build incrementally and test every milestone; preserve backward compatibility
  wherever possible.
- Use only synthetic data and the user's own local demo application or
  explicitly authorized environments.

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
