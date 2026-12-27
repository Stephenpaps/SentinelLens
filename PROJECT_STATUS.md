# SentinelLens Project Status

Last updated: 2026-12-27

## Project overview

SentinelLens is a local, privacy-conscious software QA anomaly monitoring
application. It currently provides a verified synthetic telemetry pipeline:
data generation, CSV validation and ingestion, separate evaluation-label
handling, SQLite storage, and a local Streamlit monitoring dashboard with
in-memory CSV uploads. Milestone 3 Task 3.1 adds a validated numeric
feature-engineering layer, Task 3.2 adds deterministic train/evaluation
splitting and in-memory Isolation Forest training, Task 3.3 adds immutable
event-aligned anomaly predictions and scores, Task 3.4 adds versioned local
model artifact and metadata persistence, and Task 3.5 adds database-backed
model-output storage, a telemetry-to-prediction pipeline, and separate dashboard
model-output display. Milestone 4 adds label-safe evaluation metrics and
dashboard reporting (precision, recall, F1-score, confusion matrix, false
positives, and false negatives). Milestone 5 adds local-only Ollama
explanations grounded in stored telemetry and model outputs, displayed as
unverified generated text separate from observed evidence. Milestone 6 adds
an independent local synthetic demo web application with login, dashboard,
profile, and search workflows and privacy-safe in-memory request
instrumentation. Milestone 7 adds additive versioned SQLite migrations and an
automatic privacy-safe demo telemetry collector. Milestone 8 adds Python
Playwright QA integration with unique test-run IDs, correlated request
telemetry, stored per-test results, run comparison, and operational pattern
detection. Milestone 9 adds deterministic test-run reports, performance
trends, downloadable Markdown/JSON outputs, dashboard report controls, and
evidence-grounded local Ollama explanations. Milestone 10 adds canonical CSV
export for stored telemetry and evaluation labels (CLI and dashboard
downloads), Milestone 11 adds deterministic UTC hourly/daily telemetry
time-series aggregation with dashboard charts, and Milestone 12 adds a
filterable, paginated evaluation-label explorer. Milestone 13 adds configurable
and reproducible model runs: Task 13.1 adds dashboard model-run controls
(trees, random state, and chronological split fraction) and Task 13.2 adds a
model-run CLI (`python -m src.models`) with the same bounds, while keeping
`max_samples` and `contamination` fixed at `auto`. Milestones 0-9 are complete,
verified, and published to `origin/main` on 2026-12-24 following explicit user
approval. Milestones 10-12 and Milestone 13 Task 13.1 are verified (573 tests)
and were committed and pushed to `origin/main` on 2026-12-27 (`f8d7c22`)
following explicit user approval, together with a plain-language README rewrite
for non-technical readers. Milestone 13 Tasks 13.2 and 13.3 were implemented,
verified (**594 tests passing** on 2026-12-27), and committed/pushed to
`origin/main` on 2026-12-27 following explicit owner approval.

The authoritative roadmap for Milestones 0–19, task-level breakdowns,
acceptance-criteria standards, and approval/handover/Git protocols is
`docs/SENTINELLENS_MASTER_BLUEPRINT.md`.

## Executive status (authoritative current state)

- **Current milestone:** Milestone 13 — Configurable and Reproducible Model
  Runs is complete; Milestone 14 is next (not started).
- **Last published milestone/task:** Milestones 0–13 (Tasks 13.1–13.3) on
  `origin/main`, committed/pushed 2026-12-27 following explicit owner approval.
  Published suite: **594 passed**. (Previous published baseline `f8d7c22`:
  Milestones 0–12 + Task 13.1, **573 passed**.)
- **Latest completed task:** Task 13.3 — Reproducibility and configuration
  parity (published). Task 13.2 — Model-run CLI is likewise published. No
  production code changed for Task 13.3.
- **In-progress/uncommitted work:** none for Milestone 13.
- **Pending/next unstarted task:** Milestone 14 Task 14.1 — Application
  identity and registration. **Awaiting explicit owner approval; do not
  start.**
- **Planned/not started:** Milestones 14–19 (approved roadmap baseline in the
  master blueprint; each task requires separate owner approval).
- **Git state:** Tasks 13.2/13.3 and documentation reconciliation were
  committed and pushed to `main` on 2026-12-27 following explicit owner
  approval in commit `52c24d6`
  (`52c24d6b820a5024a557a1f3776bcc00fab20c3c`), followed by a docs-only
  handover update (see `git log -1`).

## Current milestone

- **Current focus:** **Milestone 14 — Application Registration and Monitoring
  Lifecycle** is next (Task 14.1 not started, awaiting explicit owner
  approval). Milestone 13 Tasks 13.1–13.3 are complete and published.
- **Milestone 0 — Baseline preservation:** complete (published).
- **Milestone 1 — Telemetry foundation:** complete.
- **Milestone 2 — Streamlit dashboard:** Tasks 2.1-2.3 complete and verified.
  - Task 2.1 — read-only dashboard query layer and tests: complete.
  - Task 2.2 — stream-based CSV upload validation/import adapter: complete.
  - Task 2.3 — Streamlit dependency and dashboard UI shell: complete.
- **Milestone 3 — ML anomaly detection:** complete.
  - Task 3.1 — ML architecture and feature engineering: complete.
  - Task 3.2 — Isolation Forest implementation and training: complete.
  - Task 3.3 — prediction and anomaly score generation: complete.
  - Task 3.4 — model artifact and metadata management: complete.
  - Task 3.5 — integration with telemetry and dashboard layers: complete.
- **Milestone 4 — ML evaluation:** complete.
  - Separate `src/evaluation` metrics package with label-safe prediction/label
    alignment and immutable `EvaluationReport` results.
  - Precision, recall, F1-score, confusion-matrix counts, and false
    positive/negative details, and the dashboard evaluation report for the
    selected stored run; no labels are used during training or prediction.
- **Milestone 5 — Ollama AI explanations:** complete.
  - Separate `src/llm` package for local-only Ollama inference grounded in
    stored telemetry and model outputs.
  - Evidence and prompt builders never read evaluation labels and forbid the
    model from generating or overriding anomaly predictions or scores.
  - Dashboard displays unverified summaries, hypotheses, and recommendations
    separately from observed evidence, with graceful unavailable, timeout, and
    malformed-response handling.
  - Explanations are not persisted to SQLite; predictions, labels, and model
    runs remain unchanged.
- **Milestone 6 — Local demo web application:** complete.
  - Independent loopback-only standard-library HTTP application in
    `src/demo_app/` (no new dependency, no Streamlit/SQLite imports).
  - Synthetic accounts with salted PBKDF2 password hashes, server-rendered
    escaped HTML, login/logout, dashboard, profile editing, and catalog search.
  - Server-side in-memory sessions (opaque token, one-hour TTL, 256-session
    cap), CSRF protection for state-changing requests, validation, security
    headers, and connection closing after responses.
  - Privacy-safe in-memory request instrumentation storing only a fixed route
    label, allowed HTTP method, status code, duration, and UTC timestamp in a
    bounded deque (500); never paths, queries, form data, credentials, tokens,
    cookies, usernames, profile text, or search terms.
  - No changes to SentinelLens storage, dashboard, ML, evaluation, or Ollama
    layers; demo state resets on restart.
- **Milestone 7 — Automatic telemetry collection:** complete.
  - Additive versioned migrations in `src/data/migrations.py`
    (`BASELINE_SCHEMA_SQL`, versions 1-3, `schema_migrations` tracking):
    nullable `endpoint`, `http_method`, `response_status`, and `test_run_id`
    columns on `telemetry_events` plus `test_runs`/`test_results` tables.
  - `src/collection/` collector subscribes to `RequestInstrumentation`, maps
    each observation to one privacy-safe telemetry row, buffers/flushes in
    batches, supports active test-run association, and samples local process
    CPU/memory with safe 0-100 fallbacks.
  - `python -m src.collection` serves the demo app with automatic collection;
    passwords, tokens, cookies, usernames, paths, queries, profile text, and
    search terms are never stored. Historical CSV imports remain compatible.
- **Milestone 8 — Playwright QA integration:** complete.
  - `src/qa/playwright_runner.py` runs a loopback-only demo server plus
    collector, generates unique `qa-...` run IDs, executes browser tests with
    Python Playwright (system Chrome/Chromium or Playwright browser), isolates
    browser contexts per case, and stores individual/suite results.
  - Every collected request during a run is associated with that run ID;
    infrastructure and browser failures are recorded safely without leaving
    running rows unresolved.
  - `src/qa/analysis.py` summarizes telemetry by run/endpoint/status, compares
    candidate runs against a prior passed or explicit baseline, detects
    deterministic operational/performance patterns, and builds chronological
    trends.
- **Milestone 9 — QA intelligence and reporting:** complete.
  - `src/reports/models.py` builds deterministic per-run reports and
    `src/reports/rendering.py` renders downloadable Markdown/JSON reports and
    performance trends.
  - `src/reports/explanations.py` adds evidence-grounded local Ollama report
    explanations using deterministic report evidence only (labels and raw test
    errors excluded), strict JSON validation, unverified labelling, and
    read-only behavior.
  - Dashboard adds a QA test-runs/report section with test-case results,
    findings, trend preview, Markdown/JSON download buttons, and an optional
    local Ollama explanation button.
- **Milestone 10 — Canonical CSV export:** complete (committed/pushed).
  - `src/data/export.py` renders stored telemetry and evaluation labels as
    canonical import-compatible CSV using exact `TELEMETRY_COLUMNS` and
    `LABEL_COLUMNS` headers, exported to separate files.
  - `python -m src.data.export` supports `--db`, `--telemetry-out`, and
    `--labels-out` (at least one output required; missing/non-file databases
    are rejected). File exports are UTF-8 and written atomically via temp file
    plus `os.replace`; parent directories are created, and directory targets
    are rejected. Export is read-only.
  - Collected request metadata (`endpoint`, `http_method`, `response_status`,
    `test_run_id`) and all evaluation-label columns are excluded from the
    canonical telemetry export; files re-import cleanly into a fresh database.
  - Dashboard adds a Data export section with separate telemetry and
    evaluation-label download buttons (shown only when data exists) and a
    caption explaining the canonical column set and metadata exclusion.
- **Milestone 11 — Telemetry time-series analytics:** complete
  (committed/pushed).
  - `TelemetrySeriesPoint` and `build_telemetry_timeseries()` in
    `src/dashboard/queries.py` aggregate filtered telemetry into deterministic
    chronological UTC hourly or daily buckets (default daily) with event count,
    average response time, total errors, events with errors, and total request
    volume.
  - Reuses validated `TelemetryFilters` (`TelemetryFilters`/`build_telemetry_filters`)
    and reads telemetry only; evaluation labels are never queried or joined.
  - Telemetry explorer adds a "Time-series interval" selector and three
    Streamlit line charts (average response time, total error count, total
    request volume) for the current filters, plus a bucket-count caption.
- **Milestone 12 — Evaluation-label explorer:** complete (committed/pushed).
  - `TelemetryDatabase.query_labels()` accepts optional parameterized
    `event_id_contains` (escaped substring match), `is_anomaly`, and
    `anomaly_type` filters; `LabelFilters`/`build_label_filters()` and
    `query_evaluation_labels(..., filters=...)` expose validated label-only
    queries with pagination.
  - Dashboard adds a separate "Evaluation labels (ground truth, evaluation
    only)" section between telemetry and CSV upload with event-ID substring,
    anomaly-type exact, and status filters, rows-per-page selection (10-100),
    pagination, and a label-only table (`event_id`, `is_anomaly`,
    `anomaly_type`). Labels are never joined to telemetry rows and never used
    as model inputs.
- **Milestone 13 — Configurable and reproducible model runs:** in progress.
  - **Task 13.1 — Dashboard model-run configuration controls:** complete
    (published in `f8d7c22`). Bounded controls for Isolation Forest trees
    (1-500, default 100), random state (0-2^32-1, default 42), and
    chronological training split fraction (0.50-0.95, default 0.80) are passed
    to the existing pipeline and stored in model-run metadata. `max_samples`
    and `contamination` remain fixed at `auto`; stored runs remain immutable;
    labels are never read.
  - **Task 13.2 — Model-run CLI:** complete (committed/pushed 2026-12-27
    following explicit owner approval). `python -m src.models` exposes
    validated `--db`, `--run-id`, `--created-at`, `--n-estimators`/`--trees`,
    `--random-state`, and `--train-fraction` options with the same dashboard
    bounds, requires an existing database file with at least three stored
    events, runs the label-free pipeline, and prints a stored-run summary.
    Published on `origin/main` 2026-12-27 (the earlier `f8d7c22` baseline
    recorded this task as pending).
  - **Task 13.3 — Reproducibility and configuration parity:** complete
    (committed/pushed 2026-12-27 following explicit owner approval).
    `tests/test_model_run_parity.py` (3 tests) proves dashboard/CLI use the
    identical pipeline function and `IsolationForestConfig`/`train_fraction`
    with `auto` guardrails, identical data/config/run ID/`created_at` replay
    byte-for-byte identical stored runs/predictions, label-bearing and
    label-free databases produce identical results, configuration changes
    affect only new runs, and stored runs remain immutable. No production code
    changed; model-run comparison workflow documented in the master blueprint.
- **Milestones 14–19:** planned/not started approved planning baseline:
  - Milestone 14 — Application registration and monitoring lifecycle (Tasks
    14.1–14.5): manage multiple monitored applications without mixing
    telemetry.
  - Milestone 15 — Monitoring lifecycle and configuration (Tasks 15.1–15.5):
    start/stop/pause/resume collector lifecycle, configuration, dashboard
    controls, failure/restart handling.
  - Milestone 16 — Live monitoring dashboard (Tasks 16.1–16.5): bounded recent
    queries, configurable refresh, live metrics, endpoint views, application
    overview/collector status.
  - Milestone 17 — Endpoint-specific baselines and anomaly intelligence (Tasks
    17.1–17.5): endpoint/method baseline architecture/calculation, endpoint-
    aware analysis, baseline-vs-ML dashboard, synthetic validation.
  - Milestone 18 — Alerting and anomaly notifications (Tasks 18.1–18.5):
    architecture/severity, evidence-based generation, persistence/lifecycle,
    dashboard/history, local notifications plus separately approved external
    integrations.
  - Milestone 19 — End-to-end integration and release readiness (Tasks
    19.1–19.5): application-to-report workflow, cross-component regression,
    performance/reliability validation, installation/configuration/
    troubleshooting docs, final release verification.
  Task-level scope, expected files, acceptance criteria, tests, smoke checks,
  and privacy requirements for M13.3 and M14–M19 are defined in
  `docs/SENTINELLENS_MASTER_BLUEPRINT.md`.

## Completed milestones

### Milestone 0 — Baseline preservation

- Existing generator preserved and verified with its original tests.
- Git repository inspected; no prior commits existed.
- `.gitignore` reviewed and extended for local databases and common generated
  or IDE files.

### Milestone 1 — Telemetry foundation

- Synthetic telemetry generator (`src/data/generate.py`) creates 5,000 events
  by default with fixed-seed reproducibility.
- Configurable injected anomalies:
  `latency_spike`, `error_burst`, `traffic_surge`, `resource_pressure`.
- CSV ingestion and validation with malformed-row reporting.
- Separate evaluation-label CSV ingestion.
- SQLite storage with separate `telemetry_events` and `evaluation_labels`
  tables and foreign-key protection.
- Duplicate-safe, idempotent CSV-to-SQLite importer.
- Full test suite for generation, validation, storage, and import.
- README, persistent project memory, and GitHub publication preparation.

### Milestone 2 — Streamlit monitoring dashboard (Tasks 2.1-2.3 complete)

- Approved scope: keep the existing telemetry schema (Option A). Endpoint,
  HTTP method, and status code fields are deferred future enhancements and are
  not present in canonical telemetry.
- `requirements.txt` now declares `streamlit>=1.69,<2.0` alongside
  `pytest>=8.0`; Streamlit 1.69.0 is installed in the local virtual
  environment. Milestone 8 later adds `playwright>=1.66,<2.0` for browser QA
  integration.
- **Task 2.1 complete:** read-only dashboard query layer with no Streamlit code:
  - `TelemetryDatabase.fetch_overview()` returns telemetry aggregates plus
    explicitly named evaluation-label counts from separate queries.
  - `TelemetryDatabase.query_events()` supports parameterized event-ID
    substring, UTC timestamp range, error-state, and response-time filters with
    pagination and a total match count.
  - `TelemetryDatabase.query_labels()` returns paginated evaluation labels
    separately from telemetry.
  - `src/dashboard/queries.py` provides validated `TelemetryFilters`,
    `Pagination`, generic `Page`, filter builder, and typed helper functions.
  - Focused tests cover empty databases, invalid filters, LIKE escaping,
    combined filters, pagination boundaries, and label/telemetry separation.
- **Task 2.2 complete:** Streamlit-free in-memory CSV upload adapter:
  - `src/data/ingestion.py` accepts seekable and non-seekable text or binary
    file-like streams via `read_telemetry_csv_stream()` and
    `read_labels_csv_stream()` without temporary files, sharing the same
    parsing/validation helpers as the preserved path-based readers.
  - UTF-8/UTF-8-BOM decoding, empty streams, schema mismatches, malformed CSV
    syntax, and row-level issues are reported with clear `CsvImportError`
    subclasses; malformed rows and duplicates are still skipped and reported.
  - `src/data/importer.py` adds `import_csv_streams()`,
    `import_telemetry_stream()`, and `import_labels_stream()` reusing the
    existing duplicate-safe and orphan-label-safe import workflow.
  - Telemetry and evaluation labels can be uploaded independently; both
    streams are validated before any database write, and labels are never
    inserted as telemetry. Repeated uploads of the same stream are idempotent.
  - Existing path APIs (`read_telemetry_csv`, `read_labels_csv`,
    `import_csv_dataset`) and CLI remain intact and passing.
- **Task 2.3 complete:** Streamlit dashboard UI shell and tests:
  - `app.py` is now the thin Streamlit entry point calling
    `src/dashboard/ui.py:render_dashboard()`.
  - `src/dashboard/ui.py` builds the UI from the Streamlit-free query helpers
    and stream importer, with testable helpers for filters, row formatting,
    and upload reports.
  - Overview shows total telemetry events, average response time, total error
    count, events with errors, evaluation label count, and evaluation anomaly
    count in separate telemetry/evaluation sections.
  - Telemetry explorer shows a telemetry-only table with event-ID filtering,
    UTC date-range filtering, with/without-error filtering, minimum/maximum
    response-time filters, rows-per-page selection, and pagination.
  - CSV upload provides separate telemetry and evaluation-label uploaders with
    imported, duplicate-skipped, and invalid-row counts, validation errors
    shown in-page, orphan-label warnings, issue details, and automatic
    dashboard refresh after successful import.
  - Follow-up upload-message improvement detects when telemetry and
    evaluation-label files were selected in each other's uploaders, explains
    which file belongs where with expected columns, and preserves original
    exception details in a technical-details expander.
  - Verified with `AppTest`, the real `app.py` entry point, and a headless
    Streamlit server start.
  - Focused tests cover helper functions, empty databases, populated tables,
    filtering, date ranges, pagination, separate uploads, repeated uploads,
    invalid uploads with no partial import, orphan labels, and app startup.

### Milestone 3 — ML anomaly detection (Tasks 3.1-3.5 complete)

- **Task 3.1 complete:** ML architecture and telemetry feature engineering:
  - Added `src/features/engineering.py` using only the Python standard library;
    it accepts existing `TelemetryEvent` records or mapping records with the
    same fields.
  - `prepare_feature_matrix()` selects only the approved numeric features,
    preserves input row order, and returns an immutable `FeatureMatrix` with a
    separate parallel `event_ids` tuple for row-to-event mapping.
  - `FeatureIssue` and `FeaturePreparationError` report all invalid records
    together with record index, event ID when available, field, and reason;
    no partial matrix is returned when validation fails.
  - Validation rejects missing fields, non-numeric values, booleans or
    non-integers for counts, NaN/infinite values, invalid domain ranges
    (`response_time_ms <= 0`, negative counts, percentages outside 0-100),
    blank/invalid event IDs, and duplicate event IDs.
  - Empty input returns an empty matrix with the fixed feature names; valid
    input records are never modified.
  - No scaling or transformation is applied in Task 3.1. Isolation Forest is
    tree-based and generally scale-insensitive; any future preprocessing must
    be fit on training data only to avoid leakage.
  - No Isolation Forest model was trained or implemented in Task 3.1.
- **Approved feature selection:**
  - Included `response_time_ms` (latency signal, detects latency spikes),
    `error_count` (error volume, detects error bursts), `request_volume`
    (traffic load, detects traffic surges), `cpu_utilization_pct` and
    `memory_utilization_pct` (resource pressure signals).
  - Excluded `event_id` (identifier only, preserved separately for row
    mapping), `timestamp` (temporal identifier/ordering, not a modeled numeric
    measurement in this task), `is_anomaly` and `anomaly_type` (ground-truth
    evaluation labels; never model inputs).
  - Endpoint-specific baselines were not possible in Milestone 2; Milestone 7
    later applied the reviewed additive schema migration adding nullable
    endpoint, HTTP method, response status, and test-run metadata.
- **Task 3.2 complete:** Isolation Forest implementation and training:
  - Added `scikit-learn>=1.8,<2.0` to `requirements.txt` and installed
    scikit-learn 1.10.0 into `.venv` (transitively installing scipy 1.18.1,
    joblib 1.6.0, threadpoolctl 3.8.0, and cloudpickle 3.1.3; numpy 2.5.5 was
    already present).
  - Hardened `FeatureMatrix.__post_init__` so directly constructed matrices
    enforce event-ID uniqueness/non-empty strings and all feature domain rules,
    not only finite-value and width checks.
  - Added `src/features/splitting.py` with `split_feature_matrix()`, which
    creates deterministic chronological train/evaluation partitions (default
    80/20), preserves feature order and event-ID mapping, rejects invalid
    fractions and insufficient data, and never accesses labels.
  - Added `src/models/isolation_forest.py` with:
    - `IsolationForestConfig`: validated immutable configuration with defaults
      `n_estimators=100`, `max_samples="auto"`, `contamination="auto"`, and
      `random_state=42`.
    - `TrainedIsolationForest`: immutable in-memory training result containing
      the fitted estimator, fixed feature names, config, and training row count.
    - `train_isolation_forest()`: consumes a validated `FeatureMatrix`, rejects
      empty/single-row data and out-of-range `max_samples`, fits the estimator
      with `n_jobs=1`, and returns the fitted result. Evaluation labels are
      never accepted or loaded.
  - Exported the new APIs from `src/features/__init__.py` and
    `src/models/__init__.py`.
  - No feature scaling or transformation was added; no predictions, anomaly
    scores, model artifact persistence, database schema changes, or dashboard
    integration were added (Tasks 3.3-3.5 remain).
  - Verified on the local 5,000-event SQLite database without reading labels:
    4,000 chronological training rows and 1,000 held-out evaluation rows; fitted
    100 trees over 5 features with resolved `max_samples_=256` and
    `offset_=-0.5` under `contamination="auto"`.
- **Task 3.3 complete:** Prediction and anomaly score generation:
  - Added immutable `PredictionResult` (`event_ids`, `predicted_anomalies`,
    `anomaly_scores`) and `predict_isolation_forest(model, matrix)` in
    `src/models/isolation_forest.py`.
  - Predictions preserve `matrix.event_ids` order and mapping; `predicted_anomalies`
    map scikit-learn's `-1` outlier label to `True`; `anomaly_scores` negate
    `score_samples` so higher values mean more anomalous.
  - Empty matrices return empty results; non-model/non-matrix inputs raise
    `TypeError`; result construction validates lengths, unique non-empty event
    IDs, boolean predictions, and finite numeric scores.
  - Evaluation labels are never accepted, read, or exposed; no evaluation
    metrics, persistence, database writes, or dashboard changes were added.
  - Exported the prediction API from `src/models/__init__.py`.
  - Verified on the local database smoke test: 1,000 held-out rows produced
    1,000 aligned predictions, 83 model-predicted anomalies, score range
    (0.353420, 0.685657), and no labels accessed (no quality claim).
- **Task 3.4 complete:** Model artifact and metadata management:
  - Added `src/models/artifacts.py` and exported its public API from
    `src/models/__init__.py`.
  - `save_isolation_forest_artifact(model, artifact_dir)` writes a fitted
    scikit-learn estimator to `model.joblib` (joblib, already installed with
    scikit-learn; no new dependency) and versioned `metadata.json` containing
    schema version `1`, model type, scikit-learn/Python versions, fixed feature
    names, validated config, training row count, model filename, and a SHA-256
    checksum of the model file. Temporary files are replaced into place and
    cleaned up on failure.
  - `load_model_artifact_metadata()` parses and strictly validates metadata;
    `load_isolation_forest_artifact()` verifies metadata, schema version,
    checksum, estimator type, fitted state, configuration/estimator params, and
    feature count before reconstructing `TrainedIsolationForest`. Corrupt,
    missing, mismatched, unsupported, or non-Isolation-Forest artifacts raise
    `ModelArtifactError`.
  - `ModelArtifactMetadata` is immutable and validates its fields. No labels,
    predictions, database rows, model-output tables, or dashboard changes were
    added. The artifact format uses joblib/pickle, so only trusted local
    artifacts should be loaded.
  - Verified roundtrip on the local database without reading labels: trained
    model saved to a temporary artifact directory and reloaded with identical
    config, metadata, checksum verification, and predictions for the 1,000
    held-out rows.
  - Focused tests: **43 passed** (`tests/test_model_artifacts.py`); full suite:
    **271 passed**.
- **Milestone 4 complete:** Label-safe ML evaluation and dashboard reporting:
  - Added `src/evaluation/__init__.py` and `src/evaluation/metrics.py`, kept
    separate from feature preparation, training, and prediction. Training and
    prediction code never import evaluation labels or metrics.
  - Added immutable `EvaluationMismatch` and `EvaluationReport` dataclasses with
    counts, precision, recall, F1-score, and false-positive/false-negative
    details. Undefined precision/recall/F1 values are `None` and displayed as
    `N/A` rather than fabricated numbers.
  - `evaluate_model_predictions(predictions, labels, *, run_id=None)` aligns
    predictions and ground-truth labels by event ID, rejects duplicate IDs and
    invalid records, excludes predictions without labels, and reports labels
    for unpredicted events as ignored.
  - `evaluate_stored_model_run(database, run_id)` loads stored predictions and
    separate labels read-only, validates the run exists, and returns an
    `EvaluationReport`; it does not mutate telemetry, labels, runs, or
    predictions.
  - Added `query_model_evaluation(database, run_id)` to the Streamlit-free
    dashboard query layer and exported `query_model_evaluation()`.
  - Extended the "Model outputs" dashboard section with an evaluation report
    for the selected run: precision, recall, F1-score, evaluated prediction
    count, two-row confusion matrix, missing/ignored count caption, and bounded
    false-positive and false-negative tables (first 50 cases each plus counts).
    A run with no matching labels shows an explicit informational state.
  - Added dashboard helpers `format_evaluation_metric()`,
    `confusion_matrix_rows()`, `evaluation_mismatch_row()`, and
    `render_model_evaluation()`.
  - Added `tests/test_evaluation.py` (15 tests) plus one query-helper test in
    `tests/test_dashboard_queries.py` and three dashboard UI tests in
    `tests/test_dashboard_ui.py`; total evaluation additions: 19 tests.
  - Focused Milestone 4 run: **66 passed** across `tests/test_evaluation.py`,
    `tests/test_dashboard_queries.py`, and `tests/test_dashboard_ui.py`; full
    suite: **325 passed**.
  - Copied-database smoke test under `/tmp/opencode` using a default Isolation
    Forest run on the 5,000-event local dataset copy: 1,000 predictions
    evaluated, 0 missing labels, 4,000 labels for unpredicted training events
    ignored, TP=49, TN=916, FP=34, FN=1, precision `0.5903614457831325`,
    recall `0.98`, F1 `0.7368421052631579`; stored labels remained unchanged.
    The original local database remains at 5,000 events, 5,000 labels, and 0
    model runs.
- **Task 3.5 complete:** Integration with telemetry and dashboard layers:
  - Added additive SQLite tables `model_runs` and `model_predictions` in
    `src/data/storage.py`; telemetry and evaluation-label schemas are unchanged,
    and no endpoint/method/status columns were added.
  - Added `ModelRunMetadata`, `StoredModelRun`, and `ModelPrediction` validated
    immutable dataclasses. `TelemetryDatabase.insert_model_run()` writes one
    run and its predictions in a single transaction, rejects missing telemetry
    events through the foreign key, is idempotent for identical `run_id`
    replays, and rejects conflicting metadata/predictions.
  - Added model-output query methods (`fetch_model_runs()`, `get_model_run()`,
    `count_model_runs()`, `fetch_model_predictions()`,
    `query_model_predictions()`) and extended `fetch_overview()` with separate
    model-run, stored-prediction, and predicted-anomaly counts.
  - Added `src/models/pipeline.py` with `ModelRunResult` and
    `run_isolation_forest_pipeline()`, integrating defensive database reads,
    feature preparation, chronological splitting, training, prediction, and
    model-output storage without reading evaluation labels. Defaults remain an
    80/20 split and `contamination="auto"`, `max_samples="auto"`,
    `random_state=42`.
  - Added Streamlit-free dashboard helpers `query_model_runs()` and
    `query_model_predictions()`, plus separate dashboard overview model-output
    metrics and a "Model outputs" section that can run the default pipeline,
    list stored runs, and preview stored event-aligned predictions without
    joining telemetry or evaluation labels.
  - Added integration tests in `tests/test_model_pipeline.py`, model-output
    storage tests in `tests/test_storage.py`, query tests in
    `tests/test_dashboard_queries.py`, and dashboard model-output tests in
    `tests/test_dashboard_ui.py`.
  - Focused Task 3.5 run: **95 passed** across the four affected test files;
    full suite: **306 passed**.
  - Local copied-database smoke test without reading labels: 5,000 events,
    4,000 training rows, 1,000 stored predictions, 83 predicted anomalies,
    idempotent replay `True`, labels unchanged `True`, stored predictions
    matched returned predictions. Local project database remains at 5,000
    telemetry events and 5,000 evaluation labels with empty model-output tables.
- **Milestone 5 complete:** Local Ollama AI explanations and dashboard display:
  - Added a separate `src/llm/` package so explanations remain independent from
    training, prediction, and evaluation:
    - `src/llm/models.py`: immutable `AnomalyEvidence`, `TelemetrySummary`,
      `ExplanationEvidence`, and `GroundedExplanation` with validation.
    - `src/llm/prompts.py`: strict system prompt, JSON response schema, and
      deterministic evidence-grounded prompt builder containing exact telemetry
      and ML results and no evaluation labels.
    - `src/llm/client.py`: standard-library local-only `OllamaClient` targeting
      `/api/generate` on `localhost`, `127.0.0.1`, or `::1` only, with
      `think=False`, `temperature=0`, non-streaming requests, structured JSON
      schema, default model `qwen3:8b`, default timeout 600 seconds, and mapped
      `OllamaUnavailableError`, `OllamaTimeoutError`, and
      `OllamaResponseError` failures.
    - `src/llm/explanations.py`: `build_explanation_evidence()` selects the top
      predicted anomalies by descending stored anomaly score (default 5, max
      20) and telemetry averages across stored events without reading labels;
      `parse_explanation_response()` validates exact response keys;
      `explain_stored_run()` requires predicted anomalies, calls Ollama, and
      never writes to SQLite or mutates predictions/runs/labels.
    - `src/llm/__init__.py`: public exports.
  - Extended `src/dashboard/ui.py` with `explanation_evidence_row()` and
    `render_model_explanation()` inside the selected-run "Model outputs"
    section: displays observed evidence separately from unverified generated
    summary/hypotheses/recommendations, uses a spinner during local inference,
    disables generation for zero-anomaly runs or blank model names, and shows
    timeout/unavailable/response/error states gracefully.
  - Added 53 focused tests in `tests/test_llm_explanations.py` covering evidence
    selection/order/summary, label independence, prompt grounding and no
    override, local URL/options/request payload validation, transport/HTTP/
    response errors, JSON parsing, service behavior, no-anomaly handling, and
    database preservation. Added 7 explanation dashboard tests in
    `tests/test_dashboard_ui.py` (33 total in that file). Total Milestone 5
    additions: 60 tests.
  - Focused Milestone 5 run: **86 passed** across
    `tests/test_llm_explanations.py` and `tests/test_dashboard_ui.py`; full
    suite: **385 passed**.
  - Live local Ollama smoke test on a copied database under `/tmp/opencode`:
    default Isolation Forest pipeline stored 1,000 predictions and 83 predicted
    anomalies; evidence selected 3 anomalies ordered `EVT-004721`,
    `EVT-004240`, `EVT-004364`; `qwen3:8b` returned valid structured JSON in
    273.27 seconds on CPU; stored predictions and labels remained unchanged and
    explanations were not persisted. An earlier 120-second attempt timed out on
    CPU, so the default timeout was raised to 600 seconds for the dashboard's
    default 5-anomaly call. The original local database remains at 5,000
    events, 5,000 labels, and 0 model runs.
- **Milestone 6 complete:** Independent local synthetic demo web application:
  - Added untracked `src/demo_app/` package (`__init__.py`, `__main__.py`,
    `data.py`, `state.py`, `views.py`, `instrumentation.py`, `server.py`):
    - `data.py`: three fictional accounts with synthetic credentials stored
      only as salted PBKDF2 hashes and twelve fictional knowledge-base items;
      thread-safe repository with constant-time password comparison and
      validated profile updates; bounded case-insensitive catalog search
      (max 20 results).
    - `state.py`: in-memory `DemoApplication` with opaque session tokens,
      one-hour session TTL, 256-session cap with oldest eviction, CSRF tokens
      required for profile updates and logout, and no SQLite access.
    - `views.py`: server-rendered HTML pages for login, dashboard, profile,
      search, not-found, and error states; all dynamic values and messages are
      HTML-escaped.
    - `instrumentation.py`: immutable validated `RequestObservation` and
      bounded thread-safe `RequestInstrumentation` storing only allowed route
      label, allowed method, status code, duration, and UTC timestamp; observer
      failures are isolated; sensitive data is never accepted.
    - `server.py`: `DemoHTTPServer`/`DemoRequestHandler` bound only to
      `127.0.0.1` or `localhost`; routes for `/`, `/login`, `/logout`,
      `/dashboard`, `/profile`, `/search`; bounded form/query parsing; 303
      redirects, 400 bad-request handling, 404, 405 with `Allow`, safe 500
      page; security headers; `Connection: close` to avoid unread-body
      desynchronization; startup message flushed to stdout.
    - `__main__.py`: `python -m src.demo_app` CLI with `--host`
      (`127.0.0.1`/`localhost`) and `--port` (default 8765).
  - Verification hardening applied to the existing untracked demo-app code:
    - `instrumentation.record()` rejects boolean duration values before
      coercion instead of accepting `True`/`False`.
    - `DemoSession.csrf_token` is excluded from `repr()` like the session token.
    - HTTP responses close connections to prevent unread form bodies from
      being parsed as pipelined requests; startup listener message flushes.
  - Added `tests/test_demo_app.py` with 95 focused tests covering synthetic
    accounts/password hashing, repository validation, profile validation,
    catalog search/limits, sessions/TTL/limits/CSRF/authentication, request
    observation validation and bounded instrumentation, subscriber isolation,
    HTML escaping for every view, live local HTTP workflows (login, logout,
    dashboard, profile, search, 404/405/400/500, malformed/oversized forms,
    security headers), privacy-safe observations with no secret leakage, CLI
    argument handling, and source-level independence from SentinelLens layers.
  - Focused Milestone 6 run: **95 passed** (`tests/test_demo_app.py`); full
    suite: **480 passed**.
  - Live subprocess smoke test via `python -m src.demo_app --host 127.0.0.1
    --port 8766`: startup line printed, `GET /` 200, login redirect 303,
    dashboard 200 with welcome content, `GET /search?q=privacy` 200 with 2
    results, profile save 200, logout 303 to `/login`, empty stderr. Local
    database verified unchanged at 5,000 telemetry events, 5,000 labels, and
    0 model runs/predictions.

## Roadmap status (Milestones 4-19)

Milestones 0-9 are complete, verified, and committed/pushed to `origin/main` on
2026-12-24 following explicit user approval. Milestones 10-12 and Milestone 13
Task 13.1 are complete, verified (published `f8d7c22` archived suite: 573
tests passing), and committed/pushed to `origin/main` on 2026-12-27 (`f8d7c22`)
following explicit user approval. Milestone 13 Tasks 13.2 and 13.3 are
complete, verified (**594 tests passing**), and committed/pushed to
`origin/main` on 2026-12-27 following explicit owner approval. Milestones
14–19 are planned/not
started; their authoritative task-level planning baseline is
`docs/SENTINELLENS_MASTER_BLUEPRINT.md`.

- **Milestone 4 — ML Evaluation:** complete.
  - separate evaluation package compares stored predictions with
    ground-truth labels only at reporting time
  - precision, recall, F1-score, confusion matrix, false positives, and false
    negatives
  - predictions without labels and labels for unpredicted events are excluded
    with explicit counts; undefined metrics display as `N/A`
  - dashboard model outputs show evaluation metrics, confusion matrix, and
    bounded false-positive/false-negative tables
  - evaluation never modifies telemetry, labels, model runs, or predictions
- **Milestone 5 — Ollama AI Explanations:** complete.
  - local-only Ollama inference grounded in actual telemetry and ML results
  - LLM never generates or overrides anomaly predictions or scores
  - evidence-grounded summaries, hypotheses, and recommendations marked
    unverified
  - graceful handling for unavailable Ollama, missing model, timeouts, and
    malformed responses
  - evaluation labels excluded from evidence and prompts; explanations not
    persisted
- **Milestone 6 — Local Demo Web Application:** complete.
  - independent `src/demo_app/` loopback-only standard-library HTTP app
  - synthetic accounts and data, login/logout, dashboard, profile, and search
  - server-side in-memory sessions, CSRF, escaped HTML, security headers
  - privacy-safe in-memory request observations for later telemetry collection
  - no SentinelLens SQLite/dashboard integration yet
- **Milestone 7 — Automatic Telemetry Collection:** complete.
  - automatic `DemoTelemetryCollector` subscribed to the independent demo app's
    privacy-safe request observations and a `python -m src.collection` runner
  - captured timestamp, fixed endpoint label, HTTP method, status code,
    duration, error count, per-request volume, and best-effort local process
    CPU/memory percentages
  - reviewed additive schema migration versions 1-3 with `schema_migrations`,
    nullable request metadata columns, and `test_runs`/`test_results` tables
  - legacy/CSV historical data preserved with NULL metadata; no passwords,
    tokens, cookies, usernames, query strings, profile text, or search terms
    collected
- **Milestone 8 — Playwright QA Integration:** complete.
  - Python Playwright runner built a temporary loopback demo server and
    collector per run with unique test-run IDs
  - correlated every collected request during a run with stored individual
    test results via `test_run_id`
  - suite-level results, per-case results, browser/context isolation, missing-
    browser infrastructure error handling
  - cross-run summaries, baseline comparison, deterministic operational
    pattern detection, and chronological performance trends
- **Milestone 9 — QA Intelligence and Reporting:** complete.
  - deterministic test-run reports with case results, endpoint telemetry
    summary, baseline comparison, and evidence-backed findings
  - downloadable Markdown and JSON reports plus Markdown/JSON performance
    trends through CLI and dashboard
  - local Ollama report explanation grounded only in deterministic report
    evidence, strictly parsed, marked unverified, and never mutating stored
    data; labels and raw test error messages excluded from prompts
- **Milestone 10 — Canonical CSV Export:** complete (committed/pushed).
  - read-only canonical telemetry and evaluation-label exports using exact
    ingestion headers
  - separate files for telemetry and labels; collected request metadata and
    labels excluded from telemetry CSV
  - atomic UTF-8 file writes, missing-database/directory validation, CLI, and
    dashboard download buttons
- **Milestone 11 — Telemetry Time-Series Analytics:** complete
  (committed/pushed).
  - deterministic UTC hourly/daily bucketing of filtered telemetry
  - event counts, average response time, error totals, error-event counts,
    and request-volume totals
  - telemetry-only queries and three dashboard line charts
- **Milestone 12 — Evaluation-Label Explorer:** complete (committed/pushed).
  - optional event-ID substring, anomaly-status, and anomaly-type label filters
  - label-only filtered queries with pagination and validation
  - separate dashboard label table and filters that never mix with telemetry
- **Milestone 13 — Configurable and Reproducible Model Runs:** in progress.
  - **Task 13.1 — Dashboard model-run configuration controls:** complete
    (published in `f8d7c22`); bounded trees (1-500), random state (0-2^32-1),
    and training split fraction (0.50-0.95) controls; `max_samples`/
    `contamination` fixed at `auto`; immutable stored runs; labels never read.
  - **Task 13.2 — Model-run CLI:** complete (committed/pushed 2026-12-27);
    `python -m src.models` with validated flags matching dashboard bounds,
    existing-file and minimum-event checks, label-free pipeline execution, and
    a stored-run summary.
  - **Task 13.3 — Reproducibility and configuration parity:** complete
    (committed/pushed 2026-12-27); dashboard/CLI pipeline parity, deterministic
    byte-identical replay, label-free equivalence, and stored-run immutability
    verified by `tests/test_model_run_parity.py` (see master blueprint).
- **Milestones 14–19 — planned/not started:** application registration and
  monitoring lifecycle; monitoring lifecycle/configuration; live monitoring
  dashboard; endpoint-specific baselines/anomaly intelligence; alerting/
  notifications; end-to-end integration/release readiness. Full task breakdown,
  acceptance criteria, tests, smokes, and privacy checks are in
  `docs/SENTINELLENS_MASTER_BLUEPRINT.md`; no implementation is approved or
  claimed.

## Architectural principles

- SQLite remains the canonical database.
- CSV import and canonical CSV export are supported.
- Ground-truth labels must never enter model feature inputs.
- ML is responsible for detection; Ollama is responsible for explanation.
- Local inference is preferred.
- Build incrementally and test every milestone.
- Preserve backward compatibility wherever possible.
- Use only synthetic data and the user's own local demo application or
  explicitly authorized environments.

## Current implementation

- The default generated dataset in `data/raw/` contains 5,000 telemetry events
  and 5,000 matching labels, including 250 injected anomalies.
- The local SQLite database `data/sentinel_lens.db` contains 5,000 telemetry
  events and 5,000 evaluation labels after import and is at schema version 3
  (additive migration applied; historical metadata columns remain NULL; 0
  collected demo rows, 0 QA test runs, 0 model runs, and 0 model predictions).
- The Streamlit dashboard in `app.py` provides overview metrics, a filtered
  and paginated telemetry explorer with hourly/daily time-series line charts,
  a separate filterable/paginated evaluation-label table, separate in-memory
  CSV uploads using the stream import adapter, and canonical telemetry/label
  CSV download buttons (collected request metadata excluded).
- Verified against the local database through the real `app.py` entry point:
  5,000 telemetry events, average response time about 199.37 ms, 8,327 total
  recorded errors across 3,892 events with errors, 5,000 evaluation labels, and
  250 evaluation anomalies; table shows 50 rows on page 1 of 100.
- A headless Streamlit server start was verified with
  `streamlit run app.py --server.headless true`.
- Verified feature preparation against the local SQLite database: 5,000
  telemetry events produced a 5,000-row, 5-feature matrix with matching event
  IDs and no evaluation-label fields.
- Verified Task 3.2 training against the local SQLite database without
  accessing labels: the 5,000 events split chronologically into 4,000 training
  rows and 1,000 held-out evaluation rows, and an Isolation Forest with 100
  trees fitted the 5 approved features.
- Verified Task 3.3 prediction against the local database without accessing
  labels: the 1,000 held-out rows produced event-aligned predictions and finite
  anomaly scores (83 predicted anomalies by the model; this is not a quality
  metric).
- Verified Task 3.4 artifact persistence against the local database without
  accessing labels: saving and reloading a 4,000-row trained model in a
  temporary directory restored identical config, metadata, checksum
  verification, and predictions for all 1,000 held-out rows.
- Verified Task 3.5 pipeline/database integration against a temporary copy of
  the local database without accessing labels: 4,000 training rows and 1,000
  held-out rows produced 1,000 stored predictions, 83 predicted anomalies, an
  idempotent replay, and unchanged labels. The project database itself retains
  5,000 telemetry events, 5,000 labels, and empty model-output tables.
- Verified Milestone 4 evaluation against a temporary copy of the local database:
  a default Isolation Forest run produced 1,000 predictions evaluated against
  1,000 matching labels (0 missing labels; 4,000 labels for unpredicted training
  events ignored), with TP=49, TN=916, FP=34, FN=1, precision ~0.5904,
  recall 0.98, and F1 ~0.7368; stored labels were unchanged. Evaluation results
  are calculated on demand and are not persisted.
- Verified Milestone 5 live local Ollama explanations against a temporary copy
  of the local database under `/tmp/opencode`: evidence selected the top 3
  predicted anomalies by descending stored anomaly score (out of 83 predicted
  anomalies from 1,000 stored predictions), `qwen3:8b` returned valid structured
  JSON with summary, hypotheses, and recommendations in 273.27 seconds on CPU,
  and stored predictions/labels remained unchanged; explanations are not
  persisted. The default request timeout is 600 seconds.
- Verified Milestone 6 demo app through 95 focused tests and a live subprocess
  smoke test: loopback-only server, synthetic login/logout/dashboard/profile/
  search workflows, CSRF and HTML-escaping checks, privacy-safe in-memory
  observations (no sensitive values), and unchanged local SQLite database.
  Demo accounts/sessions/profile edits/observations are in-memory only and
  reset on restart; no demo data is persisted.
- Verified Milestones 7-9 through 63 focused new tests and the full **543
  passed** suite (2026-12-24):
  - `tests/test_telemetry_collection.py` (30 tests): versioned migrations for
    fresh/legacy/partial/CSV-imported databases, immutable collected-event and
    QA models, row/status validation, duplicate-safe inserts, collector
    buffering/flush/error isolation/test-run association, local resource
    sampler clamping/fallbacks, collection CLI shutdown flush, and live demo
    requests proving no secrets/queries/profile text are stored.
  - `tests/test_qa_integration.py` (10 tests): telemetry summaries, default and
    explicit baseline comparisons, deterministic operational pattern
    thresholds, trend ordering/bounds, dashboard query helpers, Playwright
    validation/browser resolution, missing-browser error finalization, live
    Playwright pass/failure correlation tests, and QA CLI paths.
  - `tests/test_qa_reports.py` (23 tests): deterministic report building,
    Markdown/JSON rendering and downloads, trend rendering, label-free
    explanation evidence/prompts, strict response parsing, read-only local
    Ollama generation with fake transport, report CLI outputs/errors, and
    dashboard QA section/report controls/explanation display.
  - Live CLI smoke (2026-12-24): collection CLI captured safe search/login
    request rows and flushed 2 rows on interrupt without storing query/query
    credentials; Playwright CLI ran two full 6-test suites (21 telemetry rows
    each, status passed); report CLI rendered comparison with prior run and
    performance trends. A copy of the local database migrated to schema version
    3 while preserving 5,000 telemetry events and 5,000 labels.
- Verified Milestone 13 Task 13.3 through 3 new tests and the full **594
  passed** suite (2026-12-27):
  - `tests/test_model_run_parity.py` (3 tests): dashboard (`AppTest`) and CLI
    converge on the identical `run_isolation_forest_pipeline` with identical
    `IsolationForestConfig` (including `auto` guardrails) and
    `train_fraction`; same data/config/run ID/`created_at` replay produces
    byte-for-byte identical raw `model_runs`/`model_predictions` rows across a
    label-bearing dashboard database and a label-free CLI database and on
    idempotent replay; configuration changes via CLI/dashboard affect only new
    runs while earlier stored runs/predictions and labels remain unchanged.
  - Focused parity/CLI/controls/pipeline run: **39 passed**; full suite
    **594 passed**. Copy smoke on `/tmp/opencode/m133-smoke/copy.db` ran the
    identical CLI twice (`smoke-parity-1`, 12 trees, random state 9, split
    0.70) with identical summaries (3,500 training rows, 1,500 predictions, 162
    predicted anomalies) and exactly one stored run; original database
    SHA-256 remained
    `5051af3abe4d5b415663a4a1a47225791ae7237c5fa9fef7dd9bfb1c875ff994`.
    No production code, dependency, or schema changed.
- Verified Milestone 13 Task 13.2 through 18 new tests and the full **591
  passed** suite (2026-12-27):
  - `tests/test_model_cli.py` (18 tests): custom configuration stored and
    summarized (UTC-normalized timestamp, `auto` guardrails, training/prediction
    counts, predictions), dashboard defaults and generated `cli-<UTC>` run ID,
    label-free equivalence between label-bearing and label-free databases,
    out-of-range configuration rejection (trees 0/501, random state -1/2^32,
    split 0.49/0.951/nan/inf), `--trees` alias, missing-file/directory
    rejection, minimum three-event requirement, idempotent replay plus
    conflicting-replay rejection, invalid run ID/timestamp rejection, and
    summary formatter validation.
  - Focused CLI run: **18 passed**; full suite **591 passed**. CLI smoke on
    `/tmp/opencode/m13-cli-smoke/copy.db` stored `smoke-cli-1` with 12 trees,
    random state 9, split 0.70, `auto` guardrails, 3,500 training rows, 1,500
    predictions, and 162 predicted anomalies; the copy retained 5,000
    events/labels and the original database SHA-256 remained
    `5051af3abe4d5b415663a4a1a47225791ae7237c5fa9fef7dd9bfb1c875ff994`.
- Verified Milestone 13 Task 13.1 through 3 new tests and the full **573
  passed** suite (2026-12-27):
  - `tests/test_model_run_controls.py` (3 tests): default controls store the
    existing default configuration, custom trees/random-state/split values are
    stored and reflected in predictions/table, and later configuration changes
    apply only to the next new run while the prior stored run stays identical.
  - Focused model-control/UI/QA regression run: **59 passed**; full suite
    **573 passed**. These AppTest runs use isolated pytest `tmp_path`
    databases; the original local database was not modified.
  - Copy smoke under `/tmp/opencode/m13-smoke`: Streamlit `AppTest` set 11
    trees, random state 7, and a 0.75 split on a copy of the 5,000-event
    database; the stored run recorded those settings with 3,750 training rows
    and 1,250 predictions, `max_samples`/`contamination` stayed `auto`, and
    the copy retained 5,000 events/labels. Original
    `data/sentinel_lens.db` SHA-256 remained
    `5051af3abe4d5b415663a4a1a47225791ae7237c5fa9fef7dd9bfb1c875ff994`.
- Verified Milestones 10-12 through 27 new tests and the full **570 passed**
  suite (2026-12-27):
  - `tests/test_data_export.py` (9 tests): header-only empty exports, record
    type validation, exact round-trip through ingestion and fresh-database
    import, canonical headers with collected metadata excluded, atomic writes
    without temp leftovers, directory/non-database validation, CLI outputs and
    errors, and dashboard download controls for populated/empty databases.
  - `tests/test_dashboard_analytics.py` (10 tests): daily/hourly aggregate
    values and ordering, filter reuse (errors, UTC dates, escaped wildcards,
    response bounds), label non-access, empty/error validation, immutability,
    point validation, chart-row helper, and dashboard interval switch/filter
    behavior with three chart elements.
  - `tests/test_label_explorer.py` (5 tests): label-only table rows,
    dashboard filtering/pagination/separate tables, page-size changes, normal
    filter/empty state, and read-only filtered query helper.
  - Added filter tests to `tests/test_storage.py` (1 new test) and
    `tests/test_dashboard_queries.py` (2 new tests).
  - Updated the QA dashboard privacy assertion in `tests/test_qa_reports.py`
    so evaluation-label values may appear only in the dedicated label-explorer
    table and never in markdown/warnings/errors/info or telemetry/QA tables.
  - Smoke under `/tmp/opencode/m10-smoke` using a copy of the local database:
    CLI exported 5,000 telemetry and 5,000 label rows with exact canonical
    headers; re-importing both files into a fresh database reproduced all
    5,000 events and labels exactly; hourly analytics produced 417 buckets and
    daily analytics 18 buckets covering all 5,000 events; Streamlit `AppTest`
    rendered the real-data dashboard without exceptions (2 tables, 2 download
    buttons). The original `data/sentinel_lens.db` hash and row counts stayed
    unchanged (5,000 events, 5,000 labels, 0 model runs/predictions).
- Generated CSV files and SQLite databases are ignored by Git and must be
  recreated locally using the documented commands.

## Existing modules and responsibilities

| Module | Responsibility |
|---|---|
| `src/data/generate.py` | Generate deterministic synthetic telemetry and labels; write CSV files and provide generator CLI |
| `src/data/ingestion.py` | Validate path-based or in-memory telemetry/label CSV headers/rows; report issues; skip malformed rows and duplicates |
| `src/data/migrations.py` | Versioned additive SQLite schema migrations (baseline, nullable request metadata, QA test-run/result tables) |
| `src/data/storage.py` | SQLite repository and schema initialization via migrations for telemetry, labels, collected request metadata, model runs/predictions, QA runs/results, overview counts, and filtered/paginated queries |
| `src/data/importer.py` | Orphan-safe, idempotent path- or stream-based CSV-to-SQLite import workflow and CLI |
| `src/data/export.py` | Read-only canonical CSV rendering/export for telemetry and labels, atomic file writer, and `python -m src.data.export` CLI |
| `src/dashboard/queries.py` | Streamlit-free typed filter/pagination/overview helpers, telemetry time-series aggregation, label-filter queries, and model-output read-only query helpers |
| `src/dashboard/ui.py` | Streamlit dashboard UI: overview, telemetry explorer with time-series charts, evaluation-label explorer, CSV upload/download sections, separate model outputs/run trigger, and UI helpers |
| `src/features/engineering.py` | Numeric telemetry feature selection, validation, immutable matrix, and event-ID mapping |
| `src/features/splitting.py` | Deterministic chronological train/evaluation feature-matrix splitting |
| `src/models/isolation_forest.py` | Isolation Forest configuration, training, event-aligned predictions/scores, and validation |
| `src/models/artifacts.py` | Local model artifact/metadata persistence, versioning, checksum validation, and safe loading checks |
| `src/models/pipeline.py` | Database-backed telemetry-to-feature-to-model-to-prediction pipeline with idempotent model-output storage |
| `src/evaluation/metrics.py` | Label-safe prediction/label alignment, evaluation metrics, confusion matrix, and false-positive/false-negative details |
| `src/llm/models.py` | Immutable grounded-evidence and unverified-explanation data models with validation |
| `src/llm/prompts.py` | Evidence-only prompt builder, strict system prompt, and JSON response schema |
| `src/llm/client.py` | Local-only standard-library Ollama HTTP client with bounded options and error mapping |
| `src/llm/explanations.py` | Evidence selection, strict response parsing, and stored-run explanation service |
| `src/demo_app/data.py` | Synthetic demo accounts, PBKDF2 password hashes, validated profile updates, and bounded catalog search |
| `src/demo_app/state.py` | In-memory demo sessions, TTL/session cap, CSRF checks, and authenticated demo services |
| `src/demo_app/views.py` | Escaped server-rendered HTML pages for demo login, dashboard, profile, search, and error states |
| `src/demo_app/instrumentation.py` | Privacy-safe validated in-memory request observations and observer subscriptions |
| `src/demo_app/server.py` | Loopback-only standard-library HTTP server, routing, bounded form parsing, security headers |
| `src/demo_app/__main__.py` | `python -m src.demo_app` CLI for the local demo app |
| `src/collection/collector.py` | Automatic privacy-safe telemetry collector subscribing to `RequestInstrumentation`, buffering/flushing rows and associating active QA runs |
| `src/collection/resources.py` | Best-effort local process CPU/memory percentage sampler with clamped 0-100 fallbacks |
| `src/collection/__main__.py` | `python -m src.collection` runner serving the demo app with automatic collection |
| `src/qa/playwright_runner.py` | Python Playwright QA runner with temporary loopback demo server/collector, unique run IDs, browser context isolation, and result storage |
| `src/qa/analysis.py` | Test-run telemetry summaries, comparisons, deterministic operational patterns, and chronological performance trends |
| `src/qa/__main__.py` | `python -m src.qa` Playwright QA suite CLI |
| `src/reports/models.py` | Deterministic per-test-run QA report model and builder |
| `src/reports/rendering.py` | Downloadable Markdown/JSON report and performance-trend renderers and file writer |
| `src/reports/explanations.py` | Evidence-grounded local Ollama QA report explanation builder, strict parser, and read-only generator |
| `src/reports/__main__.py` | `python -m src.reports` report/trends CLI with optional output path and Ollama explanation |
| `app.py` | Thin Streamlit dashboard entry point |

## Dependencies

- Python 3 (tested with Python 3.14.11)
- Dashboard dependency: `streamlit>=1.69,<2.0` (tested with 1.69.0; brings its
  own transitive dependencies)
- ML dependency: `scikit-learn>=1.8,<2.0` (tested with 1.10.0; installed
  scipy 1.18.1, joblib 1.6.0, threadpoolctl 3.8.0, and cloudpickle 3.1.3 as
  transitive dependencies; numpy 2.5.5 was already present). Task 3.4 uses the
  already-installed joblib 1.6.0 for local estimator serialization; no new
  dependency was added.
- Standard library used by data, feature, and ML layers: `csv`, `sqlite3`,
  `random`, `math`, `dataclasses`, `datetime`, `argparse`, `pathlib`,
  `collections.abc`; Task 3.4 adds `hashlib`, `json`, `os`, `platform`,
  `tempfile`; Task 3.5 adds `timezone` usage from `datetime`; Milestone 4 uses
  only existing standard library modules; Milestone 5 adds `urllib.request`,
  `urllib.error`, and `urllib.parse` usage from the standard library;
  Milestone 6 demo app uses `http.server`, `http.cookies`, `secrets`, `hmac`,
  `hashlib`, `html`, `threading`, and `time` from the standard library only.
- Local Ollama runtime: available at `http://127.0.0.1:11434` with `qwen3:8b`
  installed locally (default explanation model); not a Python package
  dependency. CPU inference is slow (273.27 seconds measured for 3 anomalies);
  default client timeout is 600 seconds.
- Test dependency: `pytest>=8.0` (latest local run: pytest 9.2.0)
- Task 3.1 added no dependencies; Task 3.2 added scikit-learn; Tasks 3.3-3.5
  and Milestones 4-6 added no new Python dependencies.
- Browser QA dependency: `playwright>=1.66,<2.0` (tested with 1.66.1). Live
  browser runs in this environment use installed system Chrome
  (`/usr/bin/google-chrome`) via automatic resolution or
  `SENTINEL_LENS_BROWSER_PATH`; Playwright's default browser is the fallback.
- Milestones 7-9 added no other Python dependencies; reporting/trends are
  deterministic local code and explanations use the existing local Ollama HTTP
  client.
- Milestones 10-12 added no new dependencies; CSV export uses standard-library
  `csv`, `io`, `tempfile`, and `os`, while time-series charts use the existing
  Streamlit `line_chart`. Milestone 13 Task 13.1 added no dependencies and
  reuses `IsolationForestConfig`, `run_isolation_forest_pipeline()`, and
  Streamlit `number_input` controls. Task 13.2 also added no dependencies and
  uses standard-library `argparse` with the same pipeline.

## Tests

- Latest result: **594 passed** (2026-12-27), command:
  `.venv/bin/python -m pytest -q` (published on `origin/main` 2026-12-27).
- Previous published baseline: **573 passed** at `f8d7c22` (Milestones 0–12 +
  Task 13.1); Tasks 13.2 (18 tests) and 13.3 (3 tests) brought the total to 594.
- Task 13.3 on 2026-12-27 added tests/documentation only (no production-code,
  dependency, or schema changes); focused run **39 passed**, full suite
  **594 passed**.
- Baseline history: the earlier roadmap request cited 97 tests (the Task 2.3
  baseline before the upload-message follow-up); the suite was 103 passing
  before Task 3.1 added 35 focused feature-engineering tests (138 total), Task
  3.2 added 74 focused feature-splitting, training, and hardening tests (212
  total), Task 3.3 added 16 prediction tests (228 total), Task 3.4 added 43
  artifact/metadata persistence tests (271 total), Task 3.5 added 35
  integration/storage/query/dashboard model-output tests (306 total),
  Milestone 4 added 19 evaluation/query/UI tests (325 total), Milestone 5
  added 60 explanation tests (385 total), Milestone 6 added 95 demo-app
  tests (480 total), Milestones 7-9 added 63 collection/QA/report tests
  (543 total), Milestones 10-12 added 27 export/analytics/label tests
  (570 total), Milestone 13 Task 13.1 added 3 model-run-control tests
  (573 total), Milestone 13 Task 13.2 added 18 model-CLI tests
  (591 total), and Milestone 13 Task 13.3 added 3 model-run parity tests
  (594 total).
- Task 2.1 focused result: **41 passed**
  (`tests/test_storage.py tests/test_dashboard_queries.py`)
- Task 2.2 focused result: **27 passed**
  (`tests/test_ingestion.py tests/test_importer.py tests/test_stream_upload.py`)
- Task 2.3 focused result: **19 passed** (`tests/test_dashboard_ui.py`)
- Task 3.1 focused result: **35 passed** (`tests/test_feature_engineering.py`,
  before Task 3.2's hardening tests)
- Task 3.2 focused result: **109 passed** across
  `tests/test_feature_engineering.py`, `tests/test_feature_splitting.py`, and
  `tests/test_isolation_forest.py`
- Task 3.3 focused result: **16 passed** (`tests/test_anomaly_predictions.py`);
  combined feature/training/prediction focused run: **125 passed**
- Task 3.4 focused result: **43 passed** (`tests/test_model_artifacts.py`);
  combined feature/training/prediction/artifact focused run: **168 passed**
- Task 3.5 focused result: **95 passed** across `tests/test_storage.py`,
  `tests/test_model_pipeline.py`, `tests/test_dashboard_queries.py`, and
  `tests/test_dashboard_ui.py`
- Milestone 4 focused result: **66 passed** across
  `tests/test_evaluation.py`, `tests/test_dashboard_queries.py`, and
  `tests/test_dashboard_ui.py`
- Milestone 5 focused result: **86 passed** across
  `tests/test_llm_explanations.py` and `tests/test_dashboard_ui.py`
- Milestone 6 focused result: **95 passed** (`tests/test_demo_app.py`)
- Milestones 7-9 focused result: **63 passed** across
  `tests/test_telemetry_collection.py`, `tests/test_qa_integration.py`, and
  `tests/test_qa_reports.py`
- Milestones 10-12 focused results: **59 passed** across
  `tests/test_data_export.py`, `tests/test_dashboard_ui.py`,
  `tests/test_importer.py`, and `tests/test_stream_upload.py` (export/UI/
  upload compatibility); **68 passed** across
  `tests/test_dashboard_analytics.py`, `tests/test_dashboard_ui.py`, and
  `tests/test_dashboard_queries.py` (time-series/query compatibility);
  **66 passed** across `tests/test_label_explorer.py`,
  `tests/test_dashboard_queries.py`, and `tests/test_storage.py` (label
  explorer/filter/storage compatibility)
- Milestone 13 Task 13.1 focused result: **59 passed** across
  `tests/test_model_run_controls.py`, `tests/test_dashboard_ui.py`, and
  `tests/test_qa_reports.py` (model controls/UI/QA regression)
- Milestone 13 Task 13.2 focused result: **18 passed**
  (`tests/test_model_cli.py`)
- Milestone 13 Task 13.3 focused result: **39 passed** across
  `tests/test_model_run_parity.py`, `tests/test_model_cli.py`,
  `tests/test_model_run_controls.py`, and `tests/test_model_pipeline.py`
- Test files:
  - `tests/test_generate.py` (16 tests)
  - `tests/test_ingestion.py` (10 tests)
  - `tests/test_storage.py` (34 tests)
  - `tests/test_importer.py` (2 tests)
  - `tests/test_data_export.py` (9 tests)
  - `tests/test_dashboard_queries.py` (27 tests)
  - `tests/test_dashboard_analytics.py` (10 tests)
  - `tests/test_label_explorer.py` (5 tests)
  - `tests/test_model_run_controls.py` (3 tests)
  - `tests/test_model_cli.py` (18 tests)
  - `tests/test_model_run_parity.py` (3 tests)
  - `tests/test_stream_upload.py` (15 tests)
  - `tests/test_dashboard_ui.py` (33 tests)
  - `tests/test_feature_engineering.py` (53 tests)
  - `tests/test_feature_splitting.py` (16 tests)
  - `tests/test_isolation_forest.py` (40 tests)
  - `tests/test_anomaly_predictions.py` (16 tests)
  - `tests/test_model_artifacts.py` (43 tests)
  - `tests/test_model_pipeline.py` (15 tests)
  - `tests/test_evaluation.py` (15 tests)
  - `tests/test_llm_explanations.py` (53 tests)
  - `tests/test_demo_app.py` (95 tests)
  - `tests/test_telemetry_collection.py` (30 tests)
  - `tests/test_qa_integration.py` (10 tests)
  - `tests/test_qa_reports.py` (23 tests)

## Database status

- Local path: `data/sentinel_lens.db` (ignored by Git)
- Tables: `telemetry_events`, `evaluation_labels`, `model_runs`,
  `model_predictions`, `test_runs`, `test_results`, `schema_migrations`
  (schema version 3)
- Stored telemetry events: 5,000
- Stored evaluation labels: 5,000
- Stored model runs: 0
- Stored model predictions: 0
- Collected demo telemetry rows: 0
- Stored QA test runs / test results: 0 / 0
- Injected anomalies: 250 (`error_burst`: 67, `resource_pressure`: 58,
  `latency_spike`: 59, `traffic_surge`: 66)
- Re-importing the same CSV files inserts 0 records and skips all duplicates.
- Generated explanations are held only in Streamlit session state and are not
  stored in SQLite.

## GitHub publication status

- Repository: <https://github.com/Stephenpaps/SentinelLens>
- Repository name: `SentinelLens`
- Visibility: Public
- Default/working branch: `main` (tracks `origin/main`)
- Initial commit message: `Initial release: SentinelLens telemetry foundation`
- Initial commit hash: `9fa03bad9bb882caa6c9b78b5bc6341f38336abd`
- Push status: **pushed successfully** on 2026-12-23
- Remote URL: `https://github.com/Stephenpaps/SentinelLens.git`
- A follow-up commit records these publication details in project memory and
  README; inspect `git log -1 --format=%H` for the current HEAD.
- Following Task 3.3 verification, all pending changes through Task 3.3 were
  committed and pushed to `origin/main` (`6285bfb`). Task 3.4, Task 3.5, and
  Milestones 4-9 (including `src/demo_app/`, `src/collection/`, `src/qa/`,
  `src/reports/`, `src/data/migrations.py`, tests, and documentation) were
  committed and pushed to `origin/main` on 2026-12-24 after explicit user
  approval following 543 passing tests and a successful browser smoke check
  of the Streamlit dashboard (`http://127.0.0.1:8501`, HTTP 200, no page or
  console errors, QA test-runs/reports section visible). Inspect `git log -1`
  for the current commit hash. No force-push or history rewrite.
- Current HEAD at the 2026-12-27 session start was `ef28951`. Milestones 10-12
  and Milestone 13 Task 13.1 (including the plain-language README rewrite) were
  committed and pushed to `origin/main` on 2026-12-27 as `f8d7c22` following
  explicit user approval. Published remote verification on 2026-12-27:
  `git ls-remote origin refs/heads/main` returned
  `f8d7c2285be1b6b1fdbc3ec14867d4d20ad3eb28`, and remote copies of the five
  project-memory files matched local committed `HEAD:f8d7c22`.
- Milestone 13 Task 13.2 (`src/models/cli.py`, `src/models/__main__.py`,
  `tests/test_model_cli.py`), Task 13.3 tests
  (`tests/test_model_run_parity.py`), and documentation updates (Tasks 13.2/13.3
  docs plus the 2026-12-27 roadmap restoration/master blueprint) were
  **committed and pushed to `origin/main` on 2026-12-27** following explicit
  owner approval in commit `52c24d6`
  (`52c24d6b820a5024a557a1f3776bcc00fab20c3c`); the previous published baseline
  was `f8d7c22`.

## Known issues

- Milestone 7 adds schema version 3 (additive migrations v1-v3): nullable
  `endpoint`, `http_method`, `response_status`, and `test_run_id` columns on
  `telemetry_events` plus `test_runs` and `test_results` tables. Historical CSV
  imports keep NULL metadata and remain compatible; the model feature set stays
  the five approved numeric measurements (request metadata is not a model
  input). Collected response times use a 0.001 ms floor to satisfy the existing
  positive-duration constraint, collected request volume is 1 per request,
  error count is 1 for status >= 400, and local CPU/memory are best-effort
  process samples clamped to 0-100 with safe 0 fallbacks.
- The dashboard has no authentication and is intended for local synthetic data
  only.
- Milestones 10-12 add canonical CSV export, telemetry time-series charts, and
  a browsable evaluation-label explorer. Canonical telemetry export writes only
  `TELEMETRY_COLUMNS` to a separate file and intentionally excludes collected
  request metadata (`endpoint`, `http_method`, `response_status`,
  `test_run_id`) and all labels; label export uses `LABEL_COLUMNS` in a
  separate file. Exported files are UTF-8 with standard CSV line endings and
  round-trip through the existing importer. Time-series charts are
  deterministic aggregates of filtered telemetry only in UTC hourly or daily
  buckets (no labels); buckets cover only periods containing events (no zero-
  filled gaps) and the UI displays three line charts without a separate table
  export. The label explorer reads only `evaluation_labels`, shows at most 100
  rows per page (default 50), supports event-ID substring, exact anomaly-type,
  and anomaly-status filters, and never joins labels to telemetry or QA report
  tables. The dashboard remains local-only with no authentication.
- Task 3.1 feature preparation, Task 3.2 in-memory Isolation Forest training,
  Task 3.3 event-aligned predictions/scores, Task 3.4 local artifact and
  metadata persistence, Task 3.5 database model-output storage and separate
  dashboard display/run trigger, and Milestone 4 evaluation metrics/reporting
  exist. Evaluation compares stored predictions with current stored labels on
  demand and displays precision, recall, F1-score, confusion matrix, false
  positives, and false negatives. Predictions without matching labels are
  excluded with a count, labels for unpredicted events are ignored with a
  count, undefined metrics show `N/A`, evaluation results are not persisted, and
  false-positive/false-negative tables preview the first 50 cases each. The
  dashboard model-output section previews the first 50 predictions for the
  selected run and the latest 200 model runs. Milestone 13 Task 13.1 adds
  bounded controls for trees (1-500, default 100), random state
  (0-2^32-1, default 42), and chronological training split fraction
  (0.50-0.95, default 0.80); `max_samples` and `contamination` remain fixed at
  `auto`, controls apply only to the next new run, and stored runs remain
  immutable. Milestone 13 Task 13.2 adds `python -m src.models` with the same
  validated bounds, an existing-database-file check, a minimum three-event
  check, optional `--run-id` (default `cli-<UTC timestamp>`) and `--created-at`
  for reproducible replays, label-free pipeline execution, and a stored-run
  summary; replaying the same run ID with identical settings is idempotent and
  conflicting settings are rejected. `max_samples`/`contamination` tuning is
  intentionally unavailable to avoid label-tuned configuration. Artifact files
  use joblib/pickle serialization and must only
  be loaded from trusted local sources; schema versioning is currently version
  1 and scikit-learn version compatibility is recorded but not auto-migrated.
- Milestone 5 adds local-only Ollama explanations in `src/llm/` and a grounded
  explanation panel in the selected-run dashboard model-outputs section.
  Explanations use only stored telemetry and model predictions (top 5
  predicted anomalies by default, max 20; label-free) and are marked
  unverified. Generated explanations are not persisted, require at least one
  predicted anomaly, and handle Ollama unavailable/timeout/malformed responses
  gracefully. CPU inference is slow: measured live local inference was 273.27
  seconds for 3 anomalies with `qwen3:8b`, so the default request timeout is 600
  seconds. The model may still hallucinate or produce incomplete
  hypotheses/recommendations, which must never be treated as verified facts.
- Milestone 6 adds the independent local demo web application in
  `src/demo_app/` (loopback-only synthetic accounts, in-memory sessions/profile
  edits/reset on restart, privacy-safe request observations, no SQLite or
  dashboard imports). Milestone 7 keeps `src/demo_app/` independent and adds
  `src/collection/` to subscribe/persist privacy-safe rows; passwords, tokens,
  cookies, usernames, raw paths/queries, profile text, and search terms are
  never stored. Milestone 8 adds `src/qa/` with Python Playwright, temporary
  loopback demo server/collector per run, unique run IDs, per-case results,
  suite status finalization, deterministic summaries/comparisons/patterns, and
  trends. Milestone 9 adds `src/reports/` deterministic Markdown/JSON reports,
  dashboard report controls/downloads, and optional read-only local Ollama
  explanations grounded in report evidence only (labels and raw test error
  messages excluded from prompts; explanations marked unverified). Report
  thresholds are deterministic heuristics, not ML, and the local Ollama model
  may still be incomplete or incorrect.
- Generated CSV files and SQLite database are not versioned; recreate them
  after cloning.
- Synthetic anomaly labels represent injected simulation scenarios, not real
  production defects.
- The published commits use the existing local placeholder Git author
  `Your Name <you@example.com>`; history was not rewritten.
- Planned roadmap scope in `docs/SENTINELLENS_MASTER_BLUEPRINT.md` for
  Milestones 14–19 is not implemented. Do not claim those features exist;
  implementation requires explicit task-by-task owner approval. Milestone 13
  Tasks 13.1–13.3 are complete and published.

## Next milestone

The authoritative M0–M19 roadmap and task breakdowns are in
`docs/SENTINELLENS_MASTER_BLUEPRINT.md`.

**Milestone 5 — Ollama AI Explanations:** complete.

**Milestone 6 — Local Demo Web Application:** complete.

**Milestone 7 — Automatic Telemetry Collection:** complete.
**Milestone 8 — Playwright QA Integration:** complete.
**Milestone 9 — QA Intelligence and Reporting:** complete.

**Milestone 10 — Canonical CSV Export:** complete (committed/pushed).
**Milestone 11 — Telemetry Time-Series Analytics:** complete
(committed/pushed).
**Milestone 12 — Evaluation-Label Explorer:** complete (committed/pushed).
**Milestone 13 — Configurable and Reproducible Model Runs:** complete
(committed/pushed 2026-12-27 following explicit owner approval).
- **Task 13.1 — Dashboard model-run configuration controls:** complete
  (committed/pushed, `f8d7c22`).
- **Task 13.2 — Model-run CLI:** complete (committed/pushed 2026-12-27).
- **Task 13.3 — Reproducibility and configuration parity:** complete
  (committed/pushed 2026-12-27). No production code changed.
**Milestones 14–19:** planned/not started approved roadmap baseline:
- M14 Application registration and monitoring lifecycle
- M15 Monitoring lifecycle and configuration
- M16 Live monitoring dashboard
- M17 Endpoint-specific baselines and anomaly intelligence
- M18 Alerting and anomaly notifications
- M19 End-to-end integration and release readiness

## Immediate next task

Milestones 0-9 are implemented, tested, documented, and committed/pushed to
`origin/main` on 2026-12-24 following explicit user approval. Milestones 10-12
and Milestone 13 Task 13.1 are implemented, tested (published `f8d7c22` archived
suite: 573 passed), documented, and committed/pushed to `origin/main` on
2026-12-27 as `f8d7c22` following explicit user approval. Milestone 13 Tasks
13.2 and 13.3 are implemented, verified (**594 passed**, 2026-12-27), and
committed/pushed to `origin/main` on 2026-12-27 following explicit owner
approval, together with the roadmap-restoration/documentation reconciliation.
Task 13.3 changed tests/documentation only.

**Exact next unstarted task:** Milestone 14 Task 14.1 — Application identity
and registration. **Entry point:** read Task 14.1 in
`docs/SENTINELLENS_MASTER_BLUEPRINT.md`, then inspect `src/data/storage.py`,
`src/data/ingestion.py`, and the existing test/database conventions; baseline
command `.venv/bin/python -m pytest -q`. **Status:** awaiting explicit owner
approval — do not implement without approval.
