# SentinelLens Learning Journal

## Milestone 1: Synthetic telemetry generator

### Goal

Create a reproducible synthetic application telemetry dataset with ground-truth
anomaly labels for later evaluation.

### What was built

- `src/data/generate.py` generates 5,000 events by default using a seeded
  `random.Random` instance.
- Normal events use log-normal response times, Poisson error counts, normal
  request volumes, and clipped normal CPU/memory percentages.
- A configurable proportion of events receive one injected anomaly:
  `latency_spike`, `error_burst`, `traffic_surge`, or `resource_pressure`.
- Telemetry is written to `data/raw/telemetry.csv`; labels are written to
  `data/raw/labels.csv`.

### Key decisions

- Labels are stored separately from features to reduce the risk of data leakage.
- The generator is deterministic for a fixed seed, making tests and experiments
  reproducible.
- The anomaly labels describe simulated injected anomalies, not verified real
  application defects.

### Concepts practiced

- Statistical distributions for synthetic data.
- Reproducibility with random seeds.
- Separation of feature data and evaluation labels.
- Automated testing for data generators.

## Milestone 1: CSV ingestion and SQLite storage

### What was built

- `src/data/ingestion.py` validates CSV headers, parses and validates telemetry
  and label rows, reports malformed rows as structured issues, and skips
  duplicate event IDs while keeping the first valid row.
- `src/data/storage.py` provides a small SQLite repository with separate
  `telemetry_events` and `evaluation_labels` tables.
- `src/data/importer.py` imports validated telemetry and labels into SQLite and
  reports counts and row issues.
- `data/sentinel_lens.db` now stores the 5,000 generated telemetry events and
  5,000 evaluation labels. The database file is ignored by Git.

### Key decisions

- Ground-truth labels stay in a separate CSV parser and SQLite table.
- Duplicate event IDs are prevented both in ingestion and by SQLite primary keys.
- The label table uses a foreign key to telemetry events so labels cannot exist
  without matching telemetry.
- Re-importing the same CSV files is idempotent: duplicate rows are skipped.
- `src/data/generate.py` was not modified.

## Milestone 1 wrap-up: publication and persistent memory (2026-12-23)

### What was completed

- Verified repository state before changes: 34 tests passed, no commits or
  remote existed, and no secrets were found.
- Added beginner-friendly `README.md` covering only implemented features.
- Expanded `AGENTS.md` with architecture, milestone sequence, session-start
  checklist, testing expectations, and privacy rules.
- Added `PROJECT_STATUS.md` and `docs/SESSION_HANDOVER.md` for persistent
  cross-session memory.
- Expanded `.gitignore` for SQLite sidecar files, `.env.*`, IDE files, caches,
  and generated data.
- Prepared and created initial Git commit:
  `Initial release: SentinelLens telemetry foundation`.

### Problems encountered and solutions

- During Milestone 1 testing, `fetch_events()` used `OFFSET` without `LIMIT`,
  which SQLite rejects. Fixed by using `LIMIT -1 OFFSET ?` when no limit is
  supplied.
- The environment does not have the `sqlite3` command-line client, so database
  inspection documentation uses Python's built-in `sqlite3` module.

### Lessons and decisions

- Status and handover documents must describe verified repository state, not
  assumptions from earlier reports.
- Generated data and SQLite databases belong outside version control; clone
  users regenerate them with documented commands.
- Publication requires explicit user approval for remote destination and
  visibility; no remote was configured, so nothing was pushed.
- README commands must be verified against the actual implementation before
  publication.

## GitHub publication and repository setup (2026-12-23)

### What was completed

- User explicitly confirmed a public GitHub repository named `SentinelLens`
  with description: `Local ML-powered application telemetry monitoring and
  anomaly detection platform.`
- Ran a pre-publication safety review: no API keys, tokens, passwords, private
  keys, `.env` files, real customer data, or confidential material were found
  in tracked files. Generated CSVs, SQLite databases, virtual environment,
  caches, and Aider files remained untracked and ignored.
- Confirmed local repository had one commit (`9fa03ba`) and no remote.
- Renamed the local default branch from `master` to `main`.
- GitHub CLI was unavailable, so creation used the existing VS Code Git
  credential bridge to authenticate GitHub REST API requests without printing
  or storing the token in the repository.
- Created the public repository at
  <https://github.com/Stephenpaps/SentinelLens> with `auto_init=false` so remote
  history would not conflict with the existing local commit.
- Added `origin`:
  `https://github.com/Stephenpaps/SentinelLens.git`
- Pushed `main` with upstream tracking; verified remote `refs/heads/main`
  matches local initial commit `9fa03bad9bb882caa6c9b78b5bc6341f38336abd`.
- No force-push was used and no existing remote history was overwritten.

### Key decisions

- Public visibility required explicit user confirmation before creation.
- Repository default branch is `main`.
- Project memory is updated after publication with a normal follow-up commit,
  preserving the original initial commit hash.
- No credentials or tokens were written to docs, source, or Git config beyond
  the standard HTTPS remote URL.
- Commit author remains the existing local placeholder
  `Your Name <you@example.com>`; history was not rewritten.

## Milestone 2, Task 2.1: read-only dashboard query layer (2026-12-23)

### What was built

- `src/data/storage.py` gained read-only query methods without schema or
  existing-API changes:
  - `TelemetryOverview` plus `fetch_overview()` for aggregate telemetry stats
    and explicitly named evaluation-label counts.
  - `query_events()` for parameterized filtering by event-ID substring, UTC
    timestamp range, error state, and response-time bounds, with pagination
    and total match count.
  - `query_labels()` for paginated evaluation-label retrieval.
- `src/dashboard/queries.py` provides the Streamlit-free layer:
  - `TelemetryFilters` and `build_telemetry_filters()` validate and normalize
    user filter inputs.
  - `Pagination` validates one-based page requests and bounds page size.
  - Generic `Page` wraps results with total, total pages, and navigation flags.
  - `get_overview()`, `query_telemetry_events()`, and
    `query_evaluation_labels()` return typed dashboard data.
- Focused tests added in `tests/test_storage.py` and
  `tests/test_dashboard_queries.py`.

### Key decisions

- Approved Option A: retain the existing telemetry schema; endpoint, HTTP
  method, and status code are future enhancements.
- Streamlit installation is deferred to Task 2.3; this module has no UI code
  and no new dependency.
- Evaluation labels remain in a separate table and separate query path. The
  overview reports `evaluation_label_count` and `evaluation_anomaly_count`
  through their own query; telemetry queries never join or select label fields.
- Empty databases return zero counts, `None` for average response time, and
  empty pages rather than errors.
- Invalid filters and pagination values raise `ValueError` with clear messages.

### Concepts practiced

- Parameterized SQL and escaping `LIKE` wildcard characters so user input is
  treated as literal search text.
- Layer separation: SQLite repository methods handle storage queries while
  dashboard helpers handle validation, normalization, and page presentation.
- UTC timestamp normalization and inclusive range filtering.
- Pagination edge cases, including out-of-range pages returning an empty page
  while preserving the true total count.
- Testing read-only aggregate behavior and label/telemetry separation.

### Verification

- Focused: `41 passed` (`tests/test_storage.py tests/test_dashboard_queries.py`)
- Full suite: `69 passed`
- No errors encountered during implementation. Task 2.1 changes remain
  uncommitted pending user review.

## Milestone 2, Task 2.2: stream-based CSV upload/import adapter (2026-12-23)

### What was built

- `src/data/ingestion.py` now shares its parsing and validation internals
  between existing path readers and new in-memory stream readers:
  - `read_telemetry_csv_stream()` and `read_labels_csv_stream()` accept text or
    binary file-like objects, including non-seekable streams.
  - Binary streams are decoded as UTF-8 (with BOM support) entirely in memory;
    seekable streams are rewound before reading for repeated uploads.
  - `CsvImportError(ValueError)` is the base error, with `CsvSchemaError` and
    `CsvEncodingError` subclasses for header/empty-file and encoding failures.
  - strict CSV parsing turns malformed syntax into a clear `CsvImportError`.
- `src/data/importer.py` shares its database/orphan-label workflow between path
  and stream imports:
  - `import_csv_streams()` imports either or both streams.
  - `import_telemetry_stream()` and `import_labels_stream()` support independent
    uploads.
  - both streams are validated before any database write.
- `tests/test_stream_upload.py` adds 15 focused stream/import tests.

### Key decisions

- No temporary files and no new dependencies; in-memory decoding is sufficient
  for local synthetic CSV uploads and keeps the adapter UI-independent.
- Existing path functions and CLI behavior remain intact; path functions now
  also raise `CsvEncodingError` for invalid UTF-8 and report malformed syntax
  through `CsvImportError`.
- Evaluation labels remain a separate record type, parser, table, and import
  path; labels-only uploads never create telemetry events, and labels cannot be
  uploaded through the telemetry stream reader.
- Row-level validation issues and duplicates stay non-fatal and are returned as
  structured `RowIssue` entries; header, syntax, and encoding failures raise
  controlled errors before writes.

### Concepts practiced

- Reusing logic by extracting internal text-stream parsers and shared import
  orchestration instead of duplicating validation.
- Reading file-like objects from memory and seeking/rewinding behavior.
- UTF-8 decoding with BOM handling and strict CSV syntax errors.
- Idempotent repeated imports and validation-before-write safety.
- Testing separation of evaluation labels from telemetry at the stream
  boundary.

### Verification

- Focused: `27 passed`
  (`tests/test_ingestion.py tests/test_importer.py tests/test_stream_upload.py`)
- Full suite: `84 passed`
- No errors remain. Task 2.2 changes remain uncommitted pending user review.

## Milestone 2, Task 2.3: Streamlit dashboard UI (2026-12-23)

### What was built

- `requirements.txt` now declares `streamlit>=1.69,<2.0` alongside
  `pytest>=8.0`; Streamlit 1.69.0 was installed into `.venv`.
- `app.py` is a thin Streamlit entry point calling
  `src/dashboard/ui.py:render_dashboard()`.
- `src/dashboard/ui.py` is the only dashboard module importing Streamlit:
  - **Overview:** telemetry metrics (total events, average response time,
    total error count, events with errors) in one section and evaluation-label
    metrics (label count, anomaly count) in a clearly separate section.
  - **Telemetry explorer:** telemetry-only table built from
    `query_telemetry_events()` with event-ID substring, UTC date range,
    error-state, min/max response-time, rows-per-page, and page controls.
  - **CSV upload:** separate telemetry and evaluation-label `file_uploader`
    widgets using `import_csv_streams()`, imported/skipped/invalid-row counts,
    in-page validation errors, orphan-label warnings, issue details, and
    `st.rerun()` to refresh dashboard data after a successful import.
  - Pure UI helpers (`build_dashboard_filters`, `telemetry_event_row`,
    `format_average_response_time`, `format_row_issue`,
    `build_upload_report`, `UploadReport`) keep formatting/translation logic
    testable without running Streamlit.
- `tests/test_dashboard_ui.py` adds 13 tests using helper unit tests and
  Streamlit `AppTest` for the full UI flows.

### Key decisions

- Keep `app.py` thin and put render functions in `src/dashboard/ui.py`; all
  database reads still go through the Streamlit-free query layer in
  `src/dashboard/queries.py`.
- Do not duplicate SQL or reimplement validation in the UI; reuse query and
  stream-import helpers directly.
- Use two independent file uploaders and an explicit import button so telemetry
  and evaluation-label uploads stay separate and users can review validation
  messages before refreshing. Repeated uploads preserve duplicate-safe,
  idempotent importer behavior.
- Show validation failures as in-page `st.error` messages rather than allowing
  exceptions to crash the app; successful imports store a report in
  `st.session_state` and call `st.rerun()` so overview/table refresh.
- Keep evaluation labels out of telemetry results; no label columns appear in
  the event table, and no label explorer was added in this task.

### Concepts practiced

- Layer separation between UI, query helpers, and data/storage modules.
- Streamlit session state, widget keys, rerun behavior, and `AppTest` UI tests.
- Injecting a database path into the render function for isolated tests while
  the default app uses `data/sentinel_lens.db`.
- Mapping UI filter values into validated query filters and surfacing
  `ValueError` messages to users.
- Designing upload feedback around structured `ImportSummary` counts and issues.

### Verification

- Focused: `13 passed` (`tests/test_dashboard_ui.py`)
- Full suite: `97 passed`
- Real `app.py` `AppTest` against the local 5,000-event database showed 5,000
  telemetry events, 199.37 ms average response time, 8,327 total errors across
  3,892 events with errors, 5,000 evaluation labels, 250 anomalies, and 50
  rows on page 1 of 100 with telemetry columns only.
- Headless `streamlit run app.py` started successfully on a local port.
- Task 2.3 changes remain uncommitted pending user review.

## Follow-up: friendlier CSV upload validation messages (2026-12-23)

### What was built

- Upload error presentation in `src/dashboard/ui.py` now classifies an existing
  `CsvSchemaError` as a likely uploader swap when the selected file's header
  matches the other CSV type.
- `build_upload_error_presentation()` returns a friendly message plus the
  original exception type/message preserved for debugging.
- Swapped-file messages state which file belongs in which uploader and show
  concise expected column lists for both telemetry and evaluation labels.
- Genuine missing-column, unexpected-column, and empty-file errors retain the
  original validation text and append the expected columns for that uploader.
- Invalid UTF-8 and malformed CSV content errors keep their original
  validation messages.
- Uploader help text and the section caption now also explain file placement
  and expected columns.
- The technical exception detail is shown in a "Technical details" expander.

### Key decisions

- No ingestion, importer, storage, schema, or generator changes; validation
  still runs through the existing stream importer and is never bypassed.
- Header inspection happens only in the UI after an import error is caught and
  is used solely for user guidance.
- Error order follows importer validation order (telemetry first, then labels)
  to avoid blaming the wrong uploader.

### Verification

- Focused: `19 passed` (`tests/test_dashboard_ui.py`)
- Full suite: `103 passed`
- New tests cover both swapped-uploader cases, genuine missing/unexpected/empty
  schema errors, malformed CSV, invalid encoding, preserved technical details,
  and no partial imports.
- Changes remain uncommitted pending user review.

## Roadmap update: Milestones 3-9 and architectural decisions (2026-12-23)

### What was updated

- Documentation-only task: updated `PROJECT_STATUS.md`, `README.md`,
  `docs/SESSION_HANDOVER.md`, and `AGENTS.md`; no application code,
  dependencies, database schema, or tests were changed.
- Expanded the roadmap beyond completed Milestones 0-2:
  - **Milestone 3 — ML Anomaly Detection:** Isolation Forest pipeline,
    validated numeric feature selection, preprocessing and training,
    predictions/scores, separate model-output storage, and tests for training,
    prediction, invalid inputs, and reproducibility.
  - **Milestone 4 — ML Evaluation:** ground-truth evaluation with precision,
    recall, F1-score, confusion matrix, false positive/negative reporting,
    leakage prevention, and dashboard evaluation reporting.
  - **Milestone 5 — Ollama AI Explanations:** local Ollama inference grounded in
    actual telemetry and ML results; LLM never generates or overrides anomaly
    predictions; evidence-grounded summaries/recommendations; graceful handling
    when Ollama or a model is unavailable.
  - **Milestone 6 — Local Demo Web Application:** local login-based synthetic
    app with login, dashboard, profile, and search workflows; instrument normal
    request processing; keep it independent from the SentinelLens dashboard UI.
  - **Milestone 7 — Automatic Telemetry Collection:** demo-app collector for
    timestamps, endpoint, HTTP method, response status, response duration,
    error information, and request volume where available; practical resource
    metrics; reviewed schema migration before endpoint/method/status/test-run
    fields; preserve CSV import compatibility and historical data; never collect
    passwords, tokens, cookies, or personal data.
  - **Milestone 8 — Playwright QA Integration:** Python Playwright, unique
    test-run IDs, telemetry/test-result correlation, individual and suite-level
    reporting, cross-run comparisons, and unusual performance/operational
    pattern detection.
  - **Milestone 9 — QA Intelligence and Reporting:** test-run-specific reports,
    performance trends and anomaly summaries, normal vs abnormal run
    comparisons, evidence-based Ollama explanations, and downloadable reports.
- Updated handover guidance to identify **Milestone 3 — ML Anomaly Detection**
  as the next milestone, pending explicit user approval.

### Architectural decisions and principles

- **SQLite remains canonical:** all stored telemetry, labels, and future model
  outputs use the local SQLite database.
- **CSV remains a supported interchange path:** CSV import/export must continue
  to work alongside future automatic telemetry collection.
- **Strict label separation:** ground-truth labels (`is_anomaly`,
  `anomaly_type`) must never enter model feature inputs; they are for
  evaluation only.
- **Separate model outputs:** future anomaly predictions/scores are stored
  separately from telemetry events and evaluation labels.
- **ML detects, Ollama explains:** the LLM must never generate or override
  anomaly predictions; explanations are grounded in actual telemetry and ML
  results and are never treated as verified facts.
- **Local inference preferred:** Ollama and model execution stay local; the
  system must handle unavailable models/services gracefully.
- **Incremental delivery:** build one tested milestone at a time, preserve
  backward compatibility wherever possible, and never claim planned features
  are implemented.
- **Reviewed schema migration before new fields:** endpoint, HTTP method,
  response status, and test-run fields belong to Milestone 7 and require an
  explicit reviewed migration rather than ad hoc schema changes.
- **Privacy boundary:** use only synthetic data and the user's local demo
  application or explicitly authorized environments; never collect credentials
  or personal data.

### Verification and baseline note

- The roadmap request cited 97 passing tests, which was the Task 2.3 baseline
  before the upload-message follow-up. Running the suite confirmed **103
  passed**; documentation now consistently records 103 and preserves the
  earlier 97-test baseline as history.
- Documentation changes remain uncommitted pending user review; no commit or
  push was performed.

## Milestone 3, Task 3.1: ML architecture and feature engineering (2026-12-23)

### Goal

Build a strict, testable feature-preparation layer over existing telemetry
records for future anomaly detection, without training an Isolation Forest
model and without letting evaluation labels enter feature inputs.

### What was built

- Added `src/features/engineering.py` using only the Python standard library;
  `src/features/__init__.py` exports the public API.
- `prepare_feature_matrix(records)` accepts existing `TelemetryEvent` objects
  from the data layer or mapping records with the same fields.
- The approved features are selected in a fixed, reproducible order:
  `response_time_ms`, `error_count`, `request_volume`,
  `cpu_utilization_pct`, `memory_utilization_pct`.
- The result is an immutable `FeatureMatrix` containing:
  - `feature_names`: the fixed feature column order;
  - `rows`: immutable tuples of float values;
  - `event_ids`: a separate parallel tuple preserving row-to-event mapping.
- `FeatureIssue` and `FeaturePreparationError` report all invalid records with
  record index, event ID when available, field name, and reason. No partial
  matrix is returned when validation fails.
- Empty input returns an empty matrix with the fixed feature names. Input row
  order is preserved and source records are never mutated.
- Inputs are validated for:
  - missing fields;
  - non-numeric values;
  - booleans or non-integers for integer counts;
  - NaN and infinite values;
  - invalid domain values: non-positive response time, negative counts, and
    CPU/memory percentages outside 0-100;
  - missing/blank/non-string event IDs and duplicate event IDs.
- No scaling or transformation is applied in this task. Isolation Forest is
  tree-based and generally scale-insensitive, and any preprocessing that is
  needed later must be fit only on training data to prevent leakage.
- No Isolation Forest model, predictions, or model-output storage was added.

### Feature selection decisions

**Included features (observable telemetry measurements):**

- `response_time_ms`: latency measurement; directly captures latency-spike
  scenarios.
- `error_count`: error volume; captures error-burst scenarios.
- `request_volume`: traffic load; captures traffic-surge scenarios.
- `cpu_utilization_pct`: CPU resource pressure signal.
- `memory_utilization_pct`: memory resource pressure signal.

**Excluded fields:**

- `event_id`: identifier with no meaningful numeric predictive value; it is
  preserved separately for row-to-event mapping.
- `timestamp`: temporal ordering/identifier; not treated as a model feature in
  this task, and any future time-derived features need deliberate design to
  avoid leakage or non-stationary assumptions.
- `is_anomaly`: ground-truth evaluation label; using it would cause target
  leakage and it is only for evaluation.
- `anomaly_type`: ground-truth evaluation label; exclusion prevents label
  leakage.

### Endpoint baseline consideration

The current canonical schema has no endpoint, HTTP method, status-code, or
test-run fields. No such fields were introduced. Endpoint-specific baselines
will require a later reviewed database schema migration (Milestone 7) and
backward-compatible handling of historical telemetry and CSV imports.

### Concepts practiced

- Explicit allowlist-based feature selection and fixed feature ordering.
- Immutable data structures for model matrices and row-to-event mapping.
- Strict validation with structured issue reporting and no partial output.
- Preventing target leakage by keeping evaluation labels outside feature
  preparation.
- Avoiding unnecessary preprocessing and planning leakage-safe preprocessing
  for later training.
- Preserving existing source records and backward compatibility.

### Verification

- Focused: `35 passed` (`tests/test_feature_engineering.py`)
- Full suite: `138 passed`
- Verified against the local SQLite database: 5,000 telemetry events produced a
  5,000-row, 5-feature matrix with matching event IDs and no evaluation-label
  fields.
- No new dependencies were added; `requirements.txt` is unchanged.
- Changes remain uncommitted pending user review; Task 3.2 is next and awaits
  approval.

## Milestone 3, Task 3.2: Isolation Forest implementation and training (2026-12-23)

### Goal

Implement the first ML training layer over the validated Task 3.1 feature
matrix using scikit-learn's Isolation Forest, with reproducible configuration,
deterministic train/evaluation separation, strict input validation, and no
evaluation-label leakage or persistence yet.

### Dependency change

- Added `scikit-learn>=1.8,<2.0` to `requirements.txt` and installed it into
  `.venv` after approval.
- Installed scikit-learn 1.10.0 on Python 3.14.11; transitive packages were
  scipy 1.18.1, joblib 1.6.0, threadpoolctl 3.8.0, and cloudpickle 3.1.3.
  NumPy 2.5.5 was already present.

### What was built

- Hardened `src/features/engineering.py`:
  - `FeatureMatrix.__post_init__` now validates event-ID type/non-empty/uniqueness
    and every feature domain rule even when the matrix is constructed directly.
  - Raw feature validation handles integer overflow as a non-finite error.
- Added `src/features/splitting.py`:
  - `split_feature_matrix(matrix, train_fraction=0.8)` returns chronological
    training and evaluation `FeatureMatrix` objects from the first
    `int(row_count * train_fraction)` rows and the remaining rows.
  - It preserves feature order and event-ID alignment, verifies disjoint and
    complete partitions in tests, rejects invalid fractions and fewer than two
    rows, never mutates the input, and never reads labels.
- Added `src/models/isolation_forest.py`:
  - `IsolationForestConfig` is an immutable validated configuration:
    `n_estimators=100`, `max_samples="auto"`,
    `contamination="auto"`, `random_state=42`.
  - `TrainedIsolationForest` immutably wraps the fitted sklearn estimator,
    fixed feature names, config, and training row count; it requires a fitted
    `IsolationForest`.
  - `train_isolation_forest(matrix, config=None)` accepts only a validated
    `FeatureMatrix`, rejects fewer than two rows and integer `max_samples`
    exceeding row count, fits with `n_jobs=1`, and returns the wrapper.
  - No prediction API, score output, evaluation metrics, persistence, database
    changes, or dashboard integration were added.
- Updated public exports in `src/features/__init__.py` and
  `src/models/__init__.py`.

### Model parameters and trade-offs

- `n_estimators=100`: standard balance between score stability and runtime;
  more trees reduce variance but cost more time/memory.
- `max_samples="auto"`: resolves to `min(256, n_samples)` in sklearn; smaller
  subsamples speed up training and add tree diversity, while larger values use
  more data per tree.
- `contamination="auto"`: avoids assuming an anomaly rate before evaluation.
  Numeric values in `(0, 0.5]` are supported for explicit configuration, but
  must not be tuned using ground-truth labels.
- `random_state=42`: fixed seed for reproducible training.
- `n_jobs=1`: fixed single-threaded local execution for simple, predictable
  runs on the small dataset.
- No scaling or transformation was added; preprocessing remains unchanged from
  Task 3.1 and must be fit on training data only if introduced later.

### Concepts practiced

- Separating unsupervised training from evaluation labels and from later
  prediction/evaluation layers.
- Chronological hold-out splitting to reduce future-data leakage in time-ordered
  telemetry.
- Reusing a validated immutable feature matrix instead of re-implementing
  feature selection in the model layer.
- Explicit configuration validation and model wrapper invariants.
- Reproducibility testing through fixed random seeds and repeated training
  fingerprints.
- Small, layered public APIs exported through package `__init__` modules.

### Verification

- Task 3.2 focused tests: **109 passed** across
  `tests/test_feature_engineering.py`, `tests/test_feature_splitting.py`, and
  `tests/test_isolation_forest.py` (74 new tests including 18 constructor
  hardening tests, 16 split tests, and 40 training tests).
- Full suite: **212 passed**.
- Local SQLite smoke test without reading labels: 5,000 events -> 5,000 feature
  rows -> 4,000 training rows and 1,000 held-out evaluation rows; fitted 100
  trees with 5 features, resolved `max_samples_=256`, and `offset_=-0.5` under
  `contamination="auto"`.
- No model quality metrics were calculated, and no model artifacts or outputs
  were persisted.
- Changes remain uncommitted pending user review; Task 3.3 prediction and
  anomaly score generation is next and awaits approval.

## Milestone 3, Task 3.3: Prediction and anomaly score generation (2026-12-23)

### Goal

Generate immutable, event-aligned anomaly predictions and anomaly scores from a
trained in-memory Isolation Forest and a validated feature matrix, without
accessing evaluation labels or persisting outputs.

### What was built

- Added `PredictionResult` to `src/models/isolation_forest.py`: a frozen,
  slotted dataclass with parallel tuples `event_ids`, `predicted_anomalies`, and
  `anomaly_scores`. Construction validates equal lengths, unique non-empty event
  IDs, boolean predictions, and finite numeric scores, and exposes `row_count`.
- Added `predict_isolation_forest(model, matrix)`:
  - Requires a `TrainedIsolationForest` and a validated `FeatureMatrix` whose
    feature names match the trained model.
  - Preserves `matrix.event_ids` order and mapping.
  - Maps scikit-learn outlier label `-1` to `True` in `predicted_anomalies`.
  - Negates `score_samples` into `anomaly_scores`, so a higher score means more
    anomalous.
  - Returns an empty `PredictionResult` for an empty matrix without calling
    scikit-learn prediction.
  - Does not accept, read, or expose evaluation labels; does not persist or
    modify model artifacts or database state.
- Exported `PredictionResult` and `predict_isolation_forest` from
  `src/models/__init__.py`.
- Added focused tests in `tests/test_anomaly_predictions.py`: alignment, score
  convention, reproducibility, empty input, reordered-row traceability, type
  validation, label independence, generated-telemetry integration, and
  `PredictionResult` hardening.

### Concepts practiced

- Why anomaly scores use negated `score_samples` rather than raw scikit-learn
  `predict` values: both the label and a continuous ranking signal are required
  for later evaluation, ranking, and explanation.
- Immutable, parallel-tuple output preserves the separate row-to-event mapping
  established by `FeatureMatrix`.
- Keeping inference pure and in-memory so persistence (Task 3.4) and database
  integration (Task 3.5) remain separate, reviewable steps.
- Testing label independence explicitly by comparing results from events with
  and without label fields attached.
- Understanding that `contamination="auto"` determines the threshold from the
  model's internal score offset, so predicted anomaly count is model-defined and
  not a quality metric.

### Verification

- Task 3.3 focused tests: **16 passed**
  (`tests/test_anomaly_predictions.py`).
- Combined feature/training/prediction focused run: **125 passed**.
- Full suite: **228 passed**.
- Local SQLite smoke test on the 1,000 held-out rows without reading labels:
  event-ID alignment `True`, 83 model-predicted anomalies, score range
  `(0.353420, 0.685657)`.
- No model quality metrics were calculated, and no model artifacts or outputs
  were persisted.
- Following explicit owner approval, all pending changes were committed and
  pushed to `origin/main`; Task 3.4 model artifact and metadata management is
  next and awaits approval.

## Milestone 3, Task 3.4: Model artifact and metadata management (2026-12-23)

### Goal

Persist a trained Isolation Forest and enough versioned metadata to validate and
restore it locally later, without storing evaluation labels, model predictions,
or database state and without adding dashboard integration or evaluation.

### What was built

- Added `src/models/artifacts.py` and exported its public API from
  `src/models/__init__.py`:
  - Artifact layout: a caller-provided directory containing `model.joblib` for
    the fitted scikit-learn estimator and `metadata.json` for versioned
    metadata. `ARTIFACT_SCHEMA_VERSION = 1`.
  - `ModelArtifactMetadata`: frozen dataclass with schema version, model type,
    scikit-learn/Python versions, approved feature order, validated
    `IsolationForestConfig`, training row count, model filename, and SHA-256
    model checksum. Its `to_dict()` supports deterministic sorted JSON output.
  - `save_isolation_forest_artifact(model, artifact_dir)`: validates
    `TrainedIsolationForest`, dumps only the fitted estimator with joblib,
    computes its SHA-256 checksum, writes metadata, uses temporary files plus
    `os.replace()` so existing artifact files are replaced after successful
    writing, cleans up temporary files, and returns the metadata.
  - `load_model_artifact_metadata(artifact_dir)`: strictly reads and validates
    metadata JSON (required/unexpected keys, config keys and types, feature
    order, digest format, schema version).
  - `load_isolation_forest_artifact(artifact_dir)`: validates metadata,
    verifies the model file checksum, loads the estimator, checks it is a
    fitted scikit-learn `IsolationForest` with expected configuration params
    (`n_jobs=1`) and feature count, then reconstructs a validated
    `TrainedIsolationForest`.
  - `ModelArtifactError(ValueError)`: wraps metadata, file, checksum, and
    artifact validation failures with clear messages.
- No new dependencies: joblib 1.6.0 was already installed as a scikit-learn
  dependency. Standard library additions are `hashlib`, `json`, `os`,
  `platform`, and `tempfile`.
- Added `tests/test_model_artifacts.py` with 43 tests covering roundtrip
  restoration of model/config/predictions, config variants, metadata content
  and checksum, malformed/invalid metadata, missing files, checksum tampering,
  parameter/config mismatch, wrong feature count, non-model/unfitted/corrupt
  estimators, dataclass validation, and label independence.

### Artifact format and compatibility trade-offs

- **Two files instead of one blob:** human-readable JSON metadata can be
  inspected and validated without deserializing a model, while the estimator
  remains in scikit-learn's conventional joblib format.
- **Schema version `1`:** loading rejects unknown versions explicitly rather
  than guessing compatibility. Future format changes must bump the version.
- **Checksum verification:** detects accidental corruption or mismatch between
  `model.joblib` and `metadata.json`, but does not make untrusted pickles safe.
- **Security boundary:** joblib/pickle deserialization can execute code, so only
  local or trusted artifacts should be loaded. The docstring documents this.
- **Library versions recorded, not auto-migrated:** scikit-learn and Python
  versions are stored for diagnostics; there is no automatic converter between
  incompatible scikit-learn versions.
- **Atomic-style replacement:** temporary files are written before replacing
  existing artifact files and are cleaned up on failure; a crash between the two
  replacements leaves a checksum mismatch that loading rejects safely.

### Concepts practiced

- Separating model serialization from model training and prediction wrappers.
- Versioning persisted data formats and validating external input strictly.
- Using checksums for integrity checks and recording provenance metadata.
- Treating local pickle/joblib files as trusted-input boundaries.
- Keeping artifact persistence independent from database model-output storage
  and dashboard integration (Task 3.5).

### Verification

- Task 3.4 focused tests: **43 passed** (`tests/test_model_artifacts.py`).
- Combined feature/training/prediction/artifact focused run: **168 passed**.
- Full suite: **271 passed**.
- Local SQLite smoke test without reading labels: saved and reloaded a model
  trained on 4,000 chronological rows; config, metadata/checksum verification,
  and predictions for all 1,000 held-out rows were identical.
- No model quality metrics were calculated; no predictions or labels were
  persisted in artifacts.
- Task 3.4 changes remain uncommitted pending review; Task 3.5 integration
  with telemetry and dashboard layers is next and awaits approval.

## Milestone 3, Task 3.5: Integration with telemetry and dashboard layers (2026-12-23)

### Goal

Connect the existing feature-engineering, chronological-splitting, training,
prediction, and SQLite telemetry layers so a model run can train on stored
telemetry, store event-aligned model outputs separately from telemetry and
evaluation labels, and be viewed from the dashboard without calculating
evaluation metrics.

### What was built

- Added separate model-output storage to `src/data/storage.py` through additive
  `CREATE TABLE IF NOT EXISTS` schema:
  - `model_runs` stores validated run metadata: run ID, UTC creation timestamp,
    model type, feature order, Isolation Forest configuration, training row
    count, prediction count, and predicted-anomaly count.
  - `model_predictions` stores event-aligned predictions and anomaly scores with
    foreign keys to `model_runs` and `telemetry_events` and composite primary
    key `(run_id, event_id)`.
  - Existing `telemetry_events` and `evaluation_labels` schemas were unchanged;
    no endpoint, HTTP method, status, or test-run fields were added.
  - Added validated immutable dataclasses `ModelRunMetadata`,
    `StoredModelRun`, and `ModelPrediction`, plus overview counts
    `model_run_count`, `model_prediction_count`, and `predicted_anomaly_count`.
  - Added `insert_model_run(metadata, predictions)` for one-transaction writes:
    identical `run_id` replay is idempotent, conflicting metadata or
    predictions raise `ValueError`, duplicate event IDs are rejected, and
    missing telemetry events fail the foreign key and roll back.
  - Added query helpers `fetch_model_runs()`, `get_model_run()`,
    `count_model_runs()`, `fetch_model_predictions()`, and
    `query_model_predictions()`.
- Added `src/models/pipeline.py` and exported its API from
  `src/models/__init__.py`:
  - `run_isolation_forest_pipeline(database, *, run_id, config=None,
    train_fraction=0.8, created_at=None)` reads telemetry through
    `TelemetryDatabase.fetch_events()` only, prepares features, splits
    chronologically, trains, predicts on the held-out partition, and stores the
    run and predictions. It never reads evaluation labels.
  - `created_at` is normalized to UTC ISO 8601; defaults remain the approved
    Isolation Forest settings (`n_estimators=100`, `max_samples="auto"`,
    `contamination="auto"`, `random_state=42`) and 80/20 split.
  - `ModelRunResult` returns the trained model, `PredictionResult`, and stored
    run metadata.
- Extended the dashboard layer:
  - `src/dashboard/queries.py` adds `query_model_runs()` and
    `query_model_predictions()`, reusing existing pagination.
  - `src/dashboard/ui.py` shows separate model-output overview metrics and a
    "Model outputs" section with a run list, selected-run details, an
    event-aligned prediction preview (first 50), and a button to run the default
    pipeline and store a new run (disabled with fewer than 3 telemetry events).
  - Added `model_run_row()` and `model_prediction_row()` helpers; labels are
    never joined or compared.
- Added Task 3.5 tests across `tests/test_storage.py`,
  `tests/test_model_pipeline.py`, `tests/test_dashboard_queries.py`, and
  `tests/test_dashboard_ui.py`.

### Concepts practiced

- Keeping model outputs in separate normalized tables with foreign keys rather
  than altering canonical telemetry or evaluation-label tables.
- Transactional idempotency and explicit conflict detection for persisted runs.
- Separating the ML pipeline's data access from label/evaluation concerns.
- Maintaining chronological train/evaluation partitioning without future data
  leakage.
- Presenting model outputs in a dashboard without implying model quality until
  evaluation is implemented.

### Trade-offs and limitations

- Dashboard training uses only the approved default configuration and 80/20
  split; custom runs require the Python API.
- Dashboard display is intentionally bounded to the latest 200 runs and first
  50 predictions of the selected run for responsiveness.
- Model outputs are stored separately from local artifact files; the dashboard
  pipeline does not save an artifact automatically.
- No accuracy/precision/recall/F1/confusion-matrix metrics are calculated yet;
  that belongs to Milestone 4 and must keep labels out of model inputs.

### Verification

- Task 3.5 focused tests: **95 passed** across the four affected test files.
- Full suite: **306 passed**.
- Local copied-database smoke test under `/tmp/opencode` without reading labels:
  5,000 telemetry events, 4,000 training rows, 1,000 stored predictions, 83
  predicted anomalies, idempotent replay `True`, unchanged labels `True`, and
  stored predictions matched returned predictions.
- Project database kept 5,000 telemetry events and 5,000 evaluation labels with
  empty `model_runs`/`model_predictions` tables.
- Task 3.4 and Task 3.5 changes remain uncommitted pending review; Milestone 4
  ML evaluation is next and awaits approval.

## Milestone 4: ML evaluation and dashboard reporting (2026-12-23)

### Goal

Evaluate stored anomaly predictions against separate ground-truth labels with
precision, recall, F1-score, a confusion matrix, false positives, and false
negatives, without allowing labels into model inputs, training, or prediction,
and show the evaluation report in the dashboard.

### What was built

- Added a separate evaluation package:
  - `src/evaluation/__init__.py` exports the public API.
  - `src/evaluation/metrics.py` defines immutable `EvaluationMismatch` and
    `EvaluationReport` dataclasses and two functions:
    - `evaluate_model_predictions(predictions, labels, *, run_id=None)` validates
      inputs, aligns predictions and labels by event ID, rejects duplicate IDs,
      and computes TP/TN/FP/FN counts plus precision, recall, and F1-score.
    - `evaluate_stored_model_run(database, run_id)` validates the stored run,
      reads predictions from `model_predictions` and labels from
      `evaluation_labels`, and returns the report without modifying the
      database.
  - Predictions without matching labels are excluded and counted in
    `missing_label_count`; labels for unpredicted events are excluded and
    counted in `ignored_label_count`. Undefined precision/recall/F1 values are
    `None`, not fabricated numbers.
  - False positives and false negatives retain event ID, predicted/actual
    status, anomaly score, and anomaly type for reporting, while counts and
    metric ranges are validated by `EvaluationReport`.
- Extended the dashboard:
  - `src/dashboard/queries.py` adds `query_model_evaluation(database, run_id)`.
  - `src/dashboard/ui.py` adds `format_evaluation_metric()`,
    `confusion_matrix_rows()`, `evaluation_mismatch_row()`, and
    `render_model_evaluation()`.
  - The "Model outputs" section now shows evaluation for the selected stored
    run: precision, recall, F1-score, evaluated prediction count, a two-row
    confusion matrix, missing/ignored label counts, and bounded tables of false
    positives and false negatives (first 50 each). Runs without matching labels
    show an explicit informational state.
- Training, feature preparation, and prediction code were not changed and do
  not import the evaluation package or labels.

### Concepts practiced

- Keeping evaluation separate from modeling so ground-truth labels are used
  only after predictions exist.
- Aligning predictions and labels by event ID instead of row position, avoiding
  silent misalignment across training/held-out partitions.
- Handling undefined metrics honestly with `None`/`N/A` instead of dividing by
  zero or inventing zero values.
- Reporting confusion-matrix counts and concrete false-positive/false-negative
  cases rather than only a single aggregate score.
- Making evaluation read-only and on-demand; results are not persisted.

### Trade-offs and limitations

- Stored labels are read at evaluation time; changing labels changes the next
  evaluation report without altering stored predictions.
- Predictions outside the labeled set are excluded with a count rather than
  treated as normal events.
- Labels for events the model did not predict are ignored with a count; for the
  80/20 split this includes the training partition.
- Evaluation results are not stored in SQLite, so dashboard evaluation is
  recalculated on each render.
- Dashboard mismatch tables preview at most 50 false positives and 50 false
  negatives per selected run.
- `contamination="auto"` remains untuned and must not be tuned using labels.

### Verification

- Milestone 4 focused tests: **66 passed** across `tests/test_evaluation.py`,
  `tests/test_dashboard_queries.py`, and `tests/test_dashboard_ui.py`.
- Full suite: **325 passed** (Milestone 4 added 19 tests over 306).
- Copied-database smoke test under `/tmp/opencode` using a default Isolation
  Forest run on the 5,000-event dataset copy: 1,000 predictions evaluated, 0
  missing labels, 4,000 labels for unpredicted training events ignored,
  TP=49, TN=916, FP=34, FN=1, precision `0.5903614457831325`, recall `0.98`,
  F1 `0.7368421052631579`; labels unchanged.
- The original project database remains at 5,000 telemetry events, 5,000
  evaluation labels, and 0 stored model runs/predictions.
- Task 3.4, Task 3.5, and Milestone 4 changes remain uncommitted pending review;
  Milestone 5 (local Ollama explanations) is next and awaits approval.

## Milestone 5: Local Ollama AI explanations (2026-12-23)

### Goal

Add local Ollama explanations for stored model-predicted anomalies while
keeping ML detection authoritative: the LLM must never generate, re-rank, or
override anomaly predictions or scores, evaluation labels must never enter
prompts, and generated explanations must be clearly marked unverified.

### What was built

- Added a separate `src/llm/` package so the explanation layer remains
  independent from features, training, prediction, evaluation, and storage:
  - `src/llm/models.py`: immutable validated `AnomalyEvidence`,
    `TelemetrySummary`, `ExplanationEvidence`, and `GroundedExplanation`
    dataclasses. `GroundedExplanation` ties generated text to the exact
    `ExplanationEvidence` supplied and requires `run_id` to match the evidence.
  - `src/llm/prompts.py`: `EXPLANATION_SYSTEM_PROMPT`,
    `EXPLANATION_RESPONSE_SCHEMA`, and deterministic
    `build_explanation_prompt(evidence)`. The prompt contains exact event IDs,
    timestamps, telemetry values, model run metadata, and scores; it explicitly
    forbids creating/changing/overriding predictions or scores and requires JSON
    with `summary`, `hypotheses`, and `recommendations`. Evaluation labels and
    label fields are never included.
  - `src/llm/client.py`: standard-library local-only `OllamaClient`:
    - Accepts only `localhost`, `127.0.0.1`, and `::1` on `/api/generate`;
      rejects credentials, paths, queries, fragments, and non-local hosts.
    - Sends non-streaming POST requests with `think=False`, `temperature=0`, an
      optional system prompt, and structured response format.
    - Defaults: base URL `http://127.0.0.1:11434`, model `qwen3:8b`, timeout
      600 seconds.
    - Maps transport/HTTP/JSON/shape errors to `OllamaUnavailableError`,
      `OllamaTimeoutError`, or `OllamaResponseError` under `OllamaError`.
  - `src/llm/explanations.py`: `build_explanation_evidence()` reads only stored
    telemetry, model run metadata, and predictions; selects the top predicted
    anomalies by descending stored anomaly score with event ID as tie-breaker
    (default 5, hard maximum 20); computes telemetry averages across all stored
    events; never reads evaluation labels or modifies the database.
    `parse_explanation_response()` strictly validates JSON with exactly
    `summary`, non-empty string-list `hypotheses`, and non-empty string-list
    `recommendations`. `explain_stored_run()` requires at least one predicted
    anomaly, builds evidence and prompt, calls local Ollama, and returns an
    immutable unverified `GroundedExplanation` without writing to SQLite.
  - `src/llm/__init__.py`: public exports.
- Extended `src/dashboard/ui.py`:
  - `explanation_evidence_row(rank, anomaly)` formats observed telemetry/model
    evidence only (no label columns).
  - `render_model_explanation(database, selected_run)` adds controls inside the
    selected-run "Model outputs" area: local model text input, disabled-state
    handling for blank model names and zero-anomaly runs, generate button with
    an `st.spinner`, separate observed-evidence table, and generated
    summary/hypotheses/recommendations labelled unverified.
  - Timeout/unavailable warnings, response/general errors, and clearing of
    stale session-state explanations on failure; stored predictions, labels,
    and runs are never modified. Explanations are not persisted to SQLite.
- Added tests:
  - `tests/test_llm_explanations.py`: 53 focused tests (including parametrized
    validation cases) for evidence selection/order/summaries, label
    independence, prompt grounding/no-override, local URL/option/request
    validation, transport/HTTP/malformed-response mapping, strict JSON parsing,
    service behavior, no-anomaly handling, database preservation, and model
    validation.
  - `tests/test_dashboard_ui.py`: 7 explanation tests (33 total in that file)
    covering evidence-row fields/validation, generated explanation display and
    unverified warnings, unavailable/timeout/response/generic error handling,
    zero-anomaly disabled state, and blank model-name disabled state.
  - Total Milestone 5 additions: 60 tests.

### Data flow

```text
Stored telemetry + model_runs + model_predictions
                     │  (no evaluation_labels query)
                     ▼
       build_explanation_evidence()
       top predicted anomalies by score + telemetry averages
                     │
                     ▼
          build_explanation_prompt()
                     │  evidence JSON + strict rules/schema
                     ▼
   OllamaClient.generate() ──► local Ollama /api/generate
                     │  text response containing JSON
                     ▼
      parse_explanation_response()
                     │  validates exact keys and text types
                     ▼
   GroundedExplanation (unverified) ──► dashboard session state only
```

### Key decisions and trade-offs

- **Separate layer:** Keeping explanation code in `src/llm/` prevents training,
  prediction, and evaluation from depending on Ollama and preserves the
  detection/explanation boundary.
- **Label-free evidence:** Only telemetry, model-run metadata, and predictions
  are read. Tests monkeypatch label-read methods to fail and verify labels are
  never queried; this prevents ground truth from steering explanations.
- **Exact evidence over free-form context:** The prompt includes exact values
  and a structured JSON schema, reducing ambiguity and making the observed
  evidence separately displayable. Limitations remain: generated hypotheses and
  recommendations are unverified and can still be incomplete or wrong.
- **Local-only HTTP with standard library:** Uses `urllib.request`/`json` rather
  than adding an Ollama Python package; only local hostnames are allowed and
  credentials/paths are rejected.
- **Structured response validation:** Requiring exactly `summary`, `hypotheses`,
  and `recommendations` catches malformed or unexpected model output rather than
  silently displaying uncontrolled text. Flexibility is limited to string lists
  (empty lists are allowed).
- **No persistence:** Explanations stay in Streamlit session state only, so
  generated text cannot be confused with stored model outputs or become stale
  evidence. Repeated generation is a new local inference call.
- **Timeout trade-off:** CPU inference is slow. The original 120-second attempt
  timed out; a live 3-anomaly call succeeded in 273.27 seconds. The default
  timeout is 600 seconds to accommodate the dashboard's default 5-anomaly
  request, at the cost of longer waits before timeout feedback. A spinner shows
  progress while waiting.
- **Bounded evidence:** Default 5 anomalies and hard maximum 20 keep prompts and
  runtime manageable; telemetry averages still summarize all stored events, and
  evidence ordering is transparent and deterministic.
- **No modification of stored outputs:** Explanations never write to SQLite,
  never alter predictions/scores/labels/runs, and never generate predictions.
  The dashboard disables generation for runs with zero predicted anomalies.

### Commands and expected output

Focused tests:

```bash
.venv/bin/python -m pytest -q tests/test_llm_explanations.py tests/test_dashboard_ui.py
```

Expected focused result: **86 passed**.

Full suite:

```bash
.venv/bin/python -m pytest -q
```

Expected full result: **385 passed**.

Python API usage (requires local Ollama running with a local model):

```python
from src.data.storage import TelemetryDatabase
from src.llm import OllamaClient, explain_stored_run

database = TelemetryDatabase("data/sentinel_lens.db")
result = explain_stored_run(
    database,
    "local-demo-run",
    client=OllamaClient(model="qwen3:8b"),
)
print(result.summary)
print(result.hypotheses)
print(result.recommendations)
```

Common errors are controlled exceptions rather than unknowns:
`OllamaUnavailableError` (service unreachable), `OllamaTimeoutError` (timeout),
`OllamaResponseError` (HTTP error, invalid JSON, missing/extra keys, wrong text
types), and `ValueError` for missing runs, runs with no predicted anomalies, or
invalid arguments. The dashboard catches these and shows warning/error messages
without crashing or changing stored outputs.

### Verification

- Focused Milestone 5 tests: **86 passed** across
  `tests/test_llm_explanations.py` and `tests/test_dashboard_ui.py`.
- Full suite: **385 passed** (325 before Milestone 5; 60 added: 53 LLM tests +
  7 dashboard UI tests).
- Live local Ollama smoke test on a fresh copy of `data/sentinel_lens.db` at
  `/tmp/opencode/sentinel_m5_smoke.db`:
  - Default Isolation Forest pipeline stored 1,000 predictions and 83 predicted
    anomalies.
  - Evidence selected 3 anomalies ordered `EVT-004721`, `EVT-004240`,
    `EVT-004364` by descending stored score.
  - `qwen3:8b` returned valid structured JSON in 273.27 seconds on CPU;
    `result.evidence.selected_anomaly_count == 3`.
  - Stored predictions and labels remained unchanged; stored model run count
    was 1; explanations were not persisted.
  - The original project database remains at 5,000 telemetry events, 5,000
    evaluation labels, and 0 model runs.
- No new Python dependencies were added for Milestone 5; local Ollama is an
  external runtime accessed via standard-library HTTP.
- Changes remain uncommitted pending review. Milestone 6 (local demo web
  application) is next and awaits explicit approval.

## Milestone 6: Local synthetic demo web application (2026-12-24)

### Goal

Provide an independent, local-only, login-based synthetic demo application with
realistic login, dashboard, profile, and search workflows, and instrument
normal request processing so a later milestone can collect telemetry. The app
must stay separate from the SentinelLens dashboard UI and SQLite storage and
must never handle real accounts or sensitive data.

### What was built

- `src/demo_app/` is a standard-library HTTP application with no new Python
  dependency and no imports from SentinelLens storage, dashboard, ML,
  evaluation, or LLM layers.
- `src/demo_app/data.py`:
  - Three fictional accounts (`demo_analyst`, `demo_manager`, `demo_qa`) with
    synthetic credentials stored only as salted PBKDF2-SHA256 hashes and
    constant-time verification, including a dummy hash for unknown usernames.
  - `SyntheticAccountRepository` validates duplicate usernames/orphan
    credentials and updates display name/bio with trimming, length limits, and
    control-character rejection.
  - `SyntheticCatalog` provides twelve fictional knowledge-base items and a
    thread-safe, case-insensitive substring search across title, category, and
    summary with blank/length validation and a 20-result cap.
- `src/demo_app/state.py`:
  - In-memory `DemoApplication` with opaque session tokens, one-hour TTL,
    256-session cap evicting the oldest session, and CSRF tokens for profile
    updates and logout.
  - Authenticated operations raise `AuthenticationRequiredError`; invalid CSRF
    tokens raise `CsrfError`; `DemoSession.csrf_token` and `SessionHandle.token`
    are hidden from `repr()`.
- `src/demo_app/views.py`: escaped server-rendered HTML for login, dashboard,
  profile, search, not-found, and error pages. Dynamic values, messages, search
  queries, and results are HTML-escaped.
- `src/demo_app/instrumentation.py`:
  - Immutable validated `RequestObservation` (UTC ISO timestamp, allowed route
    label, allowed HTTP method, integer status code, finite non-negative
    duration) and thread-safe `RequestInstrumentation` with bounded history
    (default 500), clock injection, observer subscriptions, and isolated
    observer failures.
  - Records only safe fixed metadata; raw paths, query strings, form data,
    headers, cookies, tokens, passwords, usernames, profile text, and search
    terms are never accepted or stored.
- `src/demo_app/server.py`:
  - `DemoHTTPServer` / `DemoRequestHandler` bound only to `127.0.0.1` or
    `localhost`; routes `/`, `/login`, `/logout`, `/dashboard`, `/profile`,
    `/search`.
  - Bounded form/query parsing, 303 redirects, 400 bad-request handling, 404,
    405 with `Allow`, generic safe 500 error page, security headers
    (`Cache-Control: no-store`, `X-Content-Type-Options: nosniff`,
    `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, restrictive CSP),
    HttpOnly/SameSite=Lax session cookie, connection closing after each
    response, and flushed startup message.
- `src/demo_app/__main__.py`: `python -m src.demo_app [--host {127.0.0.1,localhost}] [--port PORT]`
  with defaults `127.0.0.1:8765`.
- Session-start hardening of the untracked demo-app implementation:
  - Boolean durations are rejected by `RequestInstrumentation.record()` before
    float coercion instead of being accepted.
  - CSRF tokens are hidden from session `repr()`.
  - Responses set `Connection: close` and close the connection so unread
    request bodies on early redirects cannot be parsed as a second request.
  - Startup listener print uses `flush=True` so piped/subprocess startup lines
    arrive immediately.
- Added `tests/test_demo_app.py` with 95 focused tests covering data/repository
  validation and hashing, catalog search and limits, sessions/TTL/eviction/CSRF,
  instrumentation validation/bounds/subscribers/privacy, HTML escaping for all
  views, real local HTTP workflows and error statuses, observation content and
  non-leakage of secrets, CLI parsing, and source-layer independence.

### Key decisions

- Use only the standard library (`http.server`, `http.cookies`, `secrets`,
  `hmac`, `hashlib`, `html`, `threading`, `time`) rather than a web framework,
  preserving the no-unapproved-dependency rule and keeping the demo independent.
- Keep all demo state in memory. Accounts, password hashes, profile edits,
  sessions, and request observations reset when the process stops, avoiding
  accidental persistence of synthetic credentials and avoiding any premature
  database schema change.
- Treat the recorded observation as a safe, closed shape: only fixed route
  labels and allowed methods can be recorded, so sensitive request data cannot
  be serialized even accidentally. The observation set is not yet connected to
  SQLite; that is Milestone 7 work.
- Close each HTTP connection after the response. The tiny local app does not
  need persistent connections, and closing avoids unread-body reinterpretation
  after early redirects or rejected requests.
- Keep Milestone 7 boundaries intact: no endpoint, HTTP method, status, or
  test-run columns were added to SQLite and no telemetry collector exists yet.

### Concepts practiced

- Standard-library HTTP servers, request routing, status codes, redirects, and
  security headers.
- Password hashing with per-user salts, PBKDF2-HMAC-SHA256, and constant-time
  digest comparison.
- Server-side sessions, expiration, capacity eviction, opaque tokens, and CSRF
  protection for state-changing requests.
- HTML escaping and safe rendering of user-controlled search/profile content.
- Privacy-by-design instrumentation: bounded queues, allow-lists, validation,
  and observer error isolation.
- End-to-end integration testing over loopback HTTP with standard-library
  clients and isolated temporary server ports.

### Commands and expected output

Focused demo-app tests:

```bash
.venv/bin/python -m pytest -q tests/test_demo_app.py
```

Expected result: **95 passed**.

Full suite:

```bash
.venv/bin/python -m pytest -q
```

Expected result: **480 passed** (385 before Milestone 6 + 95 demo-app tests).

Run the demo app:

```bash
.venv/bin/python -m src.demo_app
```

Expected output: `Synthetic demo listening on http://127.0.0.1:8765`.

### Verification

- Focused Milestone 6 run: **95 passed** in `tests/test_demo_app.py`.
- Full suite: **480 passed**.
- Live subprocess smoke test with `python -m src.demo_app --host 127.0.0.1
  --port 8766`:
  - `GET /` returned 200 (login page).
  - Valid login returned 303 to `/dashboard` and the dashboard returned 200
    with welcome content.
  - `GET /search?q=privacy` returned 200 with 2 synthetic results.
  - Profile update returned 200 with saved confirmation.
  - Logout returned 303 to `/login`; stderr was empty.
- Local database unchanged: 5,000 telemetry events, 5,000 evaluation labels,
  0 model runs, 0 model predictions.
- Changes remain uncommitted pending review.

## Milestones 7-9: Automatic collection, Playwright QA integration, and QA reporting (2026-12-24)

### Goal

Continue beyond verified Milestones 0-6 with incrementally tested, backward
compatible implementations of:

- **Milestone 7:** privacy-safe automatic telemetry collection for the demo app
  using additive versioned SQLite migrations, preserving historical CSV data.
- **Milestone 8:** Python Playwright QA integration with unique test-run IDs,
  telemetry/test-result correlation, individual and suite reporting, cross-run
  comparison, and unusual operational/performance pattern detection.
- **Milestone 9:** deterministic test-run reports, performance trends,
  normal-vs-abnormal comparison, downloadable Markdown/JSON outputs, dashboard
  controls, and evidence-grounded local Ollama explanations.

### What was built

- `src/data/migrations.py`: versioned additive SQLite migrations tracked in
  `schema_migrations`:
  - v1 `baseline_telemetry_schema` uses the existing DDL with `IF NOT EXISTS`;
  - v2 `telemetry_request_metadata` adds nullable `endpoint`, `http_method`,
    `response_status`, and `test_run_id` columns plus indexes on
    `telemetry_events`;
  - v3 `qa_test_runs_and_results` adds `test_runs` and `test_results` tables and
    indexes.
  - `TelemetryDatabase.initialize()` applies pending migrations safely to new,
    legacy, partial, and CSV-imported databases; historical rows keep NULL
    request metadata.
- `src/data/storage.py`: added immutable validated `CollectedTelemetryEvent`,
  `TestRun`, and `TestResult` models; duplicate-safe collected-event storage and
  fetch/count helpers; test-run/result start/record/finish/get/list/fetch/count
  helpers; and row converters.
- `src/collection/`:
  - `DemoTelemetryCollector` subscribes to the demo app's
    `RequestInstrumentation`, maps each observation to one privacy-safe row,
    buffers (default batch size 50), flushes on threshold/close, associates rows
    with an active validated test-run ID, and isolates observer failures.
  - Captured/derived fields: UTC timestamp, fixed endpoint label, HTTP method,
    response status, response duration with a 0.001 ms floor for the existing
    positive-duration constraint, error count (`1` for status >= 400), request
    volume (`1`), and best-effort local process CPU/memory percentages clamped
    to 0-100 with `0.0` fallbacks.
  - `ProcessResourceSampler` reads only local process/system counters.
  - `python -m src.collection` serves the local demo app with automatic
    collection and flushes on `Ctrl+C`.
  - `src/demo_app/` remains independent of SQLite/collection imports. Passwords,
    tokens, cookies, usernames, raw paths, queries, profile text, and search
    terms are never collected or stored.
- `src/qa/`:
  - `playwright_runner.py` starts a temporary loopback demo server and
    collector per run, generates unique `qa-<timestamp>-<hex>` run IDs, resolves
    system Chrome/Chromium (`SENTINEL_LENS_BROWSER_PATH`/candidates) or
    Playwright's default browser, runs six default demo browser cases in
    isolated contexts, stores per-case `TestResult`s, correlates every
    collected request with the run ID, finalizes suite status, and marks
    infrastructure/browser failures as `error`.
  - `analysis.py` provides deterministic run summaries, baseline comparison
    (default newest prior passed run), operational findings, and chronological
    trends. Thresholds: error rate >= 20%, regression >= 1.5x and >= 5 ms,
    improvement <= 0.67x and <= -5 ms, error-rate delta >= 10 percentage points,
    request volume >= 2x with baseline >= 5 requests, plus missing telemetry,
    failed tests, HTTP 4xx/5xx, run status changes, and a high-severity
    `run_error` finding when run status is `error`.
  - `python -m src.qa` runs the built-in suite from the CLI.
  - Added `playwright>=1.66,<2.0` to `requirements.txt` (Playwright 1.66.1 in
    `.venv`); live Chrome runs use local system Chrome.
- `src/reports/`:
  - `models.py` builds deterministic `TestRunReport` objects with test results,
    telemetry summary, baseline comparison, and findings.
  - `rendering.py` renders Markdown/JSON reports and performance trends and
    writes optional output files.
  - `explanations.py` builds evidence-only Ollama prompts/payloads excluding
    evaluation labels and raw test error messages, strictly parses JSON
    `summary`/`hypotheses`/`recommendations`, marks output unverified, and
    generates explanations read-only via the existing local `OllamaClient`.
  - `python -m src.reports` supports reports, `--baseline-run-id`,
    `--format markdown|json`, `--output`, `--trends`, `--limit`, and Markdown
    `--explain`.
- Dashboard (`src/dashboard/queries.py`, `src/dashboard/ui.py`) adds QA report
  query helpers and a section with run selector, case results, telemetry
  metrics, findings, trend preview, Markdown/JSON download buttons, and an
  optional grounded explanation button/output.
- Marked `TestRun`, `TestResult`, `TestRunComparison`, and `TestRunReport` with
  `__test__ = False` to prevent pytest collection warnings; renamed helper to
  `run_test_results`.

### Key decisions and boundaries

- Migrations are additive/versioned; no destructive changes and historical
  rows remain valid. Request metadata is not a model input feature.
- Collector values are derived conservatively where raw measurement is
  unavailable (duration floor, volume 1, status-derived error count, clamped
  resource samples with safe fallbacks).
- Report comparisons and findings are deterministic heuristics, not ML.
- Explanations remain local-only, read-only, unverified, and grounded only in
  deterministic report evidence; labels and raw test error messages never enter
  prompts. Ollama output can still be incomplete or incorrect.
- QA runner needs an installed local Chrome/Chromium or Playwright browser and
  targets only the loopback synthetic demo app.
- Keep all work local/synthetic; use `/tmp/opencode` copies for database smoke
  tests so `data/sentinel_lens.db` remains untouched. All changes through
  Milestone 9 were committed and pushed to `origin/main` on 2026-12-24 after
  explicit user approval following 543 passing tests and a successful browser
  check of the Streamlit dashboard.

### Concepts practiced

- Versioned forward-only SQLite schema migrations and compatibility with legacy
  data/CSV imports.
- Privacy-by-design subscriber collection, buffering/flushing, thread-safe
  observer isolation, and derived telemetry metrics.
- Browser test automation with Playwright, isolated contexts, unique run IDs,
  telemetry/result correlation, and infrastructure error finalization.
- Deterministic baseline comparison, thresholded anomaly/operational findings,
  and chronological trend analysis.
- Strict LLM response validation, evidence grounding, label/error redaction, and
  read-only reporting integrated with Streamlit downloads/controls.

### Commands and verification

Focused tests:

```bash
.venv/bin/python -m pytest -q tests/test_telemetry_collection.py tests/test_qa_integration.py tests/test_qa_reports.py
```

Expected result: **63 passed**.

Full suite:

```bash
.venv/bin/python -m pytest -q
```

Expected result: **543 passed** (480 before Milestones 7-9 + 63 new tests).

CLI smokes (using temporary database paths under `/tmp/opencode`):

```bash
.venv/bin/python -m src.collection --db /tmp/opencode/sentinel_m7_m9_smoke/collector_smoke.db --port 0
.venv/bin/python -m src.qa --db /tmp/opencode/sentinel_m7_m9_smoke/qa_smoke.db
.venv/bin/python -m src.reports --db /tmp/opencode/sentinel_m7_m9_smoke/qa_smoke.db --run-id qa-smoke-2
.venv/bin/python -m src.reports --db /tmp/opencode/sentinel_m7_m9_smoke/qa_smoke.db --trends
```

Verified results (2026-12-24):

- Focused tests: **63 passed** (30 collection/migrations/privacy/resources/CLI,
  10 Playwright integration/analysis/CLI, 23 reports/trends/explanations/
  dashboard/CLI).
- Full suite: **543 passed**.
- Live collection smoke: search + login requests captured as safe `search` and
  `login` rows, flushed 2 rows on SIGINT; no query string, username, or password
  stored.
- Live Playwright CLI smoke: two full 6-test runs passed, each correlating 21
  telemetry rows; report CLI rendered comparison with prior run and trends CLI
  succeeded.
- Database copy smoke under `/tmp/opencode/sentinel_m7_m9_smoke` migrated to
  schema version 3 (v1-v3 applied) with 5,000 telemetry events and 5,000 labels
  preserved; original `data/sentinel_lens.db` hash stayed unchanged.
- Changes were committed and pushed to `origin/main` on 2026-12-24 following
  explicit user approval after 543 tests passed and the Streamlit dashboard
  opened at `http://127.0.0.1:8501` with HTTP 200 and no page/console errors.

## Milestones 10-12: Canonical CSV export, telemetry time series, and evaluation-label explorer (2026-12-27)

### Starting point and scope

The project started this session at HEAD `ef28951` with a clean working tree
and **543 passed** tests. Milestones 0-9 were complete, so the next steps were
derived only from documented gaps in the handover/status, avoiding duplicate
milestone work:

- **Milestone 10 — Canonical CSV export:** architecture docs said CSV
  import/export was supported, but no export existed.
- **Milestone 11 — Telemetry time-series analytics:** known dashboard
  limitation stated there were no time-series charts.
- **Milestone 12 — Evaluation-label explorer:** known dashboard limitation
  stated there was no browsable evaluation-label table.

No new dependencies were added. All work uses the existing standard library,
Streamlit, and established project boundaries.

### Milestone 10 — Canonical CSV export

Problem: stored telemetry and labels could be imported from CSV but not
exported, making backup/interchange and round-trip verification impossible.

Approach:

- Added `src/data/export.py`:
  - `render_telemetry_csv(events)` and `render_labels_csv(labels)` validate
    record types and use `csv.DictWriter` with exact canonical
    `TELEMETRY_COLUMNS` and `LABEL_COLUMNS` headers.
  - `export_telemetry_csv(database, path)` and `export_labels_csv(database,
    path)` read stored rows in deterministic order via `fetch_events()`/
    `fetch_labels()` and return exported counts.
  - `build_telemetry_csv_export(database)` and `build_labels_csv_export(database)`
    return read-only CSV text for dashboard download buttons.
  - `_write_text_atomically(path, text)` creates parent directories, rejects
    directory targets, writes UTF-8 to a temporary file in the target
    directory, then calls `os.replace`; any failure cleans up the temporary
    file.
  - `python -m src.data.export` CLI (`build_parser()`, `main()`) supports
    `--db`, `--telemetry-out`, and `--labels-out`; at least one output is
    required, and missing or directory database paths are rejected without
    creating a database.
- Added `render_data_export(database)` to `src/dashboard/ui.py` after the CSV
  upload section, with separate download buttons and a caption explaining
  canonical headers and metadata exclusion. Empty databases show captions
  instead of disabled buttons.
- Boundary preserved: telemetry export embeds no evaluation-label fields and
  no collected request metadata (`endpoint`, `http_method`, `response_status`,
  `test_run_id`); labels export is a separate file with only label columns.
  SQLite is read-only during export.

Data flow:

```text
SQLite telemetry_events ──► fetch_events() ──► render_telemetry_csv()
                                                     │
                                              temp file + os.replace
                                                     ▼
                                    canonical telemetry CSV (CLI/download)
SQLite evaluation_labels ──► fetch_labels() ──► render_labels_csv() ──► labels CSV
```

### Milestone 11 — Telemetry time-series analytics

Problem: the dashboard could page/filter raw events but could not show trends
over time.

Approach:

- Added to `src/dashboard/queries.py`:
  - `TELEMETRY_SERIES_INTERVALS = ("hour", "day")` and default `"day"`.
  - Immutable `TelemetrySeriesPoint` containing `bucket_start`, `event_count`,
    `average_response_time_ms`, `total_error_count`, `events_with_errors`,
    and `total_request_volume`; validates canonical whole-hour UTC timestamp,
    non-negative counts, `events_with_errors <= event_count`,
    `total_error_count >= events_with_errors`, and finite positive average.
  - `build_telemetry_timeseries(database, filters=None, *, interval="day")`
    reuses `TelemetryFilters` through `database.query_events(...)`, buckets in
    UTC hour or UTC day starts, aggregates only telemetry, and returns points
    ordered oldest to newest with rounded 4-decimal average response time.
    Empty matches return `()`; unpopulated buckets are not created.
  - Analytics queries never read or join evaluation labels.
- Added `telemetry_series_chart_rows()` and
  `render_telemetry_timeseries()` in `src/dashboard/ui.py`, rendered inside
  the telemetry explorer after the existing empty-state guard. The UI adds a
  "Time-series interval" selectbox (Day/Hour), a bucket-count caption, and
  three existing Streamlit `st.line_chart` charts: average response time (ms),
  total error count, and total request volume. No new chart dependency was
  needed.

### Milestone 12 — Evaluation-label explorer

Problem: evaluation labels were available only as counts, upload diagnostics,
and the selected-run evaluation report; there was no browsable label table.

Approach:

- `TelemetryDatabase.query_labels()` in `src/data/storage.py` now accepts
  optional `event_id_contains`, `is_anomaly`, and `anomaly_type` filters with
  existing `limit`/`offset`. Inputs are validated and stripped, blanks become
  `None`, `is_anomaly` must be bool or `None`, LIKE wildcards in
  `event_id_contains` are escaped, and all values are bound parameters. Labels
  are read only from `evaluation_labels` and never joined to telemetry.
- Added `LabelFilters`, `build_label_filters()`, and optional `filters=` on
  `query_evaluation_labels()` in `src/dashboard/queries.py`.
- Added `render_label_explorer()` and `evaluation_label_row()` in
  `src/dashboard/ui.py`, rendered between telemetry and CSV upload:
  - event-ID substring input, exact anomaly-type input, status selectbox
    (All labels/Anomalies only/Normal only), page-size selectbox (10/25/50/
    100, default 50), and pagination keyed `label_page`/`label_page_size`.
  - Separate label-only table showing `event_id`, `is_anomaly`, and
    `anomaly_type`; empty state shows "No evaluation labels match the current
    filters."; stale page numbers clamp when filters shrink results.
- Adjusted the existing QA dashboard privacy test in `tests/test_qa_reports.py`
  because labels are now intentionally shown in the label explorer. The test
  still forbids label values in markdown/warnings/errors/info and all
  telemetry/QA tables, and now verifies the value appears only in the label
  table.

### Tests and verification

New tests (27 total; 570 total suite):

- `tests/test_data_export.py` (9): canonical empty headers, wrong record type
  errors, full round-trip via ingestion and fresh-database import, metadata/
  label exclusion, directory rejection and no temp leftovers, overwrite,
  type validation, CLI outputs/errors, and dashboard download controls.
- `tests/test_dashboard_analytics.py` (10): daily/hourly aggregate values and
  ordering, filter reuse (error status, UTC dates, escaped `%`/`_`, response
  bounds), label-query prohibition, empty results and validation, immutability,
  point validation (including whole-hour enforcement), chart-row helper, and
  AppTest interval switch/filter behavior with chart-element checks.
- `tests/test_label_explorer.py` (5): label-only row helper, dashboard
  filtering/pagination/table separation, page sizes, normal filter/empty state,
  and read-only filtered query helper.
- Additive tests in `tests/test_storage.py` (1) and
  `tests/test_dashboard_queries.py` (2).

Focused and full runs (2026-12-27):

```bash
.venv/bin/python -m pytest -q tests/test_data_export.py tests/test_dashboard_ui.py tests/test_importer.py tests/test_stream_upload.py
# 59 passed
.venv/bin/python -m pytest -q tests/test_dashboard_analytics.py tests/test_dashboard_ui.py tests/test_dashboard_queries.py
# 68 passed
.venv/bin/python -m pytest -q tests/test_label_explorer.py tests/test_dashboard_queries.py tests/test_storage.py
# 66 passed
.venv/bin/python -m pytest -q
# 570 passed
```

Smoke tests used `/tmp/opencode/m10-smoke` and a copy of the local database:

- CLI exported 5,000 telemetry and 5,000 evaluation-label rows with exact
  canonical headers.
- Re-importing both exported files into a fresh database inserted all 5,000
  telemetry events and 5,000 labels, and `fetch_events()`/`fetch_labels()`
  matched the source exactly.
- Hourly analytics produced 417 buckets; daily analytics produced 18 buckets;
  both covered all 5,000 events.
- Streamlit `AppTest` against the copied database rendered with 0 exceptions,
  2 tables, and 2 download buttons.
- Original `data/sentinel_lens.db` remained untouched (`sha256
  5051af3abe4d5b415663a4a1a47225791ae7237c5fa9fef7dd9bfb1c875ff994`, 5,000
  events/5,000 labels/0 model runs/0 predictions).

### Decisions and learned concepts

- Canonical export should reuse the exact ingestion schema rather than invent
  a new interchange format; separating telemetry and labels preserves the
  project's evaluation-label boundary, and excluding collected request metadata
  keeps canonical exports import-compatible.
- Atomic writes (same-directory temp file + `os.replace`) avoid partial CSV
  files and make overwrite behavior predictable; byte-exact tests must account
  for `csv` module `\r\n` line endings versus `Path.read_text()` newline
  translation.
- Time buckets need explicit canonical UTC formatting and whole-hour validation
  so chart labels and tests are deterministic; filtering raw events first and
  aggregating in Python reuses existing validated filter/query logic.
- Evaluation labels stay isolated: label queries and the label explorer never
  join telemetry, and label filtering is parameterized with escaped LIKE
  wildcards.
- Adding a legitimate new UI surface can require narrowing an older privacy
  test's scope; preserve the original security intent (labels only in the
  designated evaluation-label table) rather than simply deleting the test.

Milestones 10-12 changes were **committed and pushed to `origin/main`** on
2026-12-27 following explicit user approval, together with Milestone 13 Task
13.1 and a README rewrite into a shorter plain-language guide for
non-technical readers.

## Milestone 13 Task 13.1: Configurable dashboard model-run controls (2026-12-27)

### Problem and milestone breakdown

After Milestones 10-12, the documented dashboard limitation said the model
section's run button used only the default Isolation Forest configuration and
an 80/20 split. That made it impossible to test different tree counts, random
seeds, or chronological split sizes from the UI even though the underlying
pipeline already accepted `IsolationForestConfig` and `train_fraction`.

The next milestone is **Milestone 13 — Configurable and Reproducible Model
Runs**:

- **Task 13.1 — Dashboard model-run configuration controls** (complete
  locally, uncommitted): let the user configure the next run safely from the
  dashboard, persist the chosen configuration in run metadata, and keep stored
  runs immutable.
- **Task 13.2 — Model-run CLI** (pending): expose the same label-free pipeline
  offline with validated configuration flags, an existing-database
  requirement, and a stored-run summary.

### Approach

- Added three bounded `st.number_input` controls to `render_model_outputs()`
  in `src/dashboard/ui.py`:
  - trees: `1`-`500`, default `100`, step `1`, key `model_n_estimators`;
  - random state: `0`-`2**32 - 1`, default `42`, step `1`, key
    `model_random_state`;
  - chronological training split fraction: `0.50`-`0.95`, default `0.80`, step
    `0.05`, displayed with two decimals, key `model_train_fraction`.
- On click, the UI builds
  `IsolationForestConfig(n_estimators=..., random_state=...)` and passes it
  with `train_fraction` to the existing `run_isolation_forest_pipeline()`. The
  pipeline still reads only telemetry, splits chronologically, trains, predicts
  on the held-out partition, and stores the run and predictions transactionally.
- Kept `max_samples="auto"` and `contamination="auto"` fixed. A caption states
  that configuration applies only to the next new run, stored runs remain
  immutable, and those two settings stay fixed so they are not tuned using
  evaluation labels.
- No schema, pipeline, or label-storage changes were needed: the existing
  `model_runs` table already recorded `n_estimators`, `random_state`,
  `training_row_count`, and `prediction_count`.

Data flow:

```text
dashboard number inputs
        │  (next run only)
        ▼
IsolationForestConfig + train_fraction
        │
        ▼
run_isolation_forest_pipeline()
        ├── reads stored telemetry only (never labels)
        ├── chronological split -> train -> held-out predictions
        └── insert_model_run() with metadata + predictions
```

### Tests and verification

Added `tests/test_model_run_controls.py` (3 tests) using Streamlit `AppTest`
and isolated `tmp_path` databases:

- default controls produce the previous behavior (100 trees, random state 42,
  auto settings, 80/20 split) and note the fixed settings in a caption;
- custom values (7 trees, random state 13, 0.60 split) are stored in run
  metadata and shown in the runs table, with the expected held-out prediction
  count and unchanged events/labels;
- changing controls after a run affects only the second run, leaving the first
  stored run unchanged.

Commands and results (2026-12-27):

```bash
.venv/bin/python -m pytest -q tests/test_model_run_controls.py tests/test_dashboard_ui.py tests/test_qa_reports.py
# 59 passed
.venv/bin/python -m pytest -q
# 573 passed
git diff --check
# clean
```

A copy smoke under `/tmp/opencode/m13-smoke` ran `AppTest` against a
5,000-event copy of the local database with 11 trees, random state 7, and a
0.75 split: the stored run recorded those settings with 3,750 training rows
and 1,250 predictions, kept `max_samples`/`contamination` at `auto`, and left
the copy's 5,000 events and labels intact.

No new dependencies were added; all controls use existing Streamlit
components. The local `data/sentinel_lens.db` was not modified (SHA-256 still
`5051af3abe4d5b415663a4a1a47225791ae7237c5fa9fef7dd9bfb1c875ff994`).

### Decisions and learned concepts

- Configuration limits belong at the UI boundary: the pipeline accepts general
  valid values, while the dashboard offers practical bounds for local runs.
  `max_samples` and `contamination` are intentionally not exposed because
  choosing them from evaluation results would introduce label-guided tuning.
- Passing an explicit config object keeps training reproducibility explicit and
  lets stored run metadata record exactly what was requested.
- Stored runs are append-only from the UI's perspective; changing controls
  affects only the next run, which also makes default-versus-custom behavior
  easy to compare later.
- `AppTest` can verify both the rendered control defaults and the actual
  database side effects, so UI wiring, pipeline integration, and label
  isolation are tested together.

Milestone 13 Task 13.1 was **committed and pushed to `origin/main`** on
2026-12-27 following explicit user approval, together with Milestones 10-12
and a plain-language README rewrite (`f8d7c22`).

## Milestone 13 Task 13.2: Model-run CLI (2026-12-27)

### Problem

The label-free pipeline was available through Python and the dashboard, but
there was no offline way to store a reproducible model run with explicit
configuration. Task 13.2 adds an offline interface by exposing the same
pipeline as `python -m src.models`. (Milestone 13 remains in progress until
Task 13.3 and the approval-gated publication of Task 13.2 are complete.)

### Approach

- Added `src/models/cli.py` with `build_parser()`, `_validate_configuration()`,
  `format_model_run_summary()`, and `main()`, plus `src/models/__main__.py` for
  `python -m src.models`.
- Flags mirror the dashboard bounds:
  - `--db` defaults to `DEFAULT_DATABASE_PATH` and must be an existing file
    (never created if missing);
  - `--run-id` is optional (default unique UTC `cli-<YYYYMMDDTHHMMSSffffffZ>`);
  - `--created-at` is optional for reproducible replays (UTC-normalized by the
    existing pipeline);
  - `--n-estimators`/`--trees` (1-500, default 100), `--random-state`
    (0-2^32-1, default 42), and `--train-fraction` (0.50-0.95, default 0.80).
- Rejected out-of-range or non-finite configuration values with exit code 2
  before opening the database, and required at least three stored telemetry
  events.
- Delegated to the existing `run_isolation_forest_pipeline()` with
  `IsolationForestConfig` and `train_fraction`; `max_samples` and
  `contamination` stay fixed at `auto` and evaluation labels are never read.
- Printed a stored-run summary: run ID, created-at, model type, requested
  settings, training split fraction, training rows, predictions, and predicted
  anomalies. Identical replay is idempotent; conflicting settings for an
  existing run ID fail.

Data flow:

```text
argparse flags
    │  (bounded trees/random-state/split-fraction, existing DB check)
    ▼
IsolationForestConfig + train_fraction
    │
    ▼
run_isolation_forest_pipeline()
    ├── reads stored telemetry only (never labels)
    └── stores immutable run + predictions -> printed summary
```

### Tests and verification

Added `tests/test_model_cli.py` (18 tests) covering custom run storage and
summary output, defaults and generated run IDs, label-free equivalence,
out-of-range configuration including `nan`/`inf`, the `--trees` alias,
missing-file/directory rejection, minimum event count, idempotent and
conflicting replays, invalid run ID/timestamp handling, and formatter
validation.

Commands and results (2026-12-27):

```bash
.venv/bin/python -m pytest -q tests/test_model_cli.py
# 18 passed
.venv/bin/python -m pytest -q
# 591 passed
git diff --check
# clean
```

CLI smoke on `/tmp/opencode/m13-cli-smoke/copy.db` (copy of the local
5,000-event database) stored `smoke-cli-1` with 12 trees, random state 9,
split fraction 0.70, `auto` guardrails, 3,500 training rows, 1,500
predictions, and 162 predicted anomalies; the copy retained 5,000 events and
5,000 labels. No new dependencies were added and the original
`data/sentinel_lens.db` SHA-256 stayed
`5051af3abe4d5b415663a4a1a47225791ae7237c5fa9fef7dd9bfb1c875ff994`.

### Decisions and learned concepts

- A CLI should validate bounds before touching SQLite so invalid invocations
  cannot accidentally create or mutate a database.
- Reusing the exact pipeline and `IsolationForestConfig` keeps dashboard and
  CLI behavior aligned; storing `training_row_count` and `prediction_count`
  already makes results comparable across interfaces.
- Deterministic `--run-id` plus `--created-at` enables reproducible replays;
  the storage layer's existing idempotent/conflict semantics prevent silently
  overwriting a stored run.
- Restricting configuration to trees, random state, and split fraction keeps
  label-tuned settings (`max_samples`, `contamination`) out of both interfaces.

Milestone 13 Task 13.2 changes are **uncommitted and unpushed** pending explicit
user approval. Milestone 13 remains in progress: Task 13.3 (reproducibility and
configuration parity) is planned and awaiting approval, and Task 13.2 still
needs owner approval for commit/push.

## Roadmap restoration and project-memory reconciliation (2026-12-27)

### Context and problem

Inspection of the repository on 2026-12-27 found a mismatch between the local
working tree and published GitHub state:

- Local `main` and `origin/main` were both `f8d7c22`
  (`f8d7c2285be1b6b1fdbc3ec14867d4d20ad3eb28`).
- An isolated `git archive` of published `f8d7c22` ran the full suite at
  **573 passed**, confirming Milestones 0–12 and Task 13.1 were published.
- The local working tree also held uncommitted Task 13.2 work
  (`src/models/cli.py`, `src/models/__main__.py`, `tests/test_model_cli.py`)
  and verified at **591 passed**.
- Project documents stopped at Milestone 13/M14 undefined, lacked the approved
  Task 13.3 and Milestones 14–19 planning baseline, had no master blueprint,
  and did not consistently distinguish published state from uncommitted local
  state or require explicit task-level approval and handover fields.

### Approach and architecture decisions

- Added `docs/SENTINELLENS_MASTER_BLUEPRINT.md` as the single authoritative
  roadmap and architecture document: product vision, architecture principles,
  target component map, data flow, full M0–M19 milestone/task breakdown with
  purpose/scope/dependencies/expected files/acceptance criteria/tests/smoke/
  privacy checks/Definition of Done, plus approval and Git handover protocols.
- Recorded the approved roadmap baseline without renumbering or removing
  completed milestones:
  - M13 adds Task 13.3 reproducibility/configuration parity.
  - M14 application registration and monitoring lifecycle (14.1–14.5).
  - M15 monitoring lifecycle and configuration (15.1–15.5).
  - M16 live monitoring dashboard (16.1–16.5).
  - M17 endpoint-specific baselines and anomaly intelligence (17.1–17.5).
  - M18 alerting and anomaly notifications (18.1–18.5).
  - M19 end-to-end integration and release readiness (19.1–19.5).
- Preserved the core boundaries in the blueprint and project memory: SQLite is
  canonical; CSV import/export remain supported; labels never enter model
  features, training, alerts, or LLM evidence; Isolation Forest/approved ML
  detect while Ollama explains only; privacy-safe telemetry only; additive
  versioned migrations preserve historical data; no silent ML/feature changes;
  M17 alternatives must be compared and architecturally approved first; M18
  must prevent duplicate alerts/flooding and external integrations require
  separate approval.
- Updated `AGENTS.md` with permanent approval-gated workflow
  (`INSPECT → PLAN → REQUEST APPROVAL → IMPLEMENT → TEST → FIX → VERIFY →
  DOCUMENT → REPORT → STOP`), task acceptance standard, Git safety, and
  documentation/handover requirements.
- Updated `PROJECT_STATUS.md` with an executive state section, full M0–M19
  roadmap summary, local-versus-published test baselines, accurate Git
  publication status, limitations, and the exact next task/entry point.
- Added the 18-field handover control panel to `docs/SESSION_HANDOVER.md` with
  exact date/time, branch, local HEAD, published origin/main hash, dirty-tree
  status, committed/pushed status, changed files, next task, entry point, and
  pending-approval state.
- Updated `README.md` to describe the published release versus local
  uncommitted Task 13.2, link the master blueprint, separate available from
  planned features, and state the correct published (`573 passed`) and local
  (`591 passed`) test expectations.

### Why no implementation changes

This work was documentation-only. Task 13.2 was not implemented, edited,
committed, or pushed during this task; it already existed as uncommitted work
from the prior session. No application code, dependencies, schema, or database
was changed, and nothing was committed or pushed.

### Verification

- Published `f8d7c22` archive full suite: **573 passed** (2026-12-27).
- Local working-tree full suite: **591 passed** (2026-12-27); re-verified
  during documentation reconciliation.
- Remote `refs/heads/main` matched local HEAD `f8d7c22`; remote copies of the
  five committed project-memory files matched local committed hashes.
- Original `data/sentinel_lens.db` SHA-256 remained
  `5051af3abe4d5b415663a4a1a47225791ae7237c5fa9fef7dd9bfb1c875ff994`.
- Documentation-link/content checks and `git diff --check` run for this
  documentation-only task; results recorded in the final report.

### Limitations and unresolved work

- Task 13.2 and this documentation reconciliation are uncommitted and
  unpushed; published `origin/main` still reports Task 13.2 pending at
  `f8d7c22` and its published suite remains 573 tests.
- Task 13.3 and Milestones 14–19 are planning-only; none are implemented.
- Owner approval is required before committing/pushing Task 13.2 and the
  documentation changes, and separately before starting Task 13.3.
- Synthetic data remains a limitation: anomalies are practice scenarios, not
  production defects, and the dashboard has no authentication.

## Milestone 13 Task 13.3: Reproducibility and configuration parity (2026-12-27)

### Problem

Tasks 13.1 (dashboard controls) and 13.2 (CLI) both claimed to run the same
label-free pipeline with the same bounds, but nothing proved cross-interface
parity: that both entry points pass identical `IsolationForestConfig` and
`train_fraction` (with `max_samples`/`contamination` fixed at `auto`), that
identical data/configuration/run ID/`created_at` reproduce identical stored
runs, or that changing configuration never alters previously stored runs.

### Approach

- Inspected `src/models/pipeline.py`, `src/models/cli.py`,
  `src/dashboard/ui.py`, `src/models/isolation_forest.py`, and
  `src/data/storage.py`. Both interfaces already delegated to the identical
  `run_isolation_forest_pipeline` function with equivalent validated bounds, so
  no production gap existed and no production code was changed.
- Added `tests/test_model_run_parity.py` (3 tests):
  1. Module-identity checks plus captured pipeline calls from Streamlit
     `AppTest` and CLI `main` prove identical config/`train_fraction`/`auto`
     guardrails.
  2. A dashboard run on a label-bearing database replayed through the CLI on a
     label-free copy (same run ID/`created_at`/config) produces byte-for-byte
     identical raw `model_runs` and `model_predictions` rows; replay is
     idempotent with identical printed summary.
  3. CLI then dashboard configuration changes create only new runs; raw rows
     for earlier runs and all labels remain unchanged, and the dashboard table
     shows all three runs with their own configurations.
- Documented the model-run comparison workflow in the master blueprint
  (Task 13.3): compare `get_model_run`/`fetch_model_predictions` fields,
  reproduce deterministically with fixed `--run-id`/`--created-at`, and smoke
  only on `/tmp/opencode` copies.

### Tests and verification

```bash
.venv/bin/python -m pytest -q tests/test_model_run_parity.py \
  tests/test_model_cli.py tests/test_model_run_controls.py \
  tests/test_model_pipeline.py
# 39 passed
.venv/bin/python -m pytest -q
# 594 passed
```

CLI smoke on `/tmp/opencode/m133-smoke/copy.db` executed the identical
`smoke-parity-1` run twice (12 trees, random state 9, split 0.70): identical
summaries (3,500 training rows, 1,500 predictions, 162 predicted anomalies),
exactly one stored run, copy retained 5,000 events/labels. Original
`data/sentinel_lens.db` SHA-256 remained
`5051af3abe4d5b415663a4a1a47225791ae7237c5fa9fef7dd9bfb1c875ff994`.

### Decisions and learned concepts

- Parity is a property of the shared pipeline plus identical call-site
  arguments; asserting function identity and capturing both call sites catches
  drift that per-interface tests cannot.
- Byte-for-byte raw-row comparison (including float anomaly scores) is a
  stronger reproducibility check than comparing displayed counts, and it works
  because training uses `n_jobs=1` with an explicit random state.
- Stored-run immutability is enforced by storage semantics (idempotent
  identical replay, conflicting replay rejected); configuration controls are
  therefore safe to change — they only describe the next run.
- Label-free equivalence across interfaces reconfirms that labels never enter
  training, prediction, or stored model outputs.

### Limitations and unresolved work

- Task 13.3 changes were subsequently committed and pushed to `main` on
  2026-12-27 following explicit owner approval, together with Task 13.2 and
  the documentation reconciliation.
- Determinism is verified for identical data/configuration/environment;
  cross-version scikit-learn reproducibility is not claimed.
- Next unstarted task is Milestone 14 Task 14.1, awaiting explicit approval.

### Publication (2026-12-27)

Following explicit project-owner approval, Tasks 13.2 and 13.3, the parity
tests, and the 2026-12-27 documentation reconciliation (master blueprint and
project-memory updates) were committed and pushed to `main` (`origin/main`).
Verified before commit: focused **39 passed**, full suite **594 passed**,
`git diff --check` clean, and original `data/sentinel_lens.db` SHA-256
unchanged. `README.md` and `docs/SESSION_HANDOVER.md` were updated to record
this published/done status; see `git log -1` for the exact publishing commit
hash.
