# SentinelLens Project Status

Last updated: 2026-12-23

## Project overview

SentinelLens is a local, privacy-conscious software QA anomaly monitoring
application. It currently provides a verified synthetic telemetry pipeline:
data generation, CSV validation and ingestion, separate evaluation-label
handling, SQLite storage, and a local Streamlit monitoring dashboard with
in-memory CSV uploads. Milestone 3 Task 3.1 adds a validated numeric
feature-engineering layer, Task 3.2 adds deterministic train/evaluation
splitting and in-memory Isolation Forest training, and Task 3.3 adds immutable
event-aligned anomaly predictions and scores. Model artifact persistence,
dashboard integration, evaluation, and the remaining Milestone 3-9 work are
planned but not implemented yet.

## Current milestone

- **Milestone 1 — Telemetry foundation:** complete.
- **Milestone 2 — Streamlit dashboard:** Tasks 2.1-2.3 complete and verified.
  - Task 2.1 — read-only dashboard query layer and tests: complete.
  - Task 2.2 — stream-based CSV upload validation/import adapter: complete.
  - Task 2.3 — Streamlit dependency and dashboard UI shell: complete.
- **Milestone 3 — ML anomaly detection:** in progress.
  - Task 3.1 — ML architecture and feature engineering: complete.
  - Task 3.2 — Isolation Forest implementation and training: complete.
  - Task 3.3 — prediction and anomaly score generation: complete.
  - Task 3.4 — model artifact and metadata management: next task, awaiting
    user approval; not started.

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
  environment.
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

### Milestone 3 — ML anomaly detection (Tasks 3.1-3.3 complete)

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
  - Endpoint-specific baselines are not possible with the current schema;
    endpoint, HTTP method, status-code, and test-run fields remain deferred to
    a later reviewed schema migration (Milestone 7).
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

## Future roadmap (Milestones 3-9)

Milestones 4-9 remain planned only and are **not implemented**. Milestone 3 is
in progress: feature preparation, in-memory training, and prediction/scoring
are complete, while artifacts and integration (Tasks 3.4-3.5) are not started.

- **Milestone 3 — ML Anomaly Detection:**
  - Task 3.1 feature-engineering layer: complete
  - Task 3.2 Isolation Forest implementation and training: complete
  - Task 3.3 prediction and anomaly score generation: complete
  - Task 3.4 model artifact and metadata management: next, not started
  - Task 3.5 integration with existing telemetry and dashboard layers: not
    started
  - store model outputs separately from telemetry and evaluation labels
  - add tests for artifact persistence, invalid inputs, and reproducibility as
    the remaining tasks are implemented
- **Milestone 4 — ML Evaluation:**
  - evaluate predictions against ground-truth labels
  - calculate precision, recall, F1-score, and confusion matrix
  - report false positives and false negatives
  - prevent evaluation-label leakage
  - add model evaluation reporting to the dashboard
- **Milestone 5 — Ollama AI Explanations:**
  - integrate local Ollama inference
  - explain anomalies using actual telemetry and ML results
  - never allow the LLM to generate or override anomaly predictions
  - provide evidence-grounded summaries and recommendations
  - handle Ollama unavailable/model unavailable scenarios gracefully
- **Milestone 6 — Local Demo Web Application:**
  - build a local login-based demo application
  - include realistic workflows such as login, dashboard, profile, and search
  - use synthetic accounts and data
  - instrument normal application request processing
  - keep the application independent from SentinelLens's dashboard UI
- **Milestone 7 — Automatic Telemetry Collection:**
  - introduce a telemetry collector for the local demo application
  - capture timestamps, endpoint, HTTP method, response status, response
    duration, error information, and request volume where available
  - evaluate resource metrics where practical
  - introduce a reviewed database schema migration before adding endpoint,
    method, status, and test-run fields
  - preserve compatibility with existing CSV imports and historical data
  - avoid collecting passwords, tokens, cookies, or personal data
- **Milestone 8 — Playwright QA Integration:**
  - integrate with Playwright using Python
  - associate telemetry with unique test-run IDs
  - correlate application telemetry with test execution results
  - support individual and suite-level reporting
  - compare telemetry across test runs
  - identify unusual performance and operational patterns
- **Milestone 9 — QA Intelligence and Reporting:**
  - add test-run-specific reports
  - show performance trends and anomaly summaries
  - compare normal and abnormal runs
  - include evidence-based Ollama explanations
  - provide downloadable reports

## Architectural principles

- SQLite remains the canonical database.
- CSV import/export remains supported.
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
  events and 5,000 evaluation labels after import.
- The Streamlit dashboard in `app.py` provides overview metrics, a filtered
  and paginated telemetry explorer, and separate in-memory CSV uploads using
  the stream import adapter.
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
- Generated CSV files and SQLite databases are ignored by Git and must be
  recreated locally using the documented commands.

## Existing modules and responsibilities

| Module | Responsibility |
|---|---|
| `src/data/generate.py` | Generate deterministic synthetic telemetry and labels; write CSV files and provide generator CLI |
| `src/data/ingestion.py` | Validate path-based or in-memory telemetry/label CSV headers/rows; report issues; skip malformed rows and duplicates |
| `src/data/storage.py` | SQLite schema and repository for telemetry events, evaluation labels, read-only overview, and filtered/paginated queries |
| `src/data/importer.py` | Orphan-safe, idempotent path- or stream-based CSV-to-SQLite import workflow and CLI |
| `src/dashboard/queries.py` | Streamlit-free typed filter, pagination, overview, and read-only query helpers |
| `src/dashboard/ui.py` | Streamlit dashboard UI: overview, telemetry explorer, CSV upload feedback, and UI helpers |
| `src/features/engineering.py` | Numeric telemetry feature selection, validation, immutable matrix, and event-ID mapping |
| `src/features/splitting.py` | Deterministic chronological train/evaluation feature-matrix splitting |
| `src/models/isolation_forest.py` | Isolation Forest configuration, training, event-aligned predictions/scores, and validation |
| `app.py` | Thin Streamlit dashboard entry point |
| `src/llm/`, `src/reports/` | Empty placeholder packages for future milestones |

## Dependencies

- Python 3 (tested with Python 3.14.11)
- Dashboard dependency: `streamlit>=1.69,<2.0` (tested with 1.69.0; brings its
  own transitive dependencies)
- ML dependency: `scikit-learn>=1.8,<2.0` (tested with 1.10.0; installed
  scipy 1.18.1, joblib 1.6.0, threadpoolctl 3.8.0, and cloudpickle 3.1.3 as
  transitive dependencies; numpy 2.5.5 was already present)
- Standard library used by data and feature layers: `csv`, `sqlite3`, `random`,
  `math`, `dataclasses`, `datetime`, `argparse`, `pathlib`, `collections.abc`
- Test dependency: `pytest>=8.0` (latest local run: pytest 9.2.0)
- Task 3.1 added no dependencies; Task 3.2 added scikit-learn.
- Planned but not installed/implemented: Ollama, demo web application,
  Playwright, QA reporting tooling.

## Tests

- Latest result: **228 passed** (2026-12-23), command:
  `.venv/bin/python -m pytest -q`
- Baseline history: the earlier roadmap request cited 97 tests (the Task 2.3
  baseline before the upload-message follow-up); the suite was 103 passing
  before Task 3.1 added 35 focused feature-engineering tests (138 total), Task
  3.2 added 74 focused feature-splitting, training, and hardening tests (212
  total), and Task 3.3 added 16 prediction tests.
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
- Test files:
  - `tests/test_generate.py` (16 tests)
  - `tests/test_ingestion.py` (10 tests)
  - `tests/test_storage.py` (18 tests)
  - `tests/test_importer.py` (2 tests)
  - `tests/test_dashboard_queries.py` (23 tests)
  - `tests/test_stream_upload.py` (15 tests)
  - `tests/test_dashboard_ui.py` (19 tests)
  - `tests/test_feature_engineering.py` (53 tests)
  - `tests/test_feature_splitting.py` (16 tests)
  - `tests/test_isolation_forest.py` (40 tests)
  - `tests/test_anomaly_predictions.py` (16 tests)

## Database status

- Local path: `data/sentinel_lens.db` (ignored by Git)
- Tables: `telemetry_events`, `evaluation_labels`
- Stored telemetry events: 5,000
- Stored evaluation labels: 5,000
- Injected anomalies: 250 (`error_burst`: 67, `resource_pressure`: 58,
  `latency_spike`: 59, `traffic_surge`: 66)
- Re-importing the same CSV files inserts 0 records and skips all duplicates.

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
- Current working tree before this session's completion commit held Milestone 2
  Tasks 2.1-2.3, upload-message follow-up, roadmap documentation, and
  Milestone 3 Tasks 3.1-3.3. Following Task 3.3 verification, all pending
  changes were committed and pushed to `origin/main`; inspect
  `git log -1 --format=%H` for the current HEAD. No force-push or history
  rewrite.

## Known issues

- Endpoint, HTTP method, and status-code dashboard fields are deferred because
  the retained telemetry schema does not contain those columns; endpoint-specific
  ML baselines require a later reviewed schema migration.
- The dashboard has no authentication and is intended for local synthetic data
  only.
- The dashboard does not yet chart time series or show a browsable
  evaluation-label table; labels appear as separate overview counts and upload
  results/issues.
- Task 3.1 feature preparation, Task 3.2 in-memory Isolation Forest training,
  and Task 3.3 event-aligned predictions/scores exist, but model artifact and
  metadata persistence, model-output database storage, and dashboard
  integration do not exist yet (Tasks 3.4-3.5). No model quality metrics have
  been calculated.
- Evaluation reporting (Milestone 4), Ollama integration (Milestone 5), the
  demo web application (Milestone 6), automatic telemetry collection
  (Milestone 7), Playwright QA integration (Milestone 8), and QA
  intelligence/reporting (Milestone 9) are not implemented yet.
- Generated CSV files and SQLite database are not versioned; recreate them
  after cloning.
- Synthetic anomaly labels represent injected simulation scenarios, not real
  production defects.
- The published commits use the existing local placeholder Git author
  `Your Name <you@example.com>`; history was not rewritten.

## Next milestone

**Milestone 3 — ML Anomaly Detection:** Tasks 3.1-3.3 feature engineering,
Isolation Forest training, and prediction/scoring are complete; Task 3.4
model artifact and metadata management is not started.

## Immediate next task

Task 3.4 is next and awaits explicit user approval. Stop after Task 3.3; do not
implement artifact/metadata persistence, database/model-output storage,
dashboard integration, evaluation, or any future milestone until approved.
