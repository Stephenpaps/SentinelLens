# SentinelLens

Repository: <https://github.com/Stephenpaps/SentinelLens>

SentinelLens is a local, privacy-friendly practice project for monitoring
software quality. It creates realistic fake application traffic, stores it on
your computer, shows it in a dashboard, and uses machine learning to point out
unusual events. An optional local AI model can help explain what it sees.

Everything runs on your machine with synthetic data. You do not need a cloud
account, an API key, or real user information.

## What SentinelLens does

In plain language:

1. **Makes sample data.** It generates fake traffic such as response times,
   error counts, request volume, CPU use, and memory use, plus a separate
   "answer key" saying which sample events were deliberately made unusual.
2. **Stores everything locally.** Data lives in a local SQLite file, and you
   can import or export CSV files.
3. **Shows a dashboard.** You can browse traffic, filter it, see charts over
   time, upload/download CSV files, and inspect model results.
4. **Finds unusual events.** An Isolation Forest model looks for events that
   do not fit the usual pattern. It never sees the answer key while training.
5. **Scores the model.** After predictions are made, SentinelLens compares
   them with the answer key to show correct hits, false alarms, and misses.
6. **Optionally explains results.** A local Ollama model can describe the
   evidence in plain English. Its text is always marked unverified and never
   changes predictions or scores.
7. **Tests a small demo website.** A separate practice website generates safe
   traffic, which can be collected and tested with Playwright to produce QA
   reports and trends.

## What SentinelLens is not

- It is not production monitoring software and should not be used with real
  user data.
- The dashboard has no login and is meant for local use only.
- Synthetic anomalies are practice scenarios, not real application defects.
- AI explanations can be incomplete or wrong. They are helpers, not facts.

## Try it in five minutes

You need Linux (Kali Linux works well), Python 3.10 or newer, Git, and a
terminal.

```bash
git clone https://github.com/Stephenpaps/SentinelLens.git
cd SentinelLens
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m src.data.generate
python -m src.data.importer
streamlit run app.py
```

`streamlit run app.py` opens the dashboard at `http://localhost:8501` (or
prints the exact local address). Press `Ctrl+C` in the terminal to stop it.

To check that everything works, run:

```bash
python -m pytest -q
```

Expected result for the current published release:

```text
594 passed
```

If you prefer not to activate the virtual environment, use
`.venv/bin/python` and `.venv/bin/streamlit` instead.

## Dashboard tour

- **Overview:** total events, average response time, errors, stored label
  counts, and stored model results.
- **Telemetry explorer:** browse and filter traffic by event ID, UTC date
  range, error state, and response-time range. A Day/Hour selector shows three
  charts for the current filters: average response time, total errors, and
  total request volume.
- **Evaluation labels:** a separate read-only table of the "answer key", with
  event-ID, anomaly-type, status filters, and pagination. Labels are never
  mixed into traffic tables and are never model inputs.
- **CSV upload:** upload telemetry and labels separately. Bad rows are skipped
  and reported, and uploading the same file again is safe.
- **Data export:** download full telemetry and label tables as canonical CSV
  files. Telemetry export excludes labels and collected request metadata.
- **Model outputs:** run and inspect an Isolation Forest. You can choose the
  number of trees (1-500), random state, and training split fraction
  (0.50-0.95) for the next run. Stored runs never change. After a run, view
  predictions and a scorecard against the answer key (precision, recall,
  F1-score, confusion matrix, false positives, and false negatives). The same
  kind of run can also be started from a terminal with
  `python -m src.models`, using the same settings as the dashboard (verified
  by Task 13.3 parity tests). Stored runs never change when you change settings — new settings apply only
  to the next run, and re-running identical settings reproduces the stored
  run exactly.
- **QA reports:** view Playwright test runs, findings, trends, and downloadable
  Markdown/JSON reports.
- **AI explanation (optional):** for a stored run with predicted anomalies,
  ask a local Ollama model to explain the evidence. The response is shown
  separately and marked unverified.

## How it works

```text
Fake traffic CSV ─┐
Answer-key CSV  ──┼──► Local SQLite database ──► Dashboard
                  │             │
                  │             ├──► Isolation Forest ──► predictions
                  │             │                              │
                  │             │     answer key used only ────┘
                  │             │     for scoring afterwards
                  │             └──► optional local Ollama explanation
                  │
Demo website ─► safe request collector ─► Playwright QA tests ─► reports
```

Two rules matter most:

- **The answer key is for scoring only.** Labels never enter model features,
  training, or AI explanation prompts.
- **The model detects; the AI explains.** The AI cannot invent or change
  anomaly scores, and its output is always labelled unverified.

## Optional extras

### Try the practice website

```bash
python -m src.demo_app
```

Open `http://127.0.0.1:8765`. All accounts are fictional and reset when you
stop the app:

| Username | Password | Role |
|---|---|---|
| `demo_analyst` | `synthetic-analyst-pass` | Support Analyst |
| `demo_manager` | `synthetic-manager-pass` | Operations Manager |
| `demo_qa` | `synthetic-qa-pass` | QA Reviewer |

The demo website is intentionally separate from the dashboard and never reads
or writes the SentinelLens database. To collect safe traffic from it, run:

```bash
python -m src.collection --db data/sentinel_lens.db
```

### Run browser QA tests and reports

```bash
# Run the built-in Playwright QA suite (needs Chrome/Chromium or Playwright browser)
python -m src.qa --db data/sentinel_lens.db

# Print a report for a stored run
python -m src.reports --db data/sentinel_lens.db --run-id <run-id>

# Show recent performance trends
python -m src.reports --db data/sentinel_lens.db --trends --limit 10

# Add an optional local Ollama explanation to a Markdown report
python -m src.reports --db data/sentinel_lens.db --run-id <run-id> --explain
```

For browser tests, install Chromium with
`python -m playwright install chromium`, or let the runner use an installed
Chrome/Chromium.

## Command cheat sheet

| Goal | Command |
|---|---|
| Generate sample CSVs | `python -m src.data.generate` |
| Import CSVs into SQLite | `python -m src.data.importer` |
| Export stored data to CSV | `python -m src.data.export --telemetry-out data/processed/telemetry_export.csv --labels-out data/processed/labels_export.csv` |
| Run a model from the command line | `python -m src.models --db data/sentinel_lens.db` |
| Open the dashboard | `streamlit run app.py` |
| Run tests | `python -m pytest -q` |
| Run the practice website | `python -m src.demo_app` |
| Collect practice-website traffic | `python -m src.collection --db data/sentinel_lens.db` |
| Run Playwright QA tests | `python -m src.qa --db data/sentinel_lens.db` |
| Generate QA reports/trends | `python -m src.reports --db data/sentinel_lens.db --run-id <run-id>` |

Useful optional flags:

```bash
# Custom synthetic dataset
python -m src.data.generate --events 1000 --anomaly-rate 0.10 --seed 7

# Custom import paths
python -m src.data.importer --telemetry data/raw/telemetry.csv --labels data/raw/labels.csv --db data/sentinel_lens.db

# JSON report or trend output
python -m src.reports --db data/sentinel_lens.db --run-id <run-id> --format json --output report.json
python -m src.reports --db data/sentinel_lens.db --trends --format json --output trends.json

# Reproducible model run with custom trees, random state, and split fraction
python -m src.models --db data/sentinel_lens.db --run-id my-run --n-estimators 100 --random-state 42 --train-fraction 0.80
```

The default dataset contains 5,000 traffic events and 5,000 labels, with 250
deliberately unusual events (5%). Generated files are ignored by Git and can
be recreated at any time.

## Privacy and safety

- Use synthetic data only; do not connect to production systems.
- Everything binds to localhost and stores data on your computer.
- Generated CSVs, SQLite databases, virtual environments, and secrets are not
  tracked by Git.
- The answer key stays separate from traffic and model inputs.
- The practice website never stores passwords, tokens, cookies, usernames,
  search terms, or raw paths in its traffic observations.
- Ollama runs locally only; explanations never modify stored data.
- Model artifact files (`joblib`/pickle) must only be loaded from trusted local
  sources.

## Current limitations

- The dashboard is local-only and has no authentication.
- CSV export writes whole tables, not filtered views; telemetry export omits
  collected request metadata and labels by design.
- Time-series charts cover only time buckets that contain events, at hourly or
  daily granularity. They are descriptive charts, not anomaly predictions.
- Dashboard and command-line model runs configure trees, random state, and
  split fraction only. `max_samples` and `contamination` stay fixed at `auto`
  so they cannot be tuned against the answer key. Model-run configuration does
  not change stored runs; reusing a run ID with different settings is rejected.
- Evaluation results are calculated when viewed and are not saved.
- AI explanations are unverified, not saved, require a local Ollama model, and
  are slow on CPU (about 273 seconds measured for 3 anomalies with `qwen3:8b`).
- The practice website is an in-memory teaching demo with only three fictional
  accounts.
- Playwright browser tests need an installed Chromium/Chrome browser and cover
  only the local practice website.
- CSV import expects exact documented headers and skips invalid rows rather
  than guessing or repairing them.

## Project status and roadmap

The full M0–M19 roadmap, architecture, task-level breakdown, acceptance
criteria, and approval/handover rules live in
[`docs/SENTINELLENS_MASTER_BLUEPRINT.md`](docs/SENTINELLENS_MASTER_BLUEPRINT.md).

**Published status (`origin/main`, 2026-12-27):** Milestones 0–13 are
implemented, verified (**594 passed**), and published following explicit owner
approval (Tasks 13.2/13.3 published in commit `52c24d6`).

- **Milestones 0–9:** foundation, dashboard, machine-learning detection,
  evaluation, local AI explanations, practice website, automatic telemetry
  collection, Playwright QA integration, and reports/trends.
- **Milestone 10:** canonical CSV export.
- **Milestone 11:** telemetry time-series charts.
- **Milestone 12:** filterable evaluation-label explorer.
- **Milestone 13 — Configurable and Reproducible Model Runs:** complete and
  published.
  - Task 13.1: dashboard model-run configuration controls — complete.
  - Task 13.2: model-run command-line tool (`python -m src.models`) —
    complete.
  - Task 13.3: reproducibility and configuration parity — complete (dashboard
    and command-line runs use the same pipeline and settings, identical
    settings replay identically, and stored runs stay unchanged).

**Planned, not implemented:** Milestones 14–19 (application registration and
monitoring lifecycle, monitoring lifecycle/configuration, live monitoring
dashboard, endpoint-specific baselines and anomaly intelligence, alerting and
anomaly notifications, end-to-end integration and release readiness). Plans do
not approve implementation; each task requires explicit owner approval.

Development rules:

- SQLite is the source of truth; keep CSV import/export compatible.
- Never use the answer key as a model input.
- Keep the model responsible for detection and the AI responsible for
  explanation.
- Prefer local processing and synthetic data.
- Use additive, versioned, tested database migrations and preserve historical
  data.
- Require explicit owner approval before starting each task and before any
  commit or push.
- Add tests for new behaviour and update the project documentation.

## Technical reference

<details>
<summary>CSV formats and sample columns</summary>

Telemetry CSV columns:

`event_id,timestamp,response_time_ms,error_count,request_volume,cpu_utilization_pct,memory_utilization_pct`

Label CSV columns (evaluation only):

`event_id,is_anomaly,anomaly_type`

Timestamps are UTC ISO 8601 strings. Imports skip malformed and duplicate rows
and report them, so re-importing is safe. Label rows without a matching stored
telemetry event are skipped and reported.

</details>

<details>
<summary>Project layout</summary>

```text
SentinelLens/
├── app.py                    # Streamlit dashboard entry point
├── requirements.txt          # Direct Python dependencies
├── README.md                 # This guide
├── AGENTS.md                 # Instructions for AI development sessions
├── PROJECT_STATUS.md         # Verified current status
├── docs/                     # Master blueprint, session handover, learning journal
├── data/                     # Local generated CSVs and SQLite DB (ignored)
├── artifacts/                # Local model files (ignored)
├── src/
│   ├── data/                 # Generation, validation, storage, import/export
│   ├── dashboard/            # Query helpers and Streamlit interface
│   ├── features/             # Approved features and chronological splitting
│   ├── models/               # Isolation Forest, artifacts, pipeline
│   ├── evaluation/           # Label-safe scoring metrics
│   ├── llm/                  # Local Ollama client and grounded explanations
│   ├── demo_app/             # Independent practice website
│   ├── collection/           # Safe traffic collector for the demo website
│   ├── qa/                   # Playwright runner and analysis
│   └── reports/              # Markdown/JSON reports, trends, explanations
└── tests/                    # Automated pytest suite
```

</details>

<details>
<summary>Developer APIs</summary>

Run a model directly from Python (reads telemetry only, never labels):

```python
from src.data.storage import TelemetryDatabase
from src.models import run_isolation_forest_pipeline

database = TelemetryDatabase("data/sentinel_lens.db")
result = run_isolation_forest_pipeline(database, run_id="local-demo-run")
print(result.stored_run)
```

Score a stored run against labels:

```python
from src.evaluation import evaluate_stored_model_run

database = TelemetryDatabase("data/sentinel_lens.db")
report = evaluate_stored_model_run(database, "local-demo-run")
print(report.precision, report.recall, report.f1_score)
```

Save/load a trusted local model artifact:

```python
from src.models import load_isolation_forest_artifact

# Saving is done with save_isolation_forest_artifact(model, "artifacts/model")
restored_model = load_isolation_forest_artifact("artifacts/model")
```

Ask local Ollama to explain a stored run directly:

```python
from src.llm import OllamaClient, explain_stored_run

database = TelemetryDatabase("data/sentinel_lens.db")
client = OllamaClient(model="qwen3:8b")
explanation = explain_stored_run(database, "local-demo-run", client=client)
print(explanation.summary, explanation.hypotheses, explanation.recommendations)
```

The default Ollama endpoint is `http://127.0.0.1:11434`, only loopback URLs
are accepted, and the default timeout is 600 seconds. Artifact schema version
is `1`; scikit-learn compatibility is recorded in metadata but not
auto-migrated.

</details>

<details>
<summary>Development notes</summary>

Before changing code, read `AGENTS.md`,
`docs/SENTINELLENS_MASTER_BLUEPRINT.md`, `PROJECT_STATUS.md`,
`docs/SESSION_HANDOVER.md`, and `docs/learning_journal.md`.

- Keep telemetry features, model predictions, and evaluation labels separate.
- Preserve additive SQLite migrations and duplicate-safe imports.
- Run the full test suite and appropriate smoke checks before calling a change
  complete.
- Update the project documentation files when behaviour or status changes.
- Obtain explicit owner approval before starting a task and before any commit
  or push.
- Do not commit generated data, databases, virtual environments, or secrets.

</details>
