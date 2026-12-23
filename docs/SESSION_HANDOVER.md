# SentinelLens Session Handover

Last working date: 2026-12-23

## Current stopping point

- Milestone 0, Milestone 1, Milestone 2 Tasks 2.1-2.3, and Milestone 3 Tasks
  3.1-3.3 are implemented and verified.
  - **Task 2.1 — read-only dashboard query layer and tests — complete.**
  - **Task 2.2 — stream-based CSV upload validation/import adapter — complete.**
  - **Task 2.3 — Streamlit dependency and dashboard UI shell — complete.**
  - **Task 3.1 — ML architecture and feature engineering — complete.**
  - **Task 3.2 — Isolation Forest implementation and training — complete.**
  - **Task 3.3 — prediction and anomaly score generation — complete.**
- Milestones 4-9 remain planned only and not implemented. Milestone 3 is in
  progress: feature preparation, in-memory training, and prediction/scoring are
  complete, while artifact/metadata persistence and dashboard integration
  (Tasks 3.4-3.5) have not started.
- All prior uncommitted Milestone 2 work, the upload-message follow-up, the
  roadmap documentation update, and the Task 3.1-3.3 changes were committed and
  pushed to `origin/main` after Task 3.3 verification, as explicitly approved
  by the project owner. Inspect `git log -1` and `git status` for current state.
- A follow-up improved user-facing CSV upload validation messages without
  changing ingestion, importer, or database behavior.
- **Next task:** Milestone 3, Task 3.4, awaiting explicit user approval. Do not
  implement artifact/metadata persistence, database/model-output storage,
  dashboard integration, evaluation, or any later milestone until approved.

## Milestone 3, Task 3.3: Prediction and anomaly score generation (2026-12-23)

- Approved Task 3.3 implementation and verification.
- Added to `src/models/isolation_forest.py` and exported via
  `src/models/__init__.py`:
  - `PredictionResult` immutable dataclass with parallel tuples `event_ids`,
    `predicted_anomalies`, and `anomaly_scores`; validates matching lengths,
    unique non-empty event IDs, boolean predictions, and finite numeric scores.
  - `predict_isolation_forest(model, matrix)` accepts a
    `TrainedIsolationForest` and validated `FeatureMatrix`, preserves event-ID
    order/mapping, maps scikit-learn `-1` outlier predictions to `True`, and
    negates `score_samples` so higher `anomaly_scores` mean more anomalous.
  - Empty matrices return an empty `PredictionResult`; wrong types raise
    `TypeError`; feature-schema mismatch is rejected defensively.
  - Evaluation labels are never accepted, read, or exposed. No evaluation
    metrics, model persistence, database writes, or dashboard changes were
    added.
- Added `tests/test_anomaly_predictions.py` with 16 tests covering alignment,
  score convention, reproducibility, empty input, row reordering/traceability,
  type validation, label independence, generated-telemetry integration, and
  direct result hardening.
- Focused Task 3.3 result: **16 passed**; combined
  feature/splitting/training/prediction focused run: **125 passed**; full
  suite: **228 passed**.
- Local database smoke test without reading labels:
  - 1,000 held-out rows predicted; event-ID alignment `True`.
  - 83 model-predicted anomalies; score range `(0.353420, 0.685657)`.
  - `labels_accessed=no`; no model quality metric was calculated.

## Milestone 3, Task 3.2: Isolation Forest implementation and training (2026-12-23)

- Inspected the live repository, verified Task 3.1, confirmed the 138-test
  baseline, dependencies, database schema/counts, and Git state before editing.
- Dependency change:
  - Added `scikit-learn>=1.8,<2.0` to `requirements.txt`.
  - Installed scikit-learn 1.10.0 into `.venv` via
    `.venv/bin/python -m pip install -r requirements.txt`; this also installed
    scipy 1.18.1, joblib 1.6.0, threadpoolctl 3.8.0, and cloudpickle 3.1.3;
    numpy 2.5.5 was already present.
- Hardened `src/features/engineering.py`:
  - `FeatureMatrix.__post_init__` now rejects non-string/blank/duplicate event
    IDs and enforces all feature domain rules (positive response time,
    non-negative integer-valued counts, percentages 0-100, finite numbers) even
    when a matrix is constructed directly.
  - Raw feature validation also handles integer overflow cleanly.
- Added `src/features/splitting.py`:
  - `split_feature_matrix(matrix, train_fraction=0.8)` performs a deterministic
    chronological split of the first `int(row_count * train_fraction)` rows into
    training data and the remaining rows into evaluation data.
  - Preserves feature order and event-ID mapping, keeps partitions disjoint and
    complete, rejects invalid fractions/insufficient rows, and never accesses
    evaluation labels.
- Added `src/models/isolation_forest.py`:
  - `IsolationForestConfig` validates `n_estimators >= 1`,
    `max_samples` (`"auto"`, positive int, or float in `(0, 1]`),
    `contamination` (`"auto"` or float in `(0, 0.5]`), and `random_state`
    (integer in `[0, 2**32 - 1]`). Defaults: `n_estimators=100`,
    `max_samples="auto"`, `contamination="auto"`, `random_state=42`.
  - `TrainedIsolationForest` immutably wraps the fitted scikit-learn estimator,
    fixed feature names, config, and training row count; construction requires
    a fitted `IsolationForest`.
  - `train_isolation_forest(matrix, config=None)` accepts only a validated
    `FeatureMatrix`, rejects fewer than 2 rows and integer `max_samples` larger
    than the training row count, fits with `n_jobs=1`, and returns the wrapper.
  - No evaluation labels are accepted or loaded; no predictions, anomaly score
    API, persistence, database changes, or dashboard integration were added.
- Updated `src/features/__init__.py` and `src/models/__init__.py` exports.
- Added/updated tests:
  - `tests/test_feature_engineering.py`: added 18 constructor-hardening tests
    (53 total).
  - `tests/test_feature_splitting.py`: 16 tests for chronological splitting,
    mapping preservation, determinism, validation, and immutability.
  - `tests/test_isolation_forest.py`: 40 tests for config validation, fitting,
    metadata, auto/explicit `max_samples`, invalid data, reproducibility,
    label independence, immutability, and wrapper validation.
  - Task 3.2 added 74 tests; focused three-file result: **109 passed**; full
    suite: **212 passed**.
- Smoke test on local `data/sentinel_lens.db` without reading labels:
  - 5,000 events -> 5,000 feature rows, 5 features.
  - Chronological split: 4,000 training rows, 1,000 held-out evaluation rows.
  - Fitted 100 trees with 5 input features, resolved `max_samples_=256`, and
    `offset_=-0.5` under `contamination="auto"`.
  - No accuracy/precision/recall or other evaluation metrics were calculated.

## Milestone 3, Task 3.1: ML architecture and feature engineering (2026-12-23)

- Inspected `AGENTS.md`, `PROJECT_STATUS.md`, `docs/SESSION_HANDOVER.md`,
  `docs/learning_journal.md`, `README.md`, `src/data/ingestion.py`,
  `src/data/storage.py`, `src/dashboard/queries.py`, `src/data/generate.py`,
  existing CSV headers, tests, `requirements.txt`, and Git state before
  editing.
- Confirmed the existing uncommitted Milestone 2 work was preserved.
- Added `src/features/engineering.py` (standard library only; no new
  dependencies):
  - `APPROVED_FEATURE_COLUMNS` fixes the feature order as
    `response_time_ms`, `error_count`, `request_volume`,
    `cpu_utilization_pct`, `memory_utilization_pct`.
  - `prepare_feature_matrix()` accepts existing `TelemetryEvent` records or
    mapping records with the same fields and returns an immutable
    `FeatureMatrix`.
  - `FeatureMatrix.feature_names` holds the fixed feature column order,
    `FeatureMatrix.rows` holds immutable tuples of float feature values, and
    `FeatureMatrix.event_ids` separately preserves the row-to-event mapping.
  - `FeatureIssue` and `FeaturePreparationError` collect all invalid records
    with record index, event ID when available, field, and message; no partial
    matrix is returned when validation fails.
  - Validation rejects missing fields, non-numeric values, booleans or
    non-integers for integer counts, NaN/infinite values, invalid domain
    ranges, blank/invalid event IDs, and duplicate event IDs.
  - Empty input returns an empty matrix with the fixed feature names; source
    records are not mutated and input row order is preserved.
- Exported the feature-engineering API from `src/features/__init__.py`.
- Added `tests/test_feature_engineering.py` with 35 focused test cases covering
  feature selection/order, label exclusion, event-ID mapping, generated
  telemetry records, empty input, missing/non-numeric/non-finite/domain-invalid
  values, invalid/duplicate event IDs, aggregated issue reporting, input
  immutability, and reproducibility.
- No scaling or transformation was applied: Isolation Forest is tree-based and
  scale-insensitive, and future preprocessing must be fit only on training data
  to prevent leakage.
- No Isolation Forest model was trained or implemented; no endpoint, HTTP
  method, status-code, or test-run fields were added. Endpoint-specific
  baselines require a later reviewed schema migration (Milestone 7).
- Verified against the local SQLite database: 5,000 telemetry events produced a
  5,000-row, 5-feature matrix with matching event IDs and no evaluation-label
  fields.

## What was completed in this session (Task 2.3)

- Inspected `AGENTS.md`, `PROJECT_STATUS.md`, `docs/SESSION_HANDOVER.md`,
  `docs/learning_journal.md`, `README.md`, `app.py`,
  `src/dashboard/queries.py`, `src/data/storage.py`, `src/data/importer.py`,
  `src/data/ingestion.py`, relevant tests, and Git status before editing.
- Confirmed earlier uncommitted Task 2.1 and Task 2.2 work was intact.
- Dependency change:
  - Updated `requirements.txt` to:
    - `pytest>=8.0`
    - `streamlit>=1.69,<2.0`
  - Installed dependencies into `.venv`; Streamlit 1.69.0 is installed.
- Implemented `app.py` as a thin Streamlit entry point calling
  `src/dashboard/ui.py:render_dashboard()`.
- Added `src/dashboard/ui.py`:
  - Only dashboard module that imports Streamlit; all reads go through
    `src/dashboard/queries.py`, and uploads use `import_csv_streams()`.
  - Overview metrics: total telemetry events, average response time (ms),
    total error count, events with errors, evaluation label count, and
    evaluation anomaly count. Telemetry and evaluation metrics are in separate
    sections.
  - Telemetry explorer: readable telemetry-only table with event-ID substring
    filtering, UTC start/end date filtering, error status (all/with/without),
    minimum/maximum response-time bounds, rows-per-page selector, and page
    selector using existing `Pagination`/`query_telemetry_events()` helpers.
  - CSV upload: separate telemetry and evaluation-label `file_uploader`
    widgets, import button, in-memory stream import, visible imported,
    duplicate-skipped, and invalid-row counts, validation error display
    without crashing, orphan-label warnings, issue details in an expander, and
    `st.rerun()` refresh after successful import.
  - Testable UI helpers: `build_dashboard_filters()`, `telemetry_event_row()`,
    `format_average_response_time()`, `format_row_issue()`,
    `build_upload_report()`, and `UploadReport`.
- Added `tests/test_dashboard_ui.py` with 13 focused tests:
  - helper filter mapping/validation, telemetry-only row columns, row/issue
    formatting, upload report counts and label/telemetry separation.
  - AppTest coverage for empty database, populated dataset metrics/table,
    pagination and page size, event-ID/error/response-time filters, invalid
    filter errors, date-range filtering, separate telemetry/label uploads,
    repeated idempotent upload, invalid upload messages, no partial import when
    one of two uploads is invalid, orphan-label warning, and real `app.py`
    startup.
- Verified the real `app.py` entry point via `AppTest` against the existing
  local 5,000-event SQLite database:
  - 5,000 telemetry events, average response time 199.37 ms, 8,327 total
    errors, 3,892 events with errors, 5,000 evaluation labels, 250 evaluation
    anomalies.
  - Table showed 50 rows, page 1 of 100, with telemetry columns only.
- Verified a headless Streamlit server start successfully on a local port.
- Did not modify `src/data/generate.py`, canonical schema, `src/data/storage.py`,
  `src/data/ingestion.py`, or `src/data/importer.py`.

## Follow-up: user-facing CSV upload validation messages

- Kept ingestion/importer validation unchanged; only upload error presentation
  in `src/dashboard/ui.py` and tests changed.
- Added `UploadErrorPresentation`, `format_expected_columns()`, and
  `build_upload_error_presentation()`.
- If a telemetry CSV is selected in the Evaluation-label CSV uploader or a
  labels CSV is selected in the Telemetry CSV uploader, the UI now explains the
  likely swap, which file belongs in which uploader, and shows concise expected
  columns for both file types.
- Genuine missing-column, unexpected-column, and empty-file schema errors still
  show the original validation message plus the expected columns for that
  uploader.
- Invalid UTF-8 and malformed CSV errors continue to show the original
  validation message.
- The original exception type and message are preserved in a
  "Technical details" expander; validation still runs in the importer and is
  never bypassed.
- Added 6 focused tests in `tests/test_dashboard_ui.py`; full suite now
  **103 passed** (`tests/test_dashboard_ui.py`: **19 passed**).

## Roadmap update: Milestones 3-9 (2026-12-23)

- Documentation-only update; no application code, tests, dependencies, database
  schema, or milestone implementation was changed.
- Updated `PROJECT_STATUS.md`, `README.md`, and `AGENTS.md` with the expanded
  roadmap:
  - **Milestone 3 — ML Anomaly Detection:** Isolation Forest pipeline,
    validated numeric feature selection, preprocessing/training, predictions
    and scores, model outputs stored separately, and training/prediction/
    invalid-input/reproducibility tests.
  - **Milestone 4 — ML Evaluation:** ground-truth evaluation, precision, recall,
    F1-score, confusion matrix, false positive/negative reporting,
    leakage prevention, and dashboard evaluation reporting.
  - **Milestone 5 — Ollama AI Explanations:** local Ollama inference grounded in
    actual telemetry and ML results; LLM never generates or overrides
    predictions; evidence-grounded summaries/recommendations; graceful
    unavailable-model handling.
  - **Milestone 6 — Local Demo Web Application:** local login-based synthetic
    demo app with login, dashboard, profile, and search workflows; request
    instrumentation; independent from the SentinelLens dashboard UI.
  - **Milestone 7 — Automatic Telemetry Collection:** collector for the demo
    app covering timestamps, endpoint, HTTP method, status, duration, errors,
    and request volume where available; practical resource metrics; reviewed
    schema migration before endpoint/method/status/test-run fields; preserve CSV
    compatibility and historical data; no passwords, tokens, cookies, or
    personal data.
  - **Milestone 8 — Playwright QA Integration:** Python Playwright integration,
    unique test-run IDs, telemetry/test-result correlation, individual and
    suite-level reporting, cross-run telemetry comparison, and unusual
    performance/operational pattern identification.
  - **Milestone 9 — QA Intelligence and Reporting:** test-run-specific reports,
    performance trends and anomaly summaries, normal vs abnormal run
    comparisons, evidence-based Ollama explanations, and downloadable reports.
- Recorded permanent architecture principles in project documentation and
  `AGENTS.md`: SQLite remains canonical; CSV import/export remains supported;
  ground-truth labels never enter model features; ML detects and Ollama
  explains; local inference is preferred; incremental tested milestones and
  backward compatibility; synthetic data and the user's local demo app or
  explicitly authorized environments only.
- Added architectural decisions to `docs/learning_journal.md`.
- Baseline discrepancy noted: the roadmap request cited 97 tests, which was the
  Task 2.3 baseline before the upload-message follow-up. The verified current
  suite is **103 passed**; docs and README now consistently record 103 while
  preserving the 97-test history.
- Updated handover next-task guidance to identify **Milestone 3 — ML Anomaly
  Detection** as next, pending explicit user approval.

## Task 2.1 and Task 2.2 recap (previous approved work, still uncommitted)

- Task 2.1: `src/data/storage.py` adds `TelemetryOverview`,
  `fetch_overview()`, `query_events()`, and `query_labels()`;
  `src/dashboard/queries.py` provides `TelemetryFilters`,
  `build_telemetry_filters()`, `Pagination`, `Page`, `get_overview()`,
  `query_telemetry_events()`, and `query_evaluation_labels()`.
- Task 2.2: `src/data/ingestion.py` adds in-memory stream readers and
  `CsvImportError`/`CsvSchemaError`/`CsvEncodingError`; `src/data/importer.py`
  adds `import_csv_streams()`, `import_telemetry_stream()`, and
  `import_labels_stream()`. Both streams are validated before writes, and
  labels remain separate from telemetry.
- Approved Option A retains the existing telemetry schema; endpoint, HTTP
  method, and status code remain deferred future enhancements.

## Files created or modified in this session (Task 2.3)

Modified:
- `requirements.txt` (added Streamlit constraint)
- `app.py` (implemented Streamlit entry point)
- `README.md` (dashboard dependency, launch instructions, capabilities,
  limitations, test count, roadmap)
- `PROJECT_STATUS.md`
- `docs/SESSION_HANDOVER.md`
- `docs/learning_journal.md`
- `AGENTS.md` (current technology choices, Milestone 2 status, test baseline)

Created:
- `src/dashboard/ui.py`
- `tests/test_dashboard_ui.py`

Earlier uncommitted Task 2.1 and Task 2.2 files still present:
- Created: `src/dashboard/__init__.py`, `src/dashboard/queries.py`,
  `tests/test_dashboard_queries.py`, `tests/test_stream_upload.py`
- Modified: `src/data/storage.py`, `src/data/ingestion.py`,
  `src/data/importer.py`, `tests/test_storage.py`

Not modified:
- `src/data/generate.py`, canonical telemetry schema
- `src/data/storage.py`, `src/data/ingestion.py`, `src/data/importer.py`
- No anomaly detection, evaluation, or Ollama code added.

## Commands executed

```bash
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest -q tests/test_dashboard_ui.py
.venv/bin/python -m pytest -q
.venv/bin/streamlit run app.py --server.headless true --server.port 8765
git status --short
git diff --check
```

Also ran an `AppTest.from_file("app.py")` verification snippet against the
default local database to confirm the 5,000-event dataset renders.

Task 3.2 commands:

```bash
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest -q tests/test_feature_engineering.py tests/test_feature_splitting.py tests/test_isolation_forest.py
.venv/bin/python -m pytest -q
git diff --check
git status --short
```

Also ran a local SQLite training smoke snippet that loaded telemetry events,
prepared the feature matrix, split 4,000/1,000 chronologically, trained the
Isolation Forest, and printed training metadata without reading labels.

Task 3.3 commands:

```bash
.venv/bin/python -m pytest -q tests/test_anomaly_predictions.py tests/test_isolation_forest.py tests/test_feature_splitting.py tests/test_feature_engineering.py
.venv/bin/python -m pytest -q
git diff --check
git status --short
```

Also ran a local SQLite prediction smoke snippet on the 1,000 held-out rows,
confirming event-ID alignment and finite scores without reading labels.

## Tests executed and results

- Baseline before Task 3.1: **103 passed** (Task 2.3/upload-message follow-up;
  the earlier roadmap request cited 97 as the pre-follow-up baseline)
- Task 3.1 focused tests:
  `.venv/bin/python -m pytest -q tests/test_feature_engineering.py`
  — **35 passed** (before Task 3.2 hardening tests)
- Baseline before Task 3.2: **138 passed**
- Task 3.2 focused tests:
  `.venv/bin/python -m pytest -q tests/test_feature_engineering.py tests/test_feature_splitting.py tests/test_isolation_forest.py`
  — **109 passed** (Task 3.2 added 74 new tests)
- Baseline before Task 3.3: **212 passed**
- Task 3.3 focused tests:
  `.venv/bin/python -m pytest -q tests/test_anomaly_predictions.py`
  — **16 passed**; combined feature/training/prediction focused run:
  **125 passed**
- Full suite: `.venv/bin/python -m pytest -q`
  — **228 passed**
- Breakdown:
  - generator: 16
  - ingestion/validation: 10
  - SQLite storage: 18
  - importer integration: 2
  - dashboard query helpers: 23
  - stream upload/import adapter: 15
  - dashboard UI: 19
  - feature engineering/hardening: 53
  - feature splitting: 16
  - Isolation Forest training: 40
  - anomaly predictions/scores: 16

## Database status

- Local database `data/sentinel_lens.db` (ignored by Git) remains unchanged:
  - 5,000 telemetry events
  - 5,000 evaluation labels
  - 250 injected anomaly labels
- Dashboard UI tests use isolated temporary SQLite databases under pytest
  `tmp_path`; no test data was imported into the project database.
- The real `app.py` verification only read the existing project database.

## Git commit and push status

- Repository: <https://github.com/Stephenpaps/SentinelLens>
- Visibility: Public
- Current branch: `main`, tracking `origin/main`
- HEAD: `683bb09` (`Document GitHub publication and update project memory`)
- Remote `origin/main`: `683bb09`
- Working tree before the Task 3.3 completion commit contained Milestone 2 Tasks
  2.1-2.3, upload-message follow-up, roadmap documentation, and Milestone 3
  Tasks 3.1-3.3:
  - modified `AGENTS.md`, `README.md`, `PROJECT_STATUS.md`,
    `docs/SESSION_HANDOVER.md`, `docs/learning_journal.md`, `app.py`,
    `requirements.txt`, `src/data/ingestion.py`, `src/data/importer.py`,
    `src/data/storage.py`, `src/features/__init__.py`,
    `src/models/__init__.py`, `src/models/isolation_forest.py`,
    `tests/test_storage.py`
  - untracked `src/dashboard/`, `src/features/engineering.py`,
    `src/features/splitting.py`, `src/models/isolation_forest.py`,
    `tests/test_dashboard_queries.py`, `tests/test_dashboard_ui.py`,
    `tests/test_feature_engineering.py`, `tests/test_feature_splitting.py`,
    `tests/test_isolation_forest.py`, `tests/test_anomaly_predictions.py`,
    `tests/test_stream_upload.py`
- Following Task 3.3 verification, all pending changes were committed and pushed
  to `origin/main` as explicitly approved by the project owner.
- Inspect `git log -1` and `git status` for the current commit hash and clean
  working-tree confirmation. Never force-push or rewrite published history.

## Errors and unresolved issues

- No test or implementation failures remain after Task 3.3.
- Baseline history: the roadmap request cited 97 tests (before the
  upload-message follow-up), verification confirmed 103, Task 3.1 added 35 for
  138, Task 3.2 added 74 for 212, and Task 3.3 added 16 for a current total of
  228. Documentation records the verified current count and earlier baselines.
- During Task 2.3 a cleanup edit briefly removed `LABEL_COLUMNS`, which is used
  by the upload help text; it was restored and the full suite re-run.
- Endpoint, HTTP method, and status-code features remain intentionally deferred
  under approved Option A; Milestone 7 requires a reviewed schema migration
  before such fields (and endpoint-specific ML baselines) are introduced.
- Known dashboard limitations: local-only with no authentication, no time-series
  charts, no browsable evaluation-label table (labels appear as separate counts
  and upload results/issues).
- Current ML limitations: Tasks 3.1-3.3 provide feature preparation, training,
  and event-aligned predictions/scores, but there is no model artifact or
  metadata persistence, no model-output database storage, no dashboard
  integration, and no evaluation metrics yet. `contamination="auto"` has not
  been tuned and must not be tuned using evaluation labels. The chronological
  split relies on the input matrix preserving timestamp/event-ID order from the
  database query.
- Ollama, demo app, Playwright, and report features do not exist yet.

## Exact next task

Milestone 3, **Task 3.4 — Model artifact and metadata management** is next and
awaits explicit user approval. Do not implement artifact/metadata persistence,
database/model-output storage, dashboard integration, evaluation, or any later
milestone until approved.

## Next OpenCode action

If the user provides Task 3.4 instructions and approves starting it:
1. Read `AGENTS.md`, `PROJECT_STATUS.md`, `docs/SESSION_HANDOVER.md`, and
   `docs/learning_journal.md`; check Git status before editing.
2. Reuse `TrainedIsolationForest`, `IsolationForestConfig`, and
   `PredictionResult` rather than duplicating model or prediction logic.
3. Persist model artifacts/metadata with enough information to restore feature
   order, configuration, seed, and training provenance; keep model outputs
   separate from telemetry events and evaluation labels.
4. Do not read or tune on evaluation labels; do not add dashboard integration
   or evaluation metrics in Task 3.4.
5. Follow the approved task scope, explain artifact format/versioning and
   compatibility, add focused tests, run the full suite, update persistent
   memory, and show results before any commit/push decision.

## Decisions that must not change without asking the user

- The approved model feature set is the five observable numeric telemetry
  measurements in `APPROVED_FEATURE_COLUMNS`; `event_id` is retained only as a
  separate row mapping, and `timestamp`, `is_anomaly`, and `anomaly_type` are
  not feature inputs.
- Feature preparation validates strictly and reports all issues; do not
  silently skip or coerce invalid records. Do not mutate source telemetry
  records.
- `FeatureMatrix` itself enforces feature order, unique non-empty event IDs,
  finite numeric values, and feature domain rules; do not bypass it in ML code.
- Training consumes validated `FeatureMatrix` objects and never loads
  evaluation labels. Use the deterministic chronological split helper for
  train/evaluation separation.
- Isolation Forest defaults are `n_estimators=100`, `max_samples="auto"`,
  `contamination="auto"`, `random_state=42`, with `n_jobs=1`; do not tune them
  using evaluation labels. Any change requires documented justification.
- Prediction consumes a `TrainedIsolationForest` and `FeatureMatrix` and returns
  `PredictionResult` with parallel `event_ids`, `predicted_anomalies`, and
  `anomaly_scores`. `predicted_anomalies` map scikit-learn `-1` to `True`;
  `anomaly_scores` are negated `score_samples` so higher means more anomalous.
  Empty input returns an empty result; labels are never accepted.
- Do not apply scaling or transformations without justification; any future
  preprocessing must be fit only on training data to prevent leakage.
- Model outputs must remain separate from telemetry events and evaluation
  labels. Artifact/metadata persistence belongs to Task 3.4; database/dashboard
  integration belongs to Task 3.5; evaluation metrics belong to Milestone 4.
- The approved scikit-learn dependency is `scikit-learn>=1.8,<2.0`; do not add
  further dependencies without explanation and approval.
- Endpoint-specific baselines and endpoint/method/status/test-run fields
  require a later reviewed schema migration; do not add them ad hoc.
- SQLite remains the canonical database; CSV import/export remains supported.
- Preserve backward compatibility wherever possible; Milestone 7 requires a
  reviewed database schema migration before adding endpoint, method, status, and
  test-run fields.
- Keep `src/data/generate.py` and the canonical telemetry schema unchanged
  unless explicitly approved.
- Retain existing path-based ingestion/importer APIs and CLI behavior.
- Use shared parsing/import helpers for streams rather than duplicating
  validation logic; no temporary-file upload workarounds.
- Keep UI code layered over `src/dashboard/queries.py` and the stream importer;
  do not duplicate SQL in `app.py`.
- Keep telemetry features and evaluation labels strictly separated; labels are
  evaluation-only, never telemetry records or model inputs, and are never
  exposed as telemetry columns.
- Preserve duplicate-safe, idempotent imports and orphan-label handling.
- Use only synthetic data and the user's own local demo application or
  explicitly authorized environments; no production systems or real user data.
- ML is responsible for detection; Ollama is responsible for explanation only,
  must use local inference, be grounded in supplied data/ML results, and never
  generate or override predictions. Explanations are never verified facts.
- Do not commit or push automatically; never force-push or rewrite history.
  (The project owner explicitly approved commit and push for the Task 3.3
  completion point.)
