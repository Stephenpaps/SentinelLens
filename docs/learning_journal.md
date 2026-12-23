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
