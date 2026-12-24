# SentinelLens

Repository: <https://github.com/Stephenpaps/SentinelLens>

SentinelLens is a local, privacy-conscious software QA monitoring project. It
generates reproducible synthetic application telemetry, validates CSV files,
stores events in SQLite, and provides a foundation for later anomaly detection
and local AI explanations.

The project is being built incrementally as a learning project. The synthetic
telemetry foundation, the Streamlit monitoring dashboard, Milestone 3 feature
preparation, Isolation Forest training, anomaly prediction/scoring, model-output
storage, pipeline/dashboard integration, local model artifact persistence,
Milestone 4 label-safe evaluation metrics/dashboard reporting, Milestone 5
grounded local Ollama explanations, the Milestone 6 independent local demo
web application with privacy-safe request instrumentation, Milestone 7
automatic privacy-safe telemetry collection with additive SQLite migrations,
Milestone 8 Python Playwright QA integration, and Milestone 9 deterministic
QA reports/trends with grounded local Ollama explanations are implemented
today. Milestones 0-9 are complete and published to `origin/main` on
2026-12-24 following explicit user approval after verification.

## Project objectives

- Generate realistic, reproducible synthetic QA/application telemetry.
- Ingest and validate CSV telemetry safely.
- Store telemetry in a local SQLite database.
- Keep ground-truth evaluation labels separate from model input features.
- Detect anomalies with an Isolation Forest model using approved telemetry
  features.
- Evaluate detection quality using precision, recall, F1, false
  positives, and false negatives.
- Explain detected anomalies with a local Ollama model while clearly
  separating observed facts from unverified hypotheses and recommendations.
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
                           ├── evaluation_labels
                           ├── model_runs
                           └── model_predictions
                                    │
                                    ▼
src/dashboard/queries.py ──► src/dashboard/ui.py ──► app.py (Streamlit)
```

Current ML, evaluation, and explanation layers:

```text
SQLite telemetry ──► Feature engineering ──► Chronological split
                                                     │
                                                     ▼
                                      Isolation Forest training
                                                     │
                              ┌──────────────────────┴──────────────────────┐
                              ▼                                             ▼
                   Predictions + anomaly scores              Local artifact + metadata
                   (event-aligned, stored in SQLite)          (model.joblib + JSON)
                              │
                              ▼
            Evaluation against evaluation_labels
       (precision, recall, F1, confusion matrix, FP/FN)
                              │
                              ▼
               Grounded prompt builder ──► local Ollama explanation
                    (src/llm/, label-free; unverified output)

Instrumented local demo application (src/demo_app, in-memory only)
        │
        └──► src/collection (privacy-safe collector)
                    │
                    ▼
             SQLite telemetry_events (metadata + test_run_id)
                    │
                    ▼
   Playwright runner (src/qa) ──► test_runs / test_results
                    │
                    ▼
   Deterministic reports/trends (src/reports) ──► Markdown / JSON downloads
                    │
                    └──► optional grounded local Ollama explanation (unverified)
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
- Milestone 3, Task 3.4: local versioned model artifact/metadata persistence
  with checksum verification and validated reloading in
  `src/models/artifacts.py` (`model.joblib` + `metadata.json`).
- Milestone 3, Task 3.5: separate SQLite model-run/prediction storage,
  database-backed telemetry-to-model pipeline in `src/models/pipeline.py`, and
  separate dashboard model-output display with a default-config run button.
  Milestone 3 is complete.
- Milestone 4: label-safe evaluation metrics and reporting in
  `src/evaluation/metrics.py` plus dashboard evaluation metrics, confusion
  matrix, false positives, and false negatives in the model-outputs section.
  Milestone 4 is complete.
- Milestone 5: local-only grounded Ollama explanations in `src/llm/` with
  evidence selection from stored telemetry and model outputs, strict prompt and
  JSON response validation, and a dashboard explanation panel for the selected
  run that marks generated output as unverified and handles unavailable,
  timeout, and malformed-response failures gracefully. Milestone 5 is complete.
- Milestone 6: independent local login-based synthetic demo web application in
  `src/demo_app/` with login, dashboard, profile, and search workflows,
  server-side in-memory sessions, CSRF protection for state-changing requests,
  HTML escaping, loopback-only binding, and privacy-safe in-memory request
  instrumentation. Synthetic accounts and profile edits are in-memory only; the
  app never reads or writes SentinelLens SQLite data. Milestone 6 is complete.
- Milestone 7: additive versioned SQLite migrations (v1-v3) adding nullable
  request metadata columns and QA tables while preserving historical data, plus
  `src/collection/` automatic privacy-safe collector (`python -m src.collection`)
  with buffered flushing, active test-run association, and best-effort local
  process CPU/memory sampling. Milestone 7 is complete.
- Milestone 8: Python Playwright QA integration (`src/qa/`, `python -m src.qa`)
  with per-run loopback demo server/collector, unique run IDs, isolated browser
  contexts, stored per-test and suite results, telemetry correlation, baseline
  comparisons, deterministic operational pattern detection, and chronological
  trends. Milestone 8 is complete.
- Milestone 9: deterministic per-run reports and trends in `src/reports/`,
  downloadable Markdown/JSON outputs and dashboard controls, plus optional
  read-only local Ollama explanations grounded only in report evidence (labels
  and raw test error messages excluded; generated text marked unverified).
  Milestone 9 is complete.

Milestones 0-9 are complete and committed/pushed to `origin/main` on
2026-12-24 following explicit user approval after 543 tests passed and the
Streamlit dashboard opened without browser errors.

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
  anomalous. Evaluation labels are never accepted.
- **Model artifact persistence:** saves a fitted Isolation Forest to
  `model.joblib` with versioned `metadata.json` containing feature order,
  configuration, training row count, library versions, and a SHA-256 checksum.
  Loading validates metadata, checksum, estimator type/parameters, and feature
  count before restoring `TrainedIsolationForest`. Artifacts must only be loaded
  from trusted local sources because joblib/pickle deserialization can execute
  code.
- **Model-output storage and pipeline:** `model_runs` and `model_predictions`
  are separate SQLite tables kept apart from telemetry events and evaluation
  labels. `run_isolation_forest_pipeline()` reads stored telemetry, prepares
  features, splits chronologically, trains, predicts, and stores one run and
  its event-aligned predictions in a single transaction without reading labels.
  Identical `run_id` replays are idempotent; conflicting metadata or predictions
  raise `ValueError`.
- **Dashboard model outputs:** separate overview metrics for stored model runs,
  stored predictions, and model-predicted anomalies; a model-outputs section
  listing runs, config details, and a prediction preview; and a button to train
  with the default configuration on stored telemetry.
- **Label-safe evaluation reporting:** compares stored predictions with
  separate ground-truth labels only at evaluation time, aligns by event ID,
  computes precision, recall, F1-score, and confusion-matrix counts, and reports
  false positives and false negatives. Predictions without labels and labels for
  unpredicted events are excluded with explicit counts; undefined metrics are
  shown as `N/A`. Evaluation never modifies telemetry, labels, runs, or
  predictions and is not used for training or prediction.
- **Grounded local Ollama explanations:** selects the top model-predicted
  anomalies by descending stored anomaly score (default 5, maximum 20) and
  telemetry averages across all stored events as evidence, excluding evaluation
  labels. Builds a deterministic prompt forbidding the model from generating or
  overriding anomaly predictions or scores, calls local Ollama through a
  standard-library localhost-only HTTP client with a strict JSON response
  schema, and displays unverified summaries, hypotheses, and recommendations
  separately from observed evidence. Handles unavailable Ollama, timeouts, HTTP
  errors, and malformed responses gracefully. Explanations are not persisted
  and never modify stored telemetry, predictions, runs, or labels.
- **Automatic telemetry collection:** `src/collection/` subscribes to the demo
  app's privacy-safe `RequestInstrumentation` and stores one telemetry row per
  request with timestamp, fixed endpoint label, HTTP method, response status,
  duration, derived error count, request volume, and best-effort local process
  CPU/memory percentages. Rows buffer and flush on batch threshold or shutdown
  and can be associated with an active QA run ID. Passwords, tokens, cookies,
  usernames, raw paths, query strings, profile text, and search terms are never
  collected. Additive schema migrations preserve CSV/historical data.
- **Playwright QA integration:** `src/qa/` runs a temporary loopback demo
  server and collector per run, generates unique `qa-...` run IDs, executes
  Python Playwright browser cases in isolated contexts, stores suite and
  per-case results, and finalizes infrastructure failures as `error`. Analysis
  helpers provide run summaries, baseline comparisons, deterministic operational
  findings, and chronological performance trends.
- **QA reports and grounded explanations:** `src/reports/` builds deterministic
  per-run Markdown/JSON reports (test results, collected telemetry summary,
  baseline comparison, evidence-backed findings) and performance trends. The
  dashboard QA section adds run selection, findings, test results, downloads,
  trend preview, and an optional local Ollama explanation grounded in report
  evidence only. Explanations are strictly parsed, read-only, marked
  unverified, and exclude labels and raw test error messages from prompts.
- **Local synthetic demo web application:** independent standard-library
  HTTP application (`python -m src.demo_app`) bound to loopback only, with
  fictional accounts, login/logout, dashboard, profile editing, and knowledge
  base search. Sessions are server-side and in memory; login and logout use
  opaque tokens, state-changing requests require CSRF tokens, and HTML output
  is escaped. Normal request processing is instrumented in memory with only a
  fixed route label, HTTP method, status code, duration, and UTC timestamp —
  never paths, query strings, form data, passwords, tokens, cookies, usernames,
  or profile text. It never reads or writes the SentinelLens SQLite database.
- **Automated tests:** pytest covers the generator, ingestion validation,
  storage operations, CSV-to-SQLite import, stream uploads, dashboard query
  helpers, Streamlit UI, feature engineering, feature splitting, Isolation
  Forest training, anomaly prediction/scoring, model artifact persistence,
  model-output storage/query helpers, end-to-end pipeline integration,
  evaluation metrics, dashboard evaluation reporting, grounded Ollama evidence
  and prompts, the local Ollama client, response parsing, explanation
  dashboard display/error handling, demo-app authentication/sessions/CSRF,
  catalog search, HTML escaping, instrumentation privacy, local HTTP workflows,
  and architectural independence from SentinelLens storage/UI layers.

## Architecture and project folder structure

```text
SentinelLens/
├── AGENTS.md                    # Permanent instructions for AI development sessions
├── README.md                    # Project overview and usage guide
├── PROJECT_STATUS.md            # Current verified project status
├── app.py                       # Streamlit dashboard entry point
├── requirements.txt             # Python dependencies (pytest, scikit-learn, Streamlit, Playwright)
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
│   │   ├── migrations.py        # Versioned additive SQLite schema migrations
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
│   │   ├── isolation_forest.py  # Isolation Forest training and prediction
│   │   ├── artifacts.py         # Local model artifact/metadata persistence
│   │   └── pipeline.py          # SQLite telemetry-to-model-outputs pipeline
│   ├── evaluation/
│   │   ├── __init__.py          # Public evaluation exports
│   │   └── metrics.py           # Label-safe metrics, confusion matrix, FP/FN
│   ├── llm/
│   │   ├── __init__.py          # Public local-Ollama explanation exports
│   │   ├── models.py            # Immutable grounded evidence/explanation models
│   │   ├── prompts.py           # Grounded prompt builder and JSON schema
│   │   ├── client.py            # Local-only Ollama HTTP client
│   │   └── explanations.py      # Evidence selection, parsing, explanation service
│   ├── demo_app/
│   │   ├── __init__.py          # Public demo-app exports
│   │   ├── __main__.py          # CLI entry point: python -m src.demo_app
│   │   ├── data.py              # Synthetic accounts, password hashes, catalog
│   │   ├── state.py             # In-memory sessions, CSRF, demo services
│   │   ├── views.py             # Escaped server-rendered HTML pages
│   │   ├── instrumentation.py   # Privacy-safe in-memory request observations
│   │   └── server.py            # Loopback-only standard-library HTTP server
│   ├── collection/
│   │   ├── __init__.py          # Collector exports
│   │   ├── collector.py         # Automatic privacy-safe telemetry collector
│   │   ├── resources.py         # Best-effort local process CPU/memory sampler
│   │   └── __main__.py          # CLI: python -m src.collection
│   ├── qa/
│   │   ├── __init__.py          # QA integration exports
│   │   ├── playwright_runner.py # Playwright suite runner and result storage
│   │   ├── analysis.py          # Run summaries, comparisons, patterns, trends
│   │   └── __main__.py          # CLI: python -m src.qa
│   └── reports/
│       ├── __init__.py          # Reporting exports
│       ├── models.py            # Deterministic report model and builder
│       ├── rendering.py         # Markdown/JSON report and trend rendering
│       ├── explanations.py      # Grounded local Ollama report explanations
│       └── __main__.py          # CLI: python -m src.reports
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
│   ├── test_anomaly_predictions.py
│   ├── test_model_artifacts.py
│   ├── test_model_pipeline.py
│   ├── test_evaluation.py
│   ├── test_llm_explanations.py
│   ├── test_demo_app.py
│   ├── test_telemetry_collection.py
│   ├── test_qa_integration.py
│   └── test_qa_reports.py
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
  - `hashlib`, `json`, `os`, `platform`, `tempfile` for artifact persistence
  - `urllib.request`, `urllib.error`, `urllib.parse` for the local Ollama HTTP
    client (no Ollama Python package dependency)
  - `http.server`, `http.cookies`, `secrets`, `hmac`, `hashlib`, `html`,
    `threading`, `time` for the independent local demo web application
- `streamlit>=1.69,<2.0` for the monitoring dashboard (tested with 1.69.0)
- `scikit-learn>=1.8,<2.0` for Isolation Forest training and prediction (tested
  with 1.10.0); its already-installed dependency `joblib 1.6.0` is used for
  local model artifact serialization
- `playwright>=1.66,<2.0` for Python Playwright QA integration (tested with
  1.66.1). The runner resolves an installed system Chrome/Chromium
  (`/usr/bin/google-chrome` or `SENTINEL_LENS_BROWSER_PATH`) or falls back to
  Playwright's browser; install one with `python -m playwright install chromium`
  if needed
- Local Ollama runtime at `http://127.0.0.1:11434` for grounded explanation
  generation only (built/tested locally with `qwen3:8b` as the default model)
- `pytest>=8.0` for automated tests

### Later-milestone tooling (now implemented)

- Standard-library collector/resource sampler for demo telemetry in
  `src/collection/`
- Python Playwright QA test-run correlation in `src/qa/`
- Deterministic report/trend rendering and local Ollama report explanations in
  `src/reports/`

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
training/prediction (including its joblib dependency used for local artifacts),
`streamlit>=1.69,<2.0` for the monitoring dashboard, and
`playwright>=1.66,<2.0` for QA browser integration. Each installs its own
transitive dependencies into the virtual environment. For QA browser runs,
install a browser with `python -m playwright install chromium` or let the
runner use installed system Chrome/Chromium (override with
`SENTINEL_LENS_BROWSER_PATH` or `--browser-executable`).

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
  count, events with errors, evaluation label count, evaluation anomaly count,
  stored model run count, stored model prediction count, and model-predicted
  anomaly count. Evaluation-label and model-output metrics are displayed in
  separate sections.
- **Telemetry explorer:** readable telemetry-only table with event-ID filtering,
  UTC date-range filtering, error-state filtering, minimum and maximum
  response-time filters, rows-per-page selection, and pagination.
- **CSV upload:** separate telemetry and evaluation-label CSV uploaders using
  the in-memory stream importer. Uploaded files are validated without
  temporary files, imported/skipped/invalid-row counts are shown, validation
  errors appear in the page without crashing it, and the dashboard refreshes
  after a successful import. Re-uploading the same file is duplicate-safe.
- **Model outputs:** separate run list, selected-run details, event-aligned
  prediction preview, and an evaluation report for the selected run against
  separate stored ground-truth labels (precision, recall, F1-score, confusion
  matrix, false positives, and false negatives). Includes a button to train the
  default Isolation Forest configuration on stored telemetry and save the run.
  The button requires at least three stored telemetry events; labels are never
  used during training or prediction.
- **Grounded AI explanation:** for the selected run with predicted anomalies,
  enter a local Ollama model name (default `qwen3:8b`), generate a grounded
  explanation with a spinner, review observed evidence in a separate table, and
  read generated summary/hypotheses/recommendations clearly labelled
  unverified. Unavailable/timeout/malformed-response errors are displayed
  without changing stored model outputs or labels.

## How to launch the local demo web application

Milestone 6 provides a separate local synthetic demo application built only
with the Python standard library. It does **not** use Streamlit, does not read
or write `data/sentinel_lens.db`, and has no code dependency on the SentinelLens
dashboard or storage layers. Run it from the project root:

```bash
python -m src.demo_app
```

It listens on loopback only (`http://127.0.0.1:8765` by default). The optional
arguments are a local bind host and port:

```bash
python -m src.demo_app --host localhost --port 9001
```

Only `127.0.0.1` and `localhost` are accepted. Stop the server with `Ctrl+C`.

### Synthetic demo accounts

All accounts, credentials, and catalog records are fictional, non-sensitive
test data:

| Username | Password | Role |
|---|---|---|
| `demo_analyst` | `synthetic-analyst-pass` | Support Analyst |
| `demo_manager` | `synthetic-manager-pass` | Operations Manager |
| `demo_qa` | `synthetic-qa-pass` | QA Reviewer |

Demo workflows:

- **Login/logout:** server-rendered login form with synthetic PBKDF2-hashed
  passwords, an opaque HttpOnly session cookie, session expiry after one hour,
  and CSRF-protected logout.
- **Dashboard:** authenticated welcome page with the synthetic account role,
  team, and synthetic article count.
- **Profile:** view and edit the synthetic display name and biography; updates
  are CSRF-protected, validated, and held in memory only.
- **Search:** authenticated case-insensitive search of the fictional knowledge
  base by title, category, or summary, capped at 20 results.

Security and privacy behavior:

- Accounts, sessions, profile changes, and catalog content are in memory only
  and reset when the server restarts.
- Forms are validated and HTML output is escaped; responses send no-store,
  nosniff, frame-deny, no-referrer, and restrictive content-security-policy
  headers; requested connections are closed after each response.
- Normal request processing is instrumented in memory through
  `RequestInstrumentation`. An observation records only a fixed route label,
  HTTP method, status code, processing duration, and UTC timestamp, bounded to
  the most recent 500 observations. Raw paths, query strings, form fields,
  passwords, session tokens, CSRF tokens, cookies, usernames, profile text, and
  search terms are never accepted or stored.
- The Milestone 6 demo app itself remains independent of SentinelLens SQLite
  and dashboard code. Milestone 7 adds persistence through the separate
  `src/collection/` collector and additive schema migrations, leaving the demo
  app's in-memory-only behavior unchanged.

## How to collect demo telemetry automatically

Run the demo app with the privacy-safe collector enabled:

```bash
python -m src.collection --db data/sentinel_lens.db
```

Optional `--host`/`--port` arguments bind loopback only (default
`127.0.0.1:8765`). The collector stores one row per request in
`telemetry_events` with UTC timestamp, fixed endpoint label, HTTP method,
response status, response duration (minimum 0.001 ms to satisfy existing
constraints), derived error count (`1` for status >= 400), request volume (`1`),
and best-effort local process CPU/memory percentages clamped to `0-100` with
`0.0` fallbacks. Rows are buffered and flushed in batches or on `Ctrl+C`
shutdown. Historical CSV imports remain unchanged with NULL request metadata.

## How to run Playwright QA integration

Run the built-in local QA suite against a temporary loopback demo server with
its own collector:

```bash
python -m src.qa --db data/sentinel_lens.db
```

Each run gets a unique `qa-<timestamp>-<hex>` run ID unless `--run-id` is
given. Browser contexts are isolated per case; six default demo cases cover
login, dashboard, profile, search, logout, and unauthenticated access. The
runner stores suite results in `test_runs` and per-case results in
`test_results`, correlates collected telemetry via `test_run_id`, and marks
infrastructure/browser failures as run status `error`. Use
`--browser-executable`, `--headful`, `--host`, or `--suite-name` as needed.

## How to generate QA reports and trends

Print or download a deterministic report for a stored run:

```bash
python -m src.reports --db data/sentinel_lens.db --run-id <run-id>
python -m src.reports --db data/sentinel_lens.db --run-id <run-id> --format json --output report.json
python -m src.reports --db data/sentinel_lens.db --run-id <run-id> --baseline-run-id <other-run-id> --output report.md
```

Show chronological performance trends:

```bash
python -m src.reports --db data/sentinel_lens.db --trends --limit 10
python -m src.reports --db data/sentinel_lens.db --trends --format json --output trends.json
```

Add an optional evidence-grounded local Ollama explanation (Markdown only):

```bash
python -m src.reports --db data/sentinel_lens.db --run-id <run-id> --explain
```

Reports include test results, collected telemetry summary, baseline comparison
(defaults to the newest prior passed run), deterministic findings, and
trends. Deterministic comparisons include error-rate, response-time regression
(>= 1.5x and >= 5 ms), improvement (<= 0.67x and <= -5 ms), error-rate delta
(>= 10 percentage points), request-volume increase (>= 2x with baseline >= 5
requests), missing telemetry, failed tests, HTTP 4xx/5xx, status changes, and
run-error findings. Explanations use only deterministic report evidence, exclude
evaluation labels and raw test error messages from prompts, are strictly parsed,
marked unverified, and never modify stored data. The dashboard's QA reports
section exposes run selection, test results, findings, trends, Markdown/JSON
download buttons, and the optional Ollama explanation
button (output always marked unverified).

## How to save and load a model artifact

The artifact APIs in `src/models/artifacts.py` persist a trained model to a
caller-provided local directory:

```python
from src.models import (
    load_isolation_forest_artifact,
    save_isolation_forest_artifact,
)

metadata = save_isolation_forest_artifact(model, "artifacts/models/isolation-forest")
restored_model = load_isolation_forest_artifact("artifacts/models/isolation-forest")
```

This writes `model.joblib` (the fitted scikit-learn estimator) and
`metadata.json` (schema version, feature order, configuration, training row
count, library versions, and model SHA-256 checksum). Loading verifies the
metadata, checksum, estimator type/parameters, and feature count. The
`artifacts/` directory is ignored by Git. Only load artifacts from trusted local
sources because joblib/pickle deserialization can execute code.

## How to run the model pipeline

The pipeline in `src/models/pipeline.py` reads telemetry from SQLite, prepares
features, splits chronologically (80/20 by default), trains the default
Isolation Forest, predicts on the held-out partition, and writes a model run and
event-aligned predictions to separate SQLite tables without reading evaluation
labels:

```python
from src.data.storage import TelemetryDatabase
from src.models import run_isolation_forest_pipeline

database = TelemetryDatabase("data/sentinel_lens.db")
result = run_isolation_forest_pipeline(database, run_id="local-demo-run")
print(result.stored_run)
```

Re-running with the same `run_id`, configuration, timestamp, and predictions is
idempotent; conflicting reuse raises `ValueError`. The dashboard "Model outputs"
section runs the same pipeline with the default configuration and 80/20 split.

## How to evaluate a stored model run

Evaluation in `src/evaluation/metrics.py` compares stored predictions with
separate ground-truth labels only after prediction:

```python
from src.data.storage import TelemetryDatabase
from src.evaluation import evaluate_stored_model_run

database = TelemetryDatabase("data/sentinel_lens.db")
report = evaluate_stored_model_run(database, "local-demo-run")
print(report.precision, report.recall, report.f1_score)
print(
    report.true_positive_count,
    report.true_negative_count,
    report.false_positive_count,
    report.false_negative_count,
)
```

Predictions without a matching stored label are excluded and counted in
`missing_label_count`; labels for events the model did not predict are counted
in `ignored_label_count`. Undefined precision, recall, or F1 values are `None`
(displayed as `N/A`) rather than fabricated numbers. Evaluation results are
computed on demand and are not persisted.

## How to generate grounded Ollama explanations

Milestone 5 explains an existing stored model run with a locally running
Ollama instance. The default endpoint is `http://127.0.0.1:11434`, the default
model is `qwen3:8b` (must be available locally in Ollama), and the default
request timeout is 600 seconds. Only `localhost`, `127.0.0.1`, and `::1` URLs
are accepted. No Ollama Python package is required; the client uses Python's
standard-library HTTP support.

```python
from src.data.storage import TelemetryDatabase
from src.llm import OllamaClient, explain_stored_run

database = TelemetryDatabase("data/sentinel_lens.db")
client = OllamaClient(model="qwen3:8b")
explanation = explain_stored_run(
    database,
    "local-demo-run",
    client=client,
)
print(explanation.summary)
print(explanation.hypotheses)
print(explanation.recommendations)
print(explanation.evidence.selected_anomaly_count)
```

The explanation service reads only stored telemetry, model run metadata, and
model predictions. It selects at most `max_anomalies` model-predicted anomalies
(default 5, maximum 20) ordered by descending stored anomaly score, plus
telemetry averages across all stored events. Evaluation labels are never read
or sent. The prompt requires structured JSON with exactly `summary`,
`hypotheses`, and `recommendations`; the model is explicitly forbidden from
creating, changing, or overriding anomaly predictions or scores. Generated text
is unverified, is not stored in SQLite, and does not alter stored predictions,
labels, or runs.

Local CPU inference can be slow: a live smoke test on the copied 5,000-event
database took about 273 seconds for 3 anomalies with `qwen3:8b`, so the default
timeout is 600 seconds. Failures raise specific `OllamaError` subclasses
(`OllamaUnavailableError`, `OllamaTimeoutError`, `OllamaResponseError`). In the
dashboard, select a stored run with predicted anomalies in "Model outputs",
enter the local Ollama model name, and click "Generate grounded explanation".
The dashboard shows observed evidence separately from the unverified generated
summary, hypotheses, and recommendations, and displays timeout, unavailable,
and malformed-response errors without changing stored outputs.

## How to run the test suite

With the virtual environment active:

```bash
python -m pytest -q
```

Expected result for the current milestone:

```text
543 passed
```

The tests cover synthetic generation, CSV validation, malformed-row handling,
duplicate handling, SQLite storage, foreign-key constraints, idempotent
imports, stream-based uploads, dashboard query helpers, Streamlit dashboard
UI, feature engineering, chronological feature splitting, Isolation Forest
training, anomaly predictions/scores, model artifact persistence, model-output
storage, pipeline/dashboard integration, evaluation metrics, dashboard
evaluation reporting, grounded explanation evidence/prompts, the local Ollama
client, response parsing, explanation dashboard display/error handling, and the
independent demo web application (synthetic accounts, authentication/sessions,
CSRF, profile and search workflows, HTML escaping, privacy-safe request
instrumentation, local HTTP server behavior, and layer independence),
additive schema migrations, the demo collector, local resource sampling,
Playwright runner/correlation/failure handling, QA analysis/comparisons/trends,
deterministic report rendering, report-explanation grounding/parsing, and QA
dashboard report controls.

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
    model_run_count = connection.execute(
        "SELECT COUNT(*) FROM model_runs"
    ).fetchone()[0]
    model_prediction_count = connection.execute(
        "SELECT COUNT(*) FROM model_predictions"
    ).fetchone()[0]
    sample = connection.execute(
        "SELECT event_id, timestamp, response_time_ms, error_count "
        "FROM telemetry_events ORDER BY timestamp LIMIT 5"
    ).fetchall()

    print("Tables:", tables)
    print("Telemetry events:", event_count)
    print("Evaluation labels:", label_count)
    print("Model runs:", model_run_count)
    print("Model predictions:", model_prediction_count)
    print("Sample events:")
    for row in sample:
        print(" ", row)
finally:
    connection.close()
PY
```

The expected counts after importing the default dataset are 5,000 telemetry
events and 5,000 evaluation labels; model-output tables start empty until a
pipeline run or dashboard training button stores a run.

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
- Ollama integration uses local inference only and grounds explanations in
  supplied telemetry and model outputs; evaluation labels are excluded.
- LLM output must be labelled as generated explanation, not verified fact.

## Current limitations

- The dashboard provides overview metrics, a filtered telemetry explorer,
  separate CSV uploads, and a basic model-output section; it has no
  authentication and is intended for local use only.
- The dashboard does not yet chart time series or display a browsable
  evaluation-label table; evaluation labels appear only as separate overview
  counts, upload results/issues, and the selected-run evaluation report.
- Milestones 0-5 provide feature preparation, in-memory Isolation Forest
  training, event-aligned predictions/scores, local model artifact/metadata
  persistence, model-output database storage, pipeline/dashboard integration,
  label-safe evaluation reporting against stored ground-truth labels, and
  local-only grounded Ollama explanations. No model accuracy claims have been
  made beyond the computed evaluation report.
- Grounded Ollama explanations are unverified generated text and may be
  incomplete or incorrect; observed evidence is displayed separately. They are
  not persisted to SQLite, use at most 5 predicted anomalies by default (hard
  maximum 20), work only for stored runs with at least one predicted anomaly,
  and require a locally available Ollama model. CPU inference is slow (about
  273 seconds measured for 3 anomalies with `qwen3:8b`), and the default
  timeout is 600 seconds.
- The dashboard model-output section displays at most the latest 200 runs,
  previews the first 50 predictions of the selected run, and previews the first
  50 false positives and 50 false negatives; its run button uses the default
  Isolation Forest configuration and 80/20 split only. Evaluation results are
  not persisted and are computed from the currently stored labels.
- Model artifacts use joblib/pickle serialization and must only be loaded from
  trusted local sources. Artifact schema version `1` rejects unknown versions,
  and scikit-learn version compatibility is recorded but not auto-migrated.
- The Milestone 6 demo web application is a local synthetic teaching demo: it
  has only three fixed fictional accounts, stores accounts/sessions/profile
  edits/request observations in memory only, resets on restart, binds only to
  loopback, and never accesses SQLite itself. Request observations contain only
  route label, method, status code, duration, and UTC timestamp, capped at 500;
  the separate `src/collection/` module subscribes to persist privacy-safe rows
  and associate active QA runs, while passwords, tokens, cookies, usernames,
  paths, queries, profile text, and search terms are never stored.
- Schema migrations v1-v3 are additive and tracked in `schema_migrations`;
  historical CSV rows retain NULL `endpoint`, `http_method`, `response_status`,
  and `test_run_id`. Collected values use safe deterministic derivations
  (duration floor 0.001 ms, volume 1, error count 1 for status >= 400; resource
  samples are best-effort local process readings with 0.0 fallbacks).
- Playwright QA requires an installed Chrome/Chromium or Playwright browser;
  browser/infrastructure failures are stored as run status `error`. The default
  suite has six fixed synthetic demo cases and is limited to the local loopback
  demo app.
- QA analysis thresholds are deterministic heuristics, not ML. Ollama report
  explanations are unverified generated text, read-only, limited to report
  evidence, and may still be incomplete or incorrect; labels and raw test error
  messages are excluded from prompts.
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
- **Milestone 3 — ML Anomaly Detection:** complete (Tasks 3.1-3.5). Validated
  feature preparation, Isolation Forest training, event-aligned
  prediction/scoring, local model artifact/metadata persistence, and separate
  model-output database storage with pipeline/dashboard integration are
  implemented. Model outputs remain separate from telemetry and evaluation
  labels.
- **Milestone 4 — ML Evaluation:** complete. Stored predictions are evaluated
  against separate ground-truth labels with precision, recall, F1-score,
  confusion matrix, false positives, and false negatives; labels stay out of
  model inputs and predictions, and the dashboard reports evaluation per run.
- **Milestone 5 — Ollama AI Explanations:** complete. Local-only inference
  grounded in stored telemetry and ML results; LLM never generates or overrides
  anomaly predictions or scores; evidence-grounded unverified summaries,
  hypotheses, and recommendations; graceful handling for unavailable Ollama,
  missing models, timeouts, and malformed responses; evaluation labels excluded
  and explanations not persisted.
- **Milestone 6 — Local Demo Web Application:** complete. Independent
  standard-library local demo app with synthetic accounts, login/logout,
  dashboard, profile, and search workflows; server-side in-memory sessions,
  CSRF protection, HTML escaping, loopback-only binding, and privacy-safe
  in-memory request instrumentation. It does not touch SentinelLens SQLite or
  the dashboard UI.
- **Milestone 7 — Automatic Telemetry Collection:** complete. Additive
  migrations v1-v3 (`schema_migrations`), privacy-safe demo collector with
  buffered persistence/test-run association/resource sampling
  (`python -m src.collection`), CSV/historical compatibility, and tests.
- **Milestone 8 — Playwright QA Integration:** complete. Python Playwright
  runner with loopback demo server/collector, unique run IDs, isolated browser
  contexts, per-case and suite result storage, telemetry correlation, baseline
  comparisons, deterministic operational pattern detection, and trends.
- **Milestone 9 — QA Intelligence and Reporting:** complete. Deterministic
  per-run reports, performance trends, baseline/normal-vs-abnormal comparisons,
  evidence-grounded local Ollama explanations (labels/raw error messages
  excluded, unverified), dashboard controls, and downloadable Markdown/JSON
  reports.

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
- Update `PROJECT_STATUS.md`, `docs/SESSION_HANDOVER.md`,
  `docs/learning_journal.md`, `AGENTS.md`, and `README.md` when a milestone or
  material status changes.
