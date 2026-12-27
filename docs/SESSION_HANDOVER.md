# SentinelLens Session Handover

Last updated: 2026-12-27 08:41 UTC

**Roadmap authority:** `docs/SENTINELLENS_MASTER_BLUEPRINT.md` (M0–M19,
acceptance criteria, approval and handover protocols). This handover records
the actual local and published state.

## Handover control panel (required 18 fields)

| # | Field | Current value |
|---|---|---|
| 1 | Project name | SentinelLens |
| 2 | Last updated | 2026-12-27 08:41 UTC |
| 3 | Current milestone | Milestone 14 — Application Registration and Monitoring Lifecycle (next; Task 14.1 not started). Milestone 13 complete and published. |
| 4 | Last fully completed task | Task 13.3 — Reproducibility and configuration parity (complete, committed/pushed 2026-12-27). Task 13.2 — Model-run CLI also complete and published. |
| 5 | Current task status | Tasks 13.2/13.3 and documentation reconciliation committed/pushed 2026-12-27 following explicit owner approval. Task 14.1 not started; awaiting owner approval. |
| 6 | Last verified full-suite test result | **594 passed** (2026-12-27), published on `origin/main`. Previous baseline `f8d7c22`: 573 passed. |
| 7 | Last successful integration/smoke-test | Task 13.3 CLI copy smoke on `/tmp/opencode/m133-smoke/copy.db`: identical `smoke-parity-1` CLI run (12 trees, random state 9, split 0.70) executed twice with identical summaries (3,500 training rows, 1,500 predictions, 162 predicted anomalies) and exactly one stored run; copy retained 5,000 events/labels; original `data/sentinel_lens.db` SHA-256 unchanged. Focused parity/CLI/controls/pipeline run: 39 passed. |
| 8 | Files changed in latest task | Task 13.3: new `tests/test_model_run_parity.py` (3 tests); no production code changed; docs updated (`docs/SENTINELLENS_MASTER_BLUEPRINT.md`, `AGENTS.md`, `PROJECT_STATUS.md`, `README.md`, `docs/SESSION_HANDOVER.md`, `docs/learning_journal.md`). Also published in the same change set: Task 13.2 files and documentation reconciliation. |
| 9 | Known issues / unresolved work | Milestone 13 is published; Milestones 14–19 are not implemented and Task 14.1 awaits explicit owner approval; see Known issues below for existing limitations. |
| 10 | Current branch | `main` (tracks `origin/main`) |
| 11 | Current HEAD commit | `52c24d6` (`52c24d6b820a5024a557a1f3776bcc00fab20c3c`, "Add model-run CLI, parity tests, and M0-M19 master blueprint"), followed by this docs-only handover update (see `git log -1`) |
| 12 | Latest published `origin/main` | `52c24d6` published Tasks 13.2/13.3 on 2026-12-27; `origin/main` then advanced by this docs-only handover commit (verify with `git ls-remote origin refs/heads/main`). Previous baseline was `f8d7c22` |
| 13 | Working tree clean? | Clean after this commit/push (verify with `git status --short`) |
| 14 | Latest work committed? | **Yes** — Tasks 13.2/13.3 and documentation reconciliation committed 2026-12-27 following explicit owner approval |
| 15 | Latest work pushed? | **Yes** — pushed to `origin/main` 2026-12-27 following explicit owner approval (verify with `git ls-remote`) |
| 16 | Exact next task | Milestone 14 Task 14.1 — Application identity and registration (next unstarted development task; awaiting explicit owner approval). |
| 17 | Exact command/entry point to begin | Read Task 14.1 in `docs/SENTINELLENS_MASTER_BLUEPRINT.md`; inspect `src/data/storage.py`, `src/data/ingestion.py`, and existing test/database conventions. Baseline: `.venv/bin/python -m pytest -q`. Prepare a plan and wait for approval before editing. |
| 18 | Awaiting owner approval? | **Yes** — Task 14.1 requires explicit approval before starting. (Commit/push of Tasks 13.2/13.3 was approved and completed 2026-12-27.) |

## Current stopping point

- Milestones 0–13 (Tasks 13.1–13.3) are implemented, verified (**594 passed**),
  and committed/pushed to `origin/main` on 2026-12-27 following explicit owner
  approval (previous published baseline `f8d7c22`: **573 passed**).
  Milestones 14–19 are planned/not started per the master blueprint.
- All prior Milestone 2 work, the upload-message follow-up, the earlier roadmap
  update, Task 3.1–3.3 changes (`6285bfb`), Task 3.4/3.5 + Milestones 4–9
  (2026-12-24, **543 passed**), and Milestones 10–12 + Task 13.1 (`f8d7c22`,
  2026-12-27, **573 passed**) are committed and pushed following explicit
  owner approval. No force-push or history rewrite was performed.
- **Immediate next action:** request explicit owner approval before starting
  Task 14.1 or any Milestone 14–19 task, and before any future commit/push. Do
  not start Task 14.1 without explicit task-level approval. Do not modify `data/sentinel_lens.db`
  during tests/smokes; use `/tmp/opencode` copies.

## Milestone 13 Task 13.3: Reproducibility and configuration parity (2026-12-27)

- Completed **Task 13.3** (published 2026-12-27) by adding
  `tests/test_model_run_parity.py` (3 tests). No production code, dependency,
  or schema changed — inspection found no parity gap:
  - Dashboard and CLI reference the identical
    `run_isolation_forest_pipeline` function; captured calls from both entry
    points (Streamlit `AppTest` and CLI `main`) pass identical
    `IsolationForestConfig(n_estimators, max_samples="auto",
    contamination="auto", random_state)` and `train_fraction`.
  - Same data/config/run ID/`created_at`: dashboard run on a label-bearing
    database and CLI replay on a label-free database produce byte-for-byte
    identical raw `model_runs`/`model_predictions` rows, and repeating the CLI
    replay is idempotent with identical printed summary.
  - Configuration changes through CLI then dashboard affect only new runs;
    earlier stored runs/predictions (raw rows) and labels remain unchanged.
  - Model-run comparison workflow documented in
    `docs/SENTINELLENS_MASTER_BLUEPRINT.md` (Task 13.3): compare
    `get_model_run`/`fetch_model_predictions` fields, reproduce with fixed
    `--run-id`/`--created-at`, and smoke only on `/tmp/opencode` copies.
- Verification (2026-12-27):
  - Focused `.venv/bin/python -m pytest -q tests/test_model_run_parity.py
    tests/test_model_cli.py tests/test_model_run_controls.py
    tests/test_model_pipeline.py` → **39 passed**.
  - Full suite `.venv/bin/python -m pytest -q` → **594 passed**.
  - CLI copy smoke on `/tmp/opencode/m133-smoke/copy.db`: identical
    `smoke-parity-1` run twice (12 trees, random state 9, split 0.70) →
    identical summaries (3,500 training rows, 1,500 predictions, 162 predicted
    anomalies), exactly 1 stored run, copy retained 5,000 events/labels.
    Original `data/sentinel_lens.db` SHA-256 unchanged
    (`5051af3abe4d5b415663a4a1a47225791ae7237c5fa9fef7dd9bfb1c875ff994`).
- Task 13.3 changes were **committed and pushed** on 2026-12-27 following
  explicit owner approval, together with Task 13.2 and the documentation
  reconciliation.

## Milestone 13 Task 13.2: Model-run CLI (2026-12-27)

## Milestone 13 Task 13.2: Model-run CLI (2026-12-27)

- Completed **Task 13.2** of Milestone 13 by adding the offline model-run
  command-line interface:
  - New `src/models/cli.py`:
    - `build_parser()` defines `--db` (default `DEFAULT_DATABASE_PATH`),
      `--run-id`, `--created-at`, `--n-estimators`/`--trees` (1-500, default
      100), `--random-state` (0-2^32-1, default 42), and `--train-fraction`
      (0.50-0.95, default 0.80) with the same bounds as the dashboard.
    - `_validate_configuration()` rejects out-of-range trees, random state, or
      non-finite/out-of-range split fractions via `parser.error` (exit code 2)
      before touching the database.
    - `main()` requires `--db` to be an existing file (never creates a missing
      database), requires at least three stored telemetry events, and calls
      the existing label-free `run_isolation_forest_pipeline()` with
      `IsolationForestConfig(n_estimators=..., random_state=...)` and
      `train_fraction=...`. `max_samples` and `contamination` stay fixed at
      `"auto"`. `--created-at` is normalized through the pipeline's existing
      UTC handling; a missing `--run-id` defaults to a UTC timestamped
      `cli-<YYYYMMDDTHHMMSSffffffZ>` ID. Validation, SQLite, and OS errors are
      reported as CLI errors (exit code 2).
    - `format_model_run_summary()` prints run ID, created-at, model type,
      trees, random state, `max_samples`, `contamination`, training split
      fraction, training rows, predictions, and predicted anomalies.
  - New `src/models/__main__.py` enables `python -m src.models`.
  - Added `tests/test_model_cli.py` (18 tests) covering custom run storage and
    summary output, UTC timestamp normalization, dashboard defaults and
    generated run ID, label-free equivalence (with/without labels stored),
    out-of-range configuration (including `nan`/`inf`), `--trees` alias,
    missing-file/directory rejection, minimum three-event requirement,
    idempotent replay and conflicting-replay rejection, invalid run ID or
    timestamp rejection, and summary formatter validation.
- Verification (2026-12-27):
  - Focused `tests/test_model_cli.py` → **18 passed**.
  - Full suite `.venv/bin/python -m pytest -q` → **591 passed** (40.26s).
  - CLI smoke on `/tmp/opencode/m13-cli-smoke/copy.db` (copy of the local
    5,000-event database): `python -m src.models --db ... --run-id smoke-cli-1
    --created-at 2026-12-27T12:00:00Z --trees 12 --random-state 9
    --train-fraction 0.70` stored the run with 12 trees, random state 9,
    `auto` max_samples/contamination, 3,500 training rows, 1,500 predictions,
    and 162 predicted anomalies; the copy retained 5,000 events/labels.
  - Original `data/sentinel_lens.db` SHA-256 stayed
    `5051af3abe4d5b415663a4a1a47225791ae7237c5fa9fef7dd9bfb1c875ff994`; no
    new dependencies; no labels were read by training or prediction.

## Milestone 13 Task 13.1: Configurable dashboard model-run controls (2026-12-27)

- Defined the next milestone from the documented limitation that the dashboard
  model-run button used only the default Isolation Forest configuration and
  80/20 split: **Milestone 13 — Configurable and Reproducible Model Runs**.
  Breakdown:
  - Task 13.1 — bounded dashboard controls for trees, random state, and
    chronological split fraction: complete and committed/pushed (2026-12-27).
  - Task 13.2 — offline model-run CLI with the same label-free pipeline and
    validated configuration flags: complete locally (uncommitted; see Task
    13.2 section above).
- Implemented in `src/dashboard/ui.py` inside `render_model_outputs()`:
  - Imported `IsolationForestConfig` from `src.models`.
  - Added three bounded Streamlit `number_input` controls under "Model run
    configuration": trees (1-500, default 100, step 1), random state
    (0-2^32-1, default 42, step 1), and chronological training split fraction
    (0.50-0.95, default 0.80, step 0.05, two-decimal display), keyed
    `model_n_estimators`, `model_random_state`, and `model_train_fraction`.
  - Added a caption stating controls apply only to the next new run, stored
    runs remain immutable, and `max_samples`/`contamination` stay fixed at
    `auto` so they are not tuned using evaluation labels.
  - On button click, constructs
    `IsolationForestConfig(n_estimators=..., random_state=...)` and calls the
    existing `run_isolation_forest_pipeline(database, run_id=..., config=...,
    train_fraction=..., created_at=...)`. No evaluation labels are queried;
    existing error handling still catches validation, SQLite, and OS errors.
  - Updated the section caption from "trains with the default Isolation Forest
    configuration" to "trains an Isolation Forest on stored telemetry".
- Added `tests/test_model_run_controls.py` (3 tests):
  - defaults match the previous behavior and store 100 trees, random state 42,
    `auto` max_samples/contamination, and an 80/20 split;
  - custom values (7 trees, random state 13, 0.60 split) are stored, shown in
    the runs table, produce the expected held-out prediction count, and do not
    alter events or labels;
  - changing controls after a first run affects only the second run; the first
    stored run remains identical.
- Verification (2026-12-27): focused
  `tests/test_model_run_controls.py tests/test_dashboard_ui.py
  tests/test_qa_reports.py` → **59 passed**; full suite → **573 passed**. A
  smoke under `/tmp/opencode/m13-smoke` ran `AppTest` against a copy of the
  5,000-event database with 11 trees, random state 7, and a 0.75 split; the
  stored run recorded those settings with 3,750 training rows and 1,250
  predictions, `max_samples`/`contamination` stayed `auto`, and the copy
  retained 5,000 events/labels. No new dependencies; tests use isolated pytest
  `tmp_path` databases and leave the local database untouched (original
  SHA-256 still
  `5051af3abe4d5b415663a4a1a47225791ae7237c5fa9fef7dd9bfb1c875ff994`).

## Milestones 10-12: CSV export, time-series analytics, and label explorer (2026-12-27)

- Continued from the clean baseline at HEAD `ef28951` after verifying
  Milestones 0-9 and the full suite at **543 passed**. Implemented only
  documented gaps from the existing limitations: no canonical CSV export
  (despite CSV import/export being documented), no dashboard time-series
  charts, and no browsable evaluation-label table. No new dependencies.
- **Milestone 10 — Canonical CSV Export:**
  - Added `src/data/export.py`: `render_telemetry_csv()` and
    `render_labels_csv()` emit headers and rows using exact
    `TELEMETRY_COLUMNS`/`LABEL_COLUMNS` via `csv.DictWriter`;
    `export_telemetry_csv()`/`export_labels_csv()` read stored rows via
    `fetch_events()`/`fetch_labels()` and return exported row counts;
    `build_telemetry_csv_export()`/`build_labels_csv_export()` return CSV text
    for dashboard download buttons. `_write_text_atomically()` writes UTF-8 to
    a temp file in the target directory then `os.replace`, creates parent
    directories, rejects directory targets, and cleans up temporary files on
    failure.
  - `python -m src.data.export` CLI (`build_parser()`, `main()`) supports
    `--db`, `--telemetry-out`, and `--labels-out`, requires at least one
    output, rejects missing/directory databases without creating them, and
    prints exported row counts/paths.
  - Exports are separate files and read-only. Canonical telemetry export
    includes only the seven telemetry columns; collected request metadata
    (`endpoint`, `http_method`, `response_status`, `test_run_id`) and all
    evaluation-label fields are intentionally excluded. Labels export only
    `event_id`, `is_anomaly`, `anomaly_type`.
  - Dashboard adds `render_data_export(database)` after CSV upload with
    separate download buttons (`Download telemetry CSV`,
    `Download evaluation-label CSV`, filenames `sentinel_telemetry.csv`/
    `sentinel_labels.csv`) when data exists, plus a caption stating canonical
    headers and metadata exclusion. Empty DBs show captions, no buttons.
- **Milestone 11 — Telemetry Time-Series Analytics:**
  - Added `TELEMETRY_SERIES_INTERVALS = ("hour", "day")`,
    `DEFAULT_TELEMETRY_SERIES_INTERVAL = "day"`, immutable
    `TelemetrySeriesPoint`, `_timeseries_bucket_start()`, and
    `build_telemetry_timeseries(database, filters=None, *, interval="day")` in
    `src/dashboard/queries.py`.
  - Buckets are chronological canonical whole-hour UTC starts (`hour`) or UTC
    midnight starts (`day`); each point validates canonical timestamp, count,
    error-event/error-total consistency, and finite positive average response
    time. Metrics: `event_count`, rounded
    `average_response_time_ms` (4 decimals), `total_error_count`,
    `events_with_errors`, `total_request_volume`. Empty matches return `()`;
    populated buckets only (no zero-filled gaps).
  - Reuses `TelemetryFilters` through `database.query_events(...)`; reads
    telemetry only and never queries/joins labels. Invalid interval/filters/
    database/stored timestamps raise `ValueError`/`TypeError`.
  - Dashboard adds `telemetry_series_chart_rows()` and
    `render_telemetry_timeseries()` inside the telemetry explorer with a
    "Time-series interval" selectbox (Day default, Hour) and three
    `st.line_chart` charts (average response time, total error count, total
    request volume) plus a bucket-count caption. Empty filtered results keep
    the existing "No telemetry events match the current filters." info message
    and show no charts.
- **Milestone 12 — Evaluation-Label Explorer:**
  - Extended `TelemetryDatabase.query_labels()` with optional parameterized
    `event_id_contains` (validated/stripped, LIKE wildcards escaped via `!`,
    substring match), `is_anomaly` (bool or `None`), `anomaly_type`
    (validated/stripped exact match), and existing `limit`/`offset`. Existing
    call behavior is preserved; labels are never joined to telemetry.
  - Added `LabelFilters`, `build_label_filters()` (normalizes blank text
    inputs to `None`, validates types), and optional `filters=` argument on
    `query_evaluation_labels()` in `src/dashboard/queries.py`.
  - Dashboard adds `render_label_explorer(database)` between telemetry and CSV
    upload with subheader "Evaluation labels (ground truth, evaluation only)",
    event-ID contains input, exact anomaly-type input, status selectbox
    (All labels/Anomalies only/Normal only), page-size selectbox
    (10/25/50/100, default 50, "Labels per page"), label-only table with
    `event_id`/`is_anomaly`/`anomaly_type`, pagination keyed
    `label_page`/`label_page_size`, clamping when filters reduce page count,
    and "No evaluation labels match the current filters." info state.
  - The QA dashboard privacy test in `tests/test_qa_reports.py` was updated
    because label values now legitimately appear in the dedicated label
    explorer table. Its assertion still requires no label values in markdown,
    warnings, errors, info, or telemetry/QA report tables, and now explicitly
    verifies labels appear only in the label table.
- Verification (2026-12-27):
  - New tests: **27**: `tests/test_data_export.py` (9),
    `tests/test_dashboard_analytics.py` (10), `tests/test_label_explorer.py`
    (5), plus filter tests in `tests/test_storage.py` (1) and
    `tests/test_dashboard_queries.py` (2) = 570 total.
  - Focused runs: **59 passed** (`test_data_export.py`,
    `test_dashboard_ui.py`, `test_importer.py`, `test_stream_upload.py`);
    **68 passed** (`test_dashboard_analytics.py`, `test_dashboard_ui.py`,
    `test_dashboard_queries.py`); **66 passed** (`test_label_explorer.py`,
    `test_dashboard_queries.py`, `test_storage.py`); full suite **570 passed**.
  - Smoke under `/tmp/opencode/m10-smoke` using a copy of
    `data/sentinel_lens.db`: CLI exported 5,000 telemetry and 5,000 label rows
    with exact headers; re-importing both files into `fresh.db` inserted
    5,000/5,000 and reproduced `fetch_events()`/`fetch_labels()` exactly;
    hourly analytics produced 417 buckets and daily produced 18 buckets
    covering all 5,000 events; Streamlit `AppTest` rendered the real-data
    dashboard with 0 exceptions, 2 dataframes, and 2 download buttons.
  - Original `data/sentinel_lens.db` was not modified: `sha256
    5051af3abe4d5b415663a4a1a47225791ae7237c5fa9fef7dd9bfb1c875ff994`, 5,000
    events, 5,000 labels, 0 model runs/predictions.
  - On 2026-12-27 the user approved committing/pushing Milestones 10-12 and
    Task 13.1 and asked to continue with the next milestone. The changes were
    committed and pushed to `origin/main` together with a simpler,
    plain-language README rewrite aimed at non-technical readers.

## Milestone 6: Local synthetic demo web application (2026-12-24)

- Inspected the repository and found an existing untracked `src/demo_app/`
  package created after the previous handover update, with no tests or
  documentation. Verified, hardened, tested, and documented it as Milestone 6.
- Added no new dependencies and did not modify SentinelLens storage, dashboard,
  ML, evaluation, or Ollama code.
- `src/demo_app/` package:
  - `data.py`: three fictional accounts (`demo_analyst`, `demo_manager`,
    `demo_qa`) with synthetic credentials stored only as salted
    PBKDF2-HMAC-SHA256 hashes, constant-time verification, dummy hashing for
    unknown users, validated profile updates, and a twelve-item fictional
    knowledge base with bounded case-insensitive search (max 20 results).
  - `state.py`: in-memory `DemoApplication` with opaque session tokens,
    one-hour session TTL, 256-session cap with oldest eviction, CSRF tokens for
    profile updates/logout, and no SQLite access.
  - `views.py`: escaped server-rendered HTML for login, dashboard, profile,
    search, not-found, and safe error pages.
  - `instrumentation.py`: validated immutable `RequestObservation` (UTC
    timestamp, allowed route label, allowed method, status code, duration) and
    bounded thread-safe `RequestInstrumentation` (default 500, clock injection,
    observer subscriptions with isolated failures).
  - `server.py`: loopback-only `DemoHTTPServer`/handlers and routes `/`,
    `/login`, `/logout`, `/dashboard`, `/profile`, `/search`; bounded form/
    query parsing, 303 redirects, 400/404/405/500 handling, `Allow` on 405,
    security headers, HttpOnly/SameSite session cookie, and safe 500 page.
  - `__main__.py`: `python -m src.demo_app [--host {127.0.0.1,localhost}]
    [--port PORT]` default `127.0.0.1:8765`.
- Session hardening applied to the untracked demo code:
  - `RequestInstrumentation.record()` rejects boolean durations before float
    coercion.
  - `DemoSession.csrf_token` is hidden from `repr()` like `SessionHandle.token`.
  - Responsive (`_send_html`/`_redirect`) responses now include
    `Connection: close` and set `close_connection = True`, preventing unread
    bodies on early redirects/errors from being parsed as pipelined requests
    (which previously caused noisy `BrokenPipeError`/400 parse attempts).
  - `run_demo_server()` startup line uses `flush=True` so piped startup output
    arrives promptly (verified during subprocess smoke testing).
- Added `tests/test_demo_app.py` with **95 focused tests**:
  - synthetic accounts, credential hashing, repository validation, profile
    update validation/immutability, catalog search/limits
  - sessions, TTL expiry, session cap/eviction, CSRF, auth-required operations
  - instrumentation validation, bounds, clock, subscribers, observer isolation
  - HTML escaping and view rendering
  - live loopback HTTP workflows for login/logout/dashboard/profile/search,
    redirects, 404/405/400/500, bad forms, security headers, privacy-safe
    observation contents and non-leakage of secrets/usernames/tokens/queries
  - CLI parsing and source-level independence from SentinelLens layers
- Focused Milestone 6 run: **95 passed** (`tests/test_demo_app.py`); full
  suite: **480 passed**.
- Live subprocess smoke test (`python -m src.demo_app --host 127.0.0.1 --port
  8766`): startup line printed, `GET /` 200, login 303 -> `/dashboard`,
  dashboard 200 with welcome content, `GET /search?q=privacy` 200 with 2
  results, profile save 200, logout 303 -> `/login`, empty stderr. Local
  database verified unchanged: 5,000 telemetry events, 5,000 labels, 0 model
  runs, 0 model predictions. Demo state and observations are in-memory only.

## Milestones 7-9: Collection, Playwright QA integration, and reporting (2026-12-24)

- Continued only after verifying Milestones 0-6. Changes were later committed
  and pushed to `origin/main` on 2026-12-24 after explicit user approval.
- **Milestone 7 — Automatic Telemetry Collection:**
  - Added `src/data/migrations.py` with versioned additive SQLite migrations
    tracked in `schema_migrations`: v1 baseline, v2 nullable `endpoint`,
    `http_method`, `response_status`, `test_run_id` columns plus indexes on
    `telemetry_events`, v3 `test_runs` and `test_results` tables plus indexes.
    `TelemetryDatabase.initialize()` now migrates existing databases safely;
    historical CSV-imported rows preserve NULL metadata.
  - Extended `src/data/storage.py` with immutable `CollectedTelemetryEvent`,
    `TestRun`, `TestResult` models; validation; duplicate-safe collected-event
    insertion, fetch/count helpers; test-run/result start/record/finish/fetch/
    count helpers; and transaction-safe run finalization.
  - Added `src/collection/`: `DemoTelemetryCollector` subscribes to
    `RequestInstrumentation`, maps each privacy-safe observation to one row
    (UTC timestamp, fixed endpoint label, method, status, duration with 0.001 ms
    floor, error count 1 when status >= 400, request volume 1, best-effort local
    process CPU/memory percentages clamped 0-100 with 0.0 fallbacks), buffers
    rows (default batch 50), flushes on threshold/close, validates/associates an
    active test-run ID, and isolates observer errors. `ProcessResourceSampler`
    reads only local process/system counters. `python -m src.collection` serves
    the demo app with automatic collection.
  - Kept `src/demo_app/` independent from SQLite/collection layers; never store
    passwords, tokens, cookies, usernames, raw paths/queries, profile text, or
    search terms.
- **Milestone 8 — Playwright QA Integration:**
  - Added `playwright>=1.66,<2.0` to `requirements.txt`; installed/verified
    Playwright 1.66.1 in `.venv`.
  - Added `src/qa/playwright_runner.py`: starts a temporary loopback demo server
    and collector per run, generates unique `qa-<timestamp>-<hex>` run IDs,
    runs six default browser cases in isolated contexts (system Chrome via
    `SENTINEL_LENS_BROWSER_PATH`/candidate paths or Playwright default
    fallback), stores per-test `TestResult`s and finalizes suite status; marks
    infrastructure/browser failures as `error` without leaving unresolved runs.
  - Added `src/qa/analysis.py`: deterministic telemetry summaries, baseline
    comparison (default newest prior passed run), operational pattern findings,
    and chronological trends. Thresholds: error rate >= 20%, regression >= 1.5x
    and >= 5 ms, improvement <= 0.67x and <= -5 ms, error-rate delta >= 10
    percentage points, request volume >= 2x with baseline >= 5 requests, plus
    missing telemetry, failed tests, HTTP 4xx/5xx, status changes, and a
    high-severity `run_error` finding when run status is `error`. Added
    `python -m src.qa` CLI.
- **Milestone 9 — QA Intelligence and Reporting:**
  - Added `src/reports/` deterministic `TestRunReport` builder (`models.py`),
    Markdown/JSON report and trend renderers plus file writer (`rendering.py`),
    and read-only local Ollama explanation generator (`explanations.py`).
    Explanation prompts include only deterministic report evidence and exclude
    evaluation labels and raw test error messages; strict JSON response parser
    validates summary/hypotheses/recommendations; output is marked unverified.
  - Added `python -m src.reports` CLI for Markdown/JSON reports, optional
    baseline, output files, trends, and `--explain` Markdown explanations.
  - Extended dashboard (`src/dashboard/queries.py`, `src/dashboard/ui.py`) with
    QA report run selector, case results, telemetry metrics, findings, trend
    preview, Markdown/JSON download buttons, and optional grounded explanation
    button.
  - Marked `TestRun`, `TestResult`, `TestRunComparison`, `TestRunReport` with
    `__test__ = False` to avoid pytest collection warnings; renamed helper to
    `run_test_results`.
- Verification (2026-12-24):
  - New focused tests: **63 passed** across
    `tests/test_telemetry_collection.py` (30),
    `tests/test_qa_integration.py` (10), and `tests/test_qa_reports.py` (23).
  - Full suite: **543 passed** (re-verified before commit/push).
  - Streamlit dashboard browser smoke on 2026-12-24: `streamlit run app.py`
    served `http://127.0.0.1:8501`; Playwright/Chrome load returned HTTP 200,
    title `SentinelLens`, overview metrics and QA test-runs/reports section
    rendered, zero page errors and zero console errors; browser opened for the
    user via `xdg-open`. Screenshot saved to
    `/tmp/opencode/sentinel_dashboard.png`.
  - Live CLI smoke under `/tmp/opencode/sentinel_m7_m9_smoke`: collection CLI
    captured safe search/login rows and flushed 2 rows on SIGINT without
    storing query/credentials; Playwright CLI ran two full 6-test suites
    (21 telemetry rows each, status passed); report CLI rendered comparison
    against prior run and trends CLI succeeded; a copy of the local database
    migrated to schema version 3 preserving 5,000 events and 5,000 labels while
    the original database hash stayed unchanged.
- Boundaries and limitations:
  - Migrations are additive/versioned; historical rows keep NULL request
    metadata; request metadata is not a model feature input.
  - Collected response durations use a 0.001 ms floor due to the existing
    positive-duration constraint; volume/error derivations are deterministic;
    local resource samples are best-effort with safe fallbacks.
  - QA thresholds are deterministic heuristics, not ML. Reports/explanations
    are diagnostics for synthetic local data only. Ollama text remains
    unverified, read-only, and may be incomplete or incorrect.

## Milestone 5: Local Ollama AI explanations (2026-12-23)

- Implemented after Milestone 4 verification and the project owner's direction
  to continue with the next tasks. Training, prediction, feature, and evaluation
  code were not changed; ML still detects and Ollama only explains.
- Added a separate `src/llm/` package:
  - `src/llm/models.py`: immutable validated `AnomalyEvidence`,
    `TelemetrySummary`, `ExplanationEvidence`, and `GroundedExplanation`.
  - `src/llm/prompts.py`: `EXPLANATION_SYSTEM_PROMPT`,
    `EXPLANATION_RESPONSE_SCHEMA`, and deterministic
    `build_explanation_prompt()` supplying exact evidence JSON, explicitly
    forbidding prediction generation/override and requiring JSON with
    `summary`, `hypotheses`, and `recommendations`. Evaluation labels are never
    included.
  - `src/llm/client.py`: standard-library `OllamaClient` targeting
    `/api/generate` only on `localhost`, `127.0.0.1`, or `::1` (rejects
    credentials, paths, queries, non-local hosts); uses `think=False`,
    `temperature=0`, non-streaming requests, and structured schema; default
    model `qwen3:8b`; default timeout 600 seconds; maps failures to
    `OllamaUnavailableError`, `OllamaTimeoutError`, and
    `OllamaResponseError` under `OllamaError`.
  - `src/llm/explanations.py`: `build_explanation_evidence()` reads only stored
    telemetry/model runs/predictions, selects top predicted anomalies by
    descending stored anomaly score with event-ID tie-break (default 5, max 20),
    and computes telemetry averages across all stored events; never reads
    evaluation labels or modifies the database. `parse_explanation_response()`
    strictly validates exact response keys/types. `explain_stored_run()`
    requires at least one predicted anomaly, calls local Ollama, and never
    stores explanations or changes predictions/runs/labels.
  - `src/llm/__init__.py`: public exports.
- Extended the dashboard:
  - `src/dashboard/ui.py` adds `explanation_evidence_row()` and
    `render_model_explanation()` inside the selected-run "Model outputs"
    section.
  - Displays observed telemetry/model evidence in a separate table and labels
    generated summary/hypotheses/recommendations as unverified.
  - Uses a spinner during the local call; disables generation when the run has
    no predicted anomalies or the model name is blank; handles timeout,
    unavailable, malformed/HTTP response, and general errors gracefully without
    clearing stored model outputs or labels.
  - Explanations live only in Streamlit session state and are not persisted.
- Added tests:
  - `tests/test_llm_explanations.py`: 53 focused tests covering evidence
    selection/order/summary, label independence and validation, prompt grounding
    and no-override, local URL/options/request payload validation,
    transport/HTTP/malformed response errors, JSON parsing, service behavior,
    no-anomaly state, database preservation, and model validation.
  - `tests/test_dashboard_ui.py`: 7 explanation tests (33 total in that file)
    covering evidence rows, generated explanation display, unverified labels,
    unavailable/timeout/response/error handling, zero-anomaly disabled state,
    and blank model-name disabled state.
- Focused Milestone 5 run: **86 passed** across
  `tests/test_llm_explanations.py` and `tests/test_dashboard_ui.py`; full suite:
  **385 passed**.
- Live local Ollama smoke test on a copied database under `/tmp/opencode`:
  - Default Isolation Forest pipeline stored 1,000 predictions and 83 predicted
    anomalies; selected top 3 evidence events were `EVT-004721`, `EVT-004240`,
    and `EVT-004364`.
  - `qwen3:8b` returned valid structured JSON explanation in **273.27 seconds**
    on CPU; stored predictions and labels remained unchanged; stored runs = 1;
    explanations were not persisted.
  - An earlier 120-second live attempt timed out, and the 273.27-second result
    left little headroom under the previous 300-second timeout, so the default
    request timeout was raised to 600 seconds for the dashboard's default
    5-anomaly call.
  - The original local database remains at 5,000 telemetry events, 5,000
    evaluation labels, and 0 model runs.

## Milestone 4: ML evaluation and dashboard reporting (2026-12-23)

- Implemented after the project owner approved continuing with the next set of
  tasks after Milestone 3 completion. Training and prediction code was not
  changed and remains label-free.
- Added a separate evaluation package:
  - `src/evaluation/__init__.py` exports the public evaluation API.
  - `src/evaluation/metrics.py` provides immutable `EvaluationMismatch` and
    `EvaluationReport` dataclasses plus `evaluate_model_predictions()` and
    `evaluate_stored_model_run()`.
  - `evaluate_model_predictions(predictions, labels, *, run_id=None)` validates
    predictions/labels, rejects duplicate event IDs and invalid records,
    aligns by event ID, and computes TP/TN/FP/FN counts, precision, recall, and
    F1-score. Predictions without labels are counted in `missing_label_count`;
    labels for unpredicted events are counted in `ignored_label_count`.
  - Undefined precision/recall/F1 cases return `None` rather than fabricated
    values; false positives and false negatives retain event ID, score, actual
    label, and anomaly type for reporting.
  - `evaluate_stored_model_run(database, run_id)` validates the run exists,
    loads stored predictions and separate labels read-only, and returns the
    report without mutating telemetry, labels, runs, or predictions.
- Extended the dashboard layer:
  - `src/dashboard/queries.py` adds `query_model_evaluation(database, run_id)`.
  - `src/dashboard/ui.py` adds `format_evaluation_metric()`,
    `confusion_matrix_rows()`, `evaluation_mismatch_row()`, and
    `render_model_evaluation()`.
  - The "Model outputs" section now evaluates the selected stored run and shows
    precision, recall, F1-score, evaluated prediction count, a two-row confusion
    matrix, missing/ignored label counts, and bounded false-positive and
    false-negative tables (first 50 each). Runs without matching labels show an
    explicit informational state.
  - Updated overview/model-output captions to clarify evaluation happens in the
    model-outputs section against separate stored labels only.
- Added tests:
  - `tests/test_evaluation.py`: 15 tests covering perfect/mixed/undefined
    metrics, missing/ignored labels, duplicate/invalid inputs, report and
    mismatch validation, stored-run evaluation, missing runs, and label-free
    runs.
  - `tests/test_dashboard_queries.py`: 1 new `query_model_evaluation()` test.
  - `tests/test_dashboard_ui.py`: 3 new evaluation helper/report/no-label tests.
- Focused Milestone 4 run: **66 passed** across `tests/test_evaluation.py`,
  `tests/test_dashboard_queries.py`, and `tests/test_dashboard_ui.py`; full
  suite: **325 passed**.
- Local copied-database smoke test in `/tmp/opencode`:
  - Ran the default Isolation Forest pipeline on a copy of
    `data/sentinel_lens.db`.
  - 1,000 predictions evaluated, 0 missing labels, 4,000 labels for unpredicted
    training events ignored; TP=49, TN=916, FP=34, FN=1; precision
    `0.5903614457831325`, recall `0.98`, F1 `0.7368421052631579`; stored labels
    unchanged.
  - Evaluation results are computed on demand and not persisted.
- The original local database remains at 5,000 telemetry events, 5,000
  evaluation labels, and 0 model runs/0 model predictions.

## Milestone 3, Task 3.5: Integration with telemetry and dashboard layers (2026-12-23)

- Implemented after Task 3.4 verification passed and the project owner approved
  continuing with Task 3.5. Milestone 3 is now complete; evaluation remains
  Milestone 4.
- Added separate model-output persistence to `src/data/storage.py`:
  - Additive schema tables `model_runs` and `model_predictions`; existing
    `telemetry_events` and `evaluation_labels` schemas were not changed.
  - `model_runs` records run ID, UTC creation timestamp, model type, feature
    names JSON, config fields, training row count, prediction count, and
    predicted-anomaly count.
  - `model_predictions` records run ID, event ID, predicted anomaly, and anomaly
    score, with foreign keys to both `model_runs` and `telemetry_events` and a
    composite primary key `(run_id, event_id)`.
  - Added validated immutable dataclasses `ModelRunMetadata`, `StoredModelRun`,
    and `ModelPrediction`; overview fields `model_run_count`,
    `model_prediction_count`, and `predicted_anomaly_count` default to 0.
  - Added `insert_model_run(metadata, predictions)` with one-transaction writes,
    idempotent replay for identical `run_id`/metadata/predictions, conflict
    rejection for reused run IDs, duplicate event-ID rejection, and foreign-key
    rollback for missing telemetry events.
  - Added `fetch_model_runs()`, `get_model_run()`, `count_model_runs()`,
    `fetch_model_predictions()`, and `query_model_predictions()`. Model runs are
    ordered newest first; predictions are ordered by event ID.
- Added `src/models/pipeline.py` and exported its API from
  `src/models/__init__.py`:
  - `ModelRunResult` contains the trained model, `PredictionResult`, and
    `StoredModelRun`.
  - `run_isolation_forest_pipeline(database, *, run_id, config=None,
    train_fraction=0.8, created_at=None)` reads telemetry only through
    `TelemetryDatabase.fetch_events()`, prepares features, splits
    chronologically, trains, predicts on the held-out partition, and stores the
    model run/predictions. It never queries evaluation labels.
  - `created_at` is normalized to UTC ISO 8601; default is current UTC time.
  - Default configuration remains `n_estimators=100`, `max_samples="auto"`,
    `contamination="auto"`, `random_state=42`; no tuning with labels.
- Extended dashboard layer:
  - `src/dashboard/queries.py` adds `query_model_runs()` and
    `query_model_predictions()` using existing `Pagination`/`Page`.
  - `src/dashboard/ui.py` overview adds separate model-output metrics (stored
    model runs, stored predictions, model-predicted anomalies).
  - New "Model outputs" dashboard section displays stored model runs, selected
    run details, and a preview of the first 50 predictions. It includes a
    button to train with the default configuration on stored telemetry and
    store a new run; the button is disabled with fewer than 3 events. No labels
    are joined or compared.
  - Added `model_run_row()` and `model_prediction_row()` helpers.
- Added tests:
  - `tests/test_storage.py`: 15 new model-output storage/validation tests.
  - `tests/test_model_pipeline.py`: 15 integration tests for end-to-end storage,
    label independence, reproducibility, idempotent replay/conflicts, invalid
    arguments, insufficient events/rows, training parameter validation, and
    foreign-key schema.
  - `tests/test_dashboard_queries.py`: 1 new query/overview separation test.
  - `tests/test_dashboard_ui.py`: 4 new helper/display/button/disabled-state
    tests.
- Focused Task 3.5 result: **95 passed** across the four affected files; full
  suite: **306 passed**.
- Local copied-database smoke test in `/tmp/opencode` (without reading labels):
  - Source copied from `data/sentinel_lens.db`; 5,000 events remained 5,000.
  - Default config: 4,000 training rows, 1,000 stored predictions, 83 predicted
    anomalies; idempotent replay `True`; model run count 1; stored predictions
    matched returned predictions; labels unchanged `True`.
- The original local database now lists `model_runs` and `model_predictions`
  tables (empty, 0 rows) with 5,000 telemetry events and 5,000 evaluation labels.

## Milestone 3, Task 3.4: Model artifact and metadata management (2026-12-23)

- Continued from Task 3.3 with the project owner's request to proceed with the
  next step; Milestones 3.4-3.5 still precede Milestone 4, so Task 3.4 was
  implemented without skipping ahead.
- Added `src/models/artifacts.py` and exported its public API from
  `src/models/__init__.py`:
  - `ARTIFACT_SCHEMA_VERSION = 1`, `MODEL_FILENAME = "model.joblib"`, and
    `METADATA_FILENAME = "metadata.json"` define the local artifact layout.
  - `ModelArtifactMetadata` immutable dataclass validates schema version, model
    type, library versions, exact approved feature order, validated config,
    training row count, model filename, and lowercase 64-character SHA-256
    digest; `to_dict()` provides the JSON representation.
  - `save_isolation_forest_artifact(model, artifact_dir)` validates the wrapper,
    serializes only the fitted estimator with joblib to `model.joblib`, computes
    its SHA-256 checksum, writes versioned metadata to `metadata.json` via
    temporary files and `os.replace()`, cleans up temporary files, and returns
    the metadata. Existing target paths that are files are rejected.
  - `load_model_artifact_metadata()` strictly validates metadata JSON structure,
    required/unexpected keys, config keys/types, feature order, and digest
    format, raising `ModelArtifactError` on malformed or unsupported data.
  - `load_isolation_forest_artifact()` validates metadata, checks the model
    checksum, loads the estimator, verifies it is a scikit-learn
    `IsolationForest` with expected params (`n_estimators`, `max_samples`,
    `contamination`, `random_state`, `n_jobs=1`) and feature count, and
    reconstructs a validated `TrainedIsolationForest`.
  - `ModelArtifactError` wraps save/load/validation failures with clear
    messages. The module docstring warns that joblib/pickle deserialization can
    execute code, so only trusted local artifacts should be loaded.
  - No new dependencies: joblib 1.6.0 was already installed as a scikit-learn
    dependency; standard library additions are `hashlib`, `json`, `os`,
    `platform`, and `tempfile`.
  - No labels, predictions, database rows, model-output tables, dashboard
    changes, or evaluation metrics were added in Task 3.4.
- Added `tests/test_model_artifacts.py` with 43 tests covering roundtrip model/
  metadata/prediction restoration, config variants, file layout/no temporary
  leftovers, metadata fields/checksum, invalid inputs and metadata mutations,
  malformed JSON, tampering, parameter mismatch, wrong feature count, non-model
  or unfitted estimator rejection, corrupt model files, dataclass hardening,
  and label independence.
- Focused Task 3.4 result: **43 passed**; combined
  feature/splitting/training/prediction/artifact focused run: **168 passed**;
  full suite: **271 passed**.
- Local database smoke test without reading labels:
  - Trained model on 4,000 chronological rows, saved to a temporary directory,
    reloaded, and predicted 1,000 held-out rows.
  - Prediction roundtrip equality `True`, config roundtrip `True`, checksum/
    metadata verification `True`, metadata `scikit_learn_version=1.10.0`.
  - `labels_accessed=no`; no model quality metric was calculated.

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

## Task 2.1 and Task 2.2 recap (previous approved work, committed in 6285bfb)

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

Task 3.4 commands:

```bash
.venv/bin/python -m pytest -q tests/test_model_artifacts.py
.venv/bin/python -m pytest -q tests/test_model_artifacts.py tests/test_anomaly_predictions.py tests/test_isolation_forest.py tests/test_feature_splitting.py tests/test_feature_engineering.py
.venv/bin/python -m pytest -q
git diff --check
git status --short
```

Also ran a local SQLite artifact smoke snippet in a temporary directory under
`/tmp/opencode`, confirming saved/reloaded prediction equality, config equality,
checksum validation, and no label access.

Task 3.5 commands:

```bash
.venv/bin/python -m pytest -q tests/test_storage.py tests/test_model_pipeline.py tests/test_dashboard_queries.py tests/test_dashboard_ui.py
.venv/bin/python -m pytest -q
git diff --check
git status --short
```

Also ran a local SQLite pipeline smoke snippet against a temporary copy of
`data/sentinel_lens.db` under `/tmp/opencode`, confirming 4,000 training rows,
1,000 stored predictions, 83 predicted anomalies, idempotent replay, and
unchanged labels without reading labels.

Milestone 4 commands:

```bash
.venv/bin/python -m pytest -q tests/test_evaluation.py tests/test_dashboard_queries.py tests/test_dashboard_ui.py
.venv/bin/python -m pytest -q
git diff --check
git status --short
```

Also ran a local SQLite evaluation smoke snippet against a temporary copy of
`data/sentinel_lens.db` under `/tmp/opencode`, confirming 1,000 evaluated
predictions, TP=49/TN=916/FP=34/FN=1, precision ~0.5904, recall 0.98, F1
~0.7368, 0 missing labels, 4,000 ignored labels for unpredicted events, and
unchanged stored labels.

Milestone 5 commands:

```bash
.venv/bin/python -m pytest -q tests/test_llm_explanations.py tests/test_dashboard_ui.py
.venv/bin/python -m pytest -q
git diff --check
git status --short
```

Also ran a live local Ollama smoke snippet against a fresh copy of
`data/sentinel_lens.db` at `/tmp/opencode/sentinel_m5_smoke.db`, storing a
default pipeline run (`m5-smoke`), selecting top 3 anomalies, and calling
`explain_stored_run()` with `qwen3:8b`; valid structured JSON returned in
273.27 seconds, with predictions/labels unchanged and explanations not
persisted. An earlier live attempt at 120 seconds timed out; the default
timeout was raised to 600 seconds because the default dashboard request can
include up to 5 anomalies.

Milestone 6 commands:

```bash
.venv/bin/python -m pytest -q tests/test_demo_app.py
.venv/bin/python -m pytest -q
.venv/bin/python -m src.demo_app --help
git diff --check
git status --short
```

Also ran a live subprocess smoke test:
`.venv/bin/python -m src.demo_app --host 127.0.0.1 --port 8766`, exercised
`GET /`, valid login, dashboard, search, profile update, and logout with
standard-library `http.client`, and confirmed the SQLite row counts unchanged
(5,000 events, 5,000 labels, 0 model runs, 0 model predictions).

Milestones 10-12 commands:

```bash
.venv/bin/python -m pytest -q tests/test_data_export.py tests/test_dashboard_ui.py tests/test_importer.py tests/test_stream_upload.py
.venv/bin/python -m pytest -q tests/test_dashboard_analytics.py tests/test_dashboard_ui.py tests/test_dashboard_queries.py
.venv/bin/python -m pytest -q tests/test_label_explorer.py tests/test_dashboard_queries.py tests/test_storage.py
.venv/bin/python -m pytest -q tests/test_qa_reports.py::test_dashboard_renders_qa_reports_and_download_controls
.venv/bin/python -m pytest -q
mkdir -p /tmp/opencode/m10-smoke && cp data/sentinel_lens.db /tmp/opencode/m10-smoke/sentinel_lens.db
.venv/bin/python -m src.data.export --db /tmp/opencode/m10-smoke/sentinel_lens.db --telemetry-out /tmp/opencode/m10-smoke/telemetry.csv --labels-out /tmp/opencode/m10-smoke/labels.csv
```

Also ran a Python smoke snippet re-importing the exported CSVs into
`/tmp/opencode/m10-smoke/fresh.db`, comparing `fetch_events()`/`fetch_labels()`
with the copy and computing hourly/daily time-series buckets, plus a Streamlit
`AppTest` run against the copied database. Results are in the Milestones
10-12 section above.

Milestone 13 Task 13.1 commands:

```bash
.venv/bin/python -m pytest -q tests/test_model_run_controls.py tests/test_dashboard_ui.py tests/test_qa_reports.py
.venv/bin/python -m pytest -q
git diff --check
git status --short
sha256sum data/sentinel_lens.db
```

Milestone 13 Task 13.2 commands:

```bash
.venv/bin/python -m pytest -q tests/test_model_cli.py
.venv/bin/python -m pytest -q
mkdir -p /tmp/opencode/m13-cli-smoke
cp data/sentinel_lens.db /tmp/opencode/m13-cli-smoke/copy.db
.venv/bin/python -m src.models --db /tmp/opencode/m13-cli-smoke/copy.db --run-id smoke-cli-1 --created-at 2026-12-27T12:00:00Z --trees 12 --random-state 9 --train-fraction 0.70
sha256sum data/sentinel_lens.db
```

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
- Baseline before Task 3.4: **228 passed**
- Task 3.4 focused tests:
  `.venv/bin/python -m pytest -q tests/test_model_artifacts.py`
  — **43 passed**; combined feature/training/prediction/artifact focused run:
  **168 passed**
- Baseline before Task 3.5: **271 passed**
- Task 3.5 focused tests:
  `.venv/bin/python -m pytest -q tests/test_storage.py tests/test_model_pipeline.py tests/test_dashboard_queries.py tests/test_dashboard_ui.py`
  — **95 passed**
- Baseline before Milestone 4: **306 passed**
- Milestone 4 focused tests:
  `.venv/bin/python -m pytest -q tests/test_evaluation.py tests/test_dashboard_queries.py tests/test_dashboard_ui.py`
  — **66 passed**
- Baseline before Milestone 5: **325 passed**
- Milestone 5 focused tests:
  `.venv/bin/python -m pytest -q tests/test_llm_explanations.py tests/test_dashboard_ui.py`
  — **86 passed**
- Baseline before Milestone 6: **385 passed**
- Milestone 6 focused tests:
  `.venv/bin/python -m pytest -q tests/test_demo_app.py`
  — **95 passed**
- Milestones 7-9 focused tests:
  `.venv/bin/python -m pytest -q tests/test_telemetry_collection.py tests/test_qa_integration.py tests/test_qa_reports.py`
  — **63 passed**
- Baseline before Milestone 10: **543 passed**
- Milestones 10-12 focused tests: **59 passed** (export/UI/importer/stream
  upload), **68 passed** (analytics/UI/queries), **66 passed** (label
  explorer/queries/storage)
- Baseline before Milestone 13 Task 13.1: **570 passed**
- Milestone 13 Task 13.1 focused tests:
  `.venv/bin/python -m pytest -q tests/test_model_run_controls.py tests/test_dashboard_ui.py tests/test_qa_reports.py`
  — **59 passed** (3 new model-control tests plus UI/QA regression)
- Baseline before Milestone 13 Task 13.2: **573 passed**
- Milestone 13 Task 13.2 focused tests:
  `.venv/bin/python -m pytest -q tests/test_model_cli.py`
  — **18 passed** (18 new model-CLI tests)
- Full suite: `.venv/bin/python -m pytest -q`
  — **591 passed** (after Milestone 13 Task 13.2; previously **573 passed**
  after Task 13.1, **570 passed** after Milestones 10-12, **543 passed** after
  Milestones 7-9, and **480 passed** after Milestone 6)
- Published-baseline verification (2026-12-27): isolated `git archive` of
  `f8d7c22` in `/tmp/opencode/published-f8d7c22` ran the full suite —
  **573 passed**. Current local working-tree suite — **591 passed** — verified
  again during the documentation-only reconciliation; difference is the 18
  uncommitted Task 13.2 CLI tests. Remote raw copies of the five project-memory
  files matched `HEAD:f8d7c22` hashes; original `data/sentinel_lens.db` SHA-256
  remained `5051af3abe4d5b415663a4a1a47225791ae7237c5fa9fef7dd9bfb1c875ff994`.
- Breakdown:
  - generator: 16
  - ingestion/validation: 10
  - SQLite storage/model outputs/label filters: 34
  - importer integration: 2
  - canonical CSV export: 9
  - dashboard query helpers/model outputs/evaluation/time-series/label filters: 27
  - dashboard time-series analytics/UI charts: 10
  - evaluation-label explorer: 5
  - dashboard model-run controls: 3
  - model-run CLI: 18
  - stream upload/import adapter: 15
  - dashboard UI/model outputs/evaluation/explanations: 33
  - feature engineering/hardening: 53
  - feature splitting: 16
  - Isolation Forest training: 40
  - anomaly predictions/scores: 16
  - model artifacts/metadata: 43
  - model pipeline integration: 15
  - evaluation metrics/reports: 15
  - local Ollama explanations: 53
  - local synthetic demo web application: 95
  - telemetry migrations/collection/privacy/resources/CLI: 30
  - Playwright QA integration/analysis/CLI: 10
  - QA reports/trends/explanations/dashboard/CLI: 23

## Database status

- Local database `data/sentinel_lens.db` (ignored by Git):
  - 5,000 telemetry events
  - 5,000 evaluation labels
  - 250 injected anomaly labels
  - `model_runs`: 0 rows
  - `model_predictions`: 0 rows
  - New model-output tables were created additively; existing telemetry and
    evaluation-label data were preserved.
- Dashboard and pipeline tests use isolated temporary SQLite databases under
  pytest `tmp_path`; no test data was imported into the project database.
- The Task 3.5 smoke test used a temporary copy under `/tmp/opencode`.
- The Milestone 4 evaluation smoke test used a temporary copy under
  `/tmp/opencode`; evaluation results are calculated on demand and are not
  stored in the database.
- The Milestone 5 Ollama smoke test used a fresh temporary copy at
  `/tmp/opencode/sentinel_m5_smoke.db`; generated explanations are not stored
  in the database. The original local database remains at 5,000 events, 5,000
  labels, and 0 model runs.
- The real `app.py` verification read the existing project database.
- The Milestone 6 demo app is fully in-memory/in-process and never opens or
  writes `data/sentinel_lens.db`. A post-smoke check confirmed the original
  database remains at 5,000 telemetry events, 5,000 evaluation labels, 0 model
  runs, and 0 model predictions.
- Milestones 7-9 tests use isolated temporary databases. The live CLI smoke
  used `/tmp/opencode/sentinel_m7_m9_smoke` and a copy of the local database:
  the copy migrated to schema version 3 while preserving 5,000 telemetry events
  and 5,000 labels; collected/QA tables started empty. Original
  `data/sentinel_lens.db` remained untouched (`sha256
  5051af3abe4d5b415663a4a1a47225791ae7237c5fa9fef7dd9bfb1c875ff994`, 5,000
  events/5,000 labels/0 model runs/0 predictions).
- Milestones 10-12 tests use isolated pytest `tmp_path` databases. The smoke
  used `/tmp/opencode/m10-smoke` and a copy of the local database; the
  original `data/sentinel_lens.db` hash and mtime stayed unchanged (`sha256
  5051af3abe4d5b415663a4a1a47225791ae7237c5fa9fef7dd9bfb1c875ff994`, 5,000
  events/5,000 labels/0 model runs/0 predictions).
- Milestone 13 Task 13.1 tests use isolated pytest `tmp_path` databases and
  did not touch `data/sentinel_lens.db`. Milestone 13 Task 13.2 tests likewise
  use isolated `tmp_path` databases, and its CLI smoke ran against
  `/tmp/opencode/m13-cli-smoke/copy.db`; the original
  `data/sentinel_lens.db` SHA-256 remained
  `5051af3abe4d5b415663a4a1a47225791ae7237c5fa9fef7dd9bfb1c875ff994`.

## Git commit and push status

- Repository: <https://github.com/Stephenpaps/SentinelLens>
- Visibility: Public
- Current branch: `main`, tracking `origin/main`
- HEAD: `f8d7c22` (`Add CSV export, time-series charts, label explorer, model
  controls, and plain-language README`)
- Remote `origin/main`: `f8d7c22`
- Milestones 10-12 and Milestone 13 Task 13.1 changes were committed and
  pushed to `origin/main` on 2026-12-27 as `f8d7c22` following explicit user
  approval:
  - modified `AGENTS.md`, `PROJECT_STATUS.md`, `README.md`,
    `docs/SESSION_HANDOVER.md`, `docs/learning_journal.md`,
    `src/data/storage.py`, `src/dashboard/queries.py`,
    `src/dashboard/ui.py`, `tests/test_storage.py`,
    `tests/test_dashboard_queries.py`, `tests/test_qa_reports.py`
  - new `src/data/export.py`, `tests/test_data_export.py`,
    `tests/test_dashboard_analytics.py`, `tests/test_label_explorer.py`,
    `tests/test_model_run_controls.py`
  - README was rewritten as a shorter plain-language guide for non-technical
    readers while retaining a technical reference section.
  - No force-push or history rewrite.
- Milestone 13 Task 13.2 changes were **committed and pushed** on 2026-12-27
  following explicit user approval:
  - new `src/models/cli.py`, `src/models/__main__.py`,
    `tests/test_model_cli.py`
  - documentation updates in `README.md`, `PROJECT_STATUS.md`, `AGENTS.md`,
    `docs/SESSION_HANDOVER.md`, `docs/learning_journal.md`.
- Milestone 13 Task 13.3 changes were **committed and pushed** on 2026-12-27
  following explicit user approval:
  - new `tests/test_model_run_parity.py` (3 tests; no production code changed)
  - documentation updates in `README.md`, `PROJECT_STATUS.md`, `AGENTS.md`,
    `docs/SESSION_HANDOVER.md`, `docs/learning_journal.md`,
    `docs/SENTINELLENS_MASTER_BLUEPRINT.md`.
- The 2026-12-27 documentation-only reconciliation was also **committed and
  pushed** following explicit owner approval:
  - new `docs/SENTINELLENS_MASTER_BLUEPRINT.md`
  - updated `AGENTS.md`, `PROJECT_STATUS.md`, `README.md`,
    `docs/SESSION_HANDOVER.md`, `docs/learning_journal.md`.
  - No application code, dependency, schema, or database was changed by the
    documentation reconciliation.
  - Published on `origin/main` in commit `52c24d6`
    (`52c24d6b820a5024a557a1f3776bcc00fab20c3c`) on 2026-12-27.
- All pending changes through Task 3.3 were committed and pushed to
  `origin/main` (`6285bfb`) following Task 3.3 verification, as explicitly
  approved by the project owner.
- Task 3.4, Task 3.5, and Milestones 4-9 changes are committed and pushed to
  `origin/main` on 2026-12-24 following explicit user approval after 543 tests
  passed and the dashboard opened without browser errors:
  - modified `AGENTS.md`, `PROJECT_STATUS.md`, `README.md`,
    `docs/SESSION_HANDOVER.md`, `docs/learning_journal.md`,
    `requirements.txt`, `src/data/storage.py`, `src/dashboard/queries.py`,
    `src/dashboard/ui.py`, `src/models/__init__.py`, `src/llm/__init__.py`,
    `src/reports/__init__.py`, `tests/test_storage.py`,
    `tests/test_dashboard_queries.py`, `tests/test_dashboard_ui.py`
  - new `src/models/artifacts.py`, `src/models/pipeline.py`,
    `src/evaluation/__init__.py`, `src/evaluation/metrics.py`,
    `src/llm/client.py`, `src/llm/explanations.py`, `src/llm/models.py`,
    `src/llm/prompts.py`, `src/demo_app/` (`__init__.py`, `__main__.py`,
    `data.py`, `instrumentation.py`, `server.py`, `state.py`, `views.py`),
    `src/data/migrations.py`, `src/collection/` (`__init__.py`, `collector.py`,
    `resources.py`, `__main__.py`), `src/qa/` (`__init__.py`,
    `playwright_runner.py`, `analysis.py`, `__main__.py`), `src/reports/`
    (`models.py`, `rendering.py`, `explanations.py`, `__main__.py`),
    `tests/test_model_artifacts.py`, `tests/test_model_pipeline.py`,
    `tests/test_evaluation.py`, `tests/test_llm_explanations.py`,
    `tests/test_demo_app.py`, `tests/test_telemetry_collection.py`,
    `tests/test_qa_integration.py`, `tests/test_qa_reports.py`
- Inspect `git log -1` and `git status` for the current commit hash and working
  tree. Never force-push or rewrite published history.

## Errors and unresolved issues

- No test or implementation failures remain after Milestones 10-12 and
  Milestone 13 Tasks 13.1–13.3; full local suite **594 passed** on 2026-12-27
  and isolated published `f8d7c22` suite **573 passed**. Task 13.3 found no
  production parity gap, so no production fix was needed.
- Roadmap/project-memory inconsistency found and reconciled on 2026-12-27:
  documents previously stopped at M13/M14 undefined and lacked the approved
  M13.3 + M14–M19 roadmap, central blueprint, 18-field handover contract, and
  explicit task-level approval/Git handover protocol. Documentation fixes and
  Tasks 13.2/13.3 were committed/pushed on 2026-12-27 following explicit owner
  approval; published suite is now **594 passed**.
- Baseline history: the roadmap request cited 97 tests (before the
  upload-message follow-up), verification confirmed 103, Task 3.1 added 35 for
  138, Task 3.2 added 74 for 212, Task 3.3 added 16 for 228, Task 3.4 added 43
  for 271, Task 3.5 added 35 for 306, Milestone 4 added 19 for 325, Milestone 5
  added 60 (53 LLM tests plus 7 dashboard UI tests) for 385, Milestone 6
  added 95 demo-app tests for 480, Milestones 7-9 added 63
  collection/QA/report tests for 543, Milestones 10-12 added 27
  export/analytics/label-explorer tests for 570, Milestone 13 Task 13.1 added 3
  model-run-control tests for 573, Milestone 13 Task 13.2 added 18
  model-CLI tests for 591, and Milestone 13 Task 13.3 added 3 parity tests
  for a current total of 594.
  Documentation records the verified current count and earlier baselines.
- During Milestone 10 testing, initial assertions compared file text read with
  universal-newline translation against in-memory CSV text containing `\r\n`;
  tests were corrected to read raw bytes decoded as UTF-8 (`read_bytes()
  .decode("utf-8")`). No production behavior changed.
- During Milestone 11 testing, `TelemetrySeriesPoint` initially accepted a
  non-whole-hour canonical timestamp (`:30:00Z`); validation was tightened to
  require minute/second/microsecond zero.
- During Milestone 12, the existing `tests/test_qa_reports.py` whole-dashboard
  privacy assertion failed because label explorer now legitimately displays
  label values. The test was scoped as documented above; no other existing
  tests changed expectations except additive filter tests.
- During Task 2.3 a cleanup edit briefly removed `LABEL_COLUMNS`, which is used
  by the upload help text; it was restored and the full suite re-run.
- Endpoint, HTTP method, and status-code metadata now exist only as nullable
  stored request metadata via additive migrations; the approved ML feature set
  remains the five numeric telemetry measurements. Collected response times
  use a 0.001 ms floor for existing constraints; resource samples are
  best-effort with 0.0 fallbacks. Playwright QA needs an installed
  Chrome/Chromium or Playwright browser, and the default suite targets only the
  local loopback demo app. Report thresholds are deterministic heuristics and
  Ollama explanations remain unverified, read-only, and limited to report
  evidence with labels/raw test errors excluded.
- Known dashboard limitations: local-only with no authentication; canonical
  CSV export exports full tables only (no export filters) and excludes
  collected request metadata/labels from telemetry; time-series charts cover
  only populated UTC hour/day buckets (no gap fill, no sub-hour granularity,
  no aggregate CSV export); the label explorer is read-only with event-ID
  substring/exact anomaly-type/status filters and page sizes 10-100 (default
  50). Evaluation false-positive/false-negative tables preview at most 50 cases
  each, and evaluation results are computed on demand rather than persisted.
- Current ML/explanation limitations: Milestones 3-5 provide feature
  preparation, training, event-aligned predictions/scores, local artifact
  persistence, database-backed model-output storage/pipeline, separate dashboard
  model-output display/trigger, label-safe evaluation reporting (precision,
  recall, F1, confusion matrix, false positives, false negatives), and local
  grounded Ollama explanations. Training and prediction still never read labels,
  and explanation evidence never reads labels. `contamination` and
  `max_samples` remain fixed at `auto` and must not be tuned using evaluation
  labels. The chronological split relies on the input matrix preserving
  timestamp/event-ID order from the database query. The dashboard model-output
  section displays at most the latest 200 runs, previews the first 50
  predictions of the selected run, and previews the first 50 false positives
  and 50 false negatives. Its run controls configure trees (1-500), random
  state (0-2^32-1), and split fraction (0.50-0.95) for the next new run only;
  stored runs remain immutable. `python -m src.models` provides the same
  label-free pipeline from the command line with the same bounded
  configuration, an existing-database-file check, a minimum three-event check,
  and a stored-run summary; `max_samples`/`contamination` remain fixed at
  `auto` there too.
  Artifacts use joblib/pickle serialization and must only be loaded from
  trusted local sources; schema versioning is version 1 and scikit-learn
  version compatibility is recorded in metadata but not auto-migrated.
- Ollama explanations are unverified generated text and may be incomplete or
  incorrect. They are not persisted, cover at most 5 predicted anomalies by
  default (hard max 20), require at least one predicted anomaly and a locally
  available Ollama model, and use CPU inference measured at ~273 seconds for 3
  anomalies with `qwen3:8b` (default timeout 600 seconds).
- The Milestone 6 demo web application remains a local synthetic teaching demo:
  fixed synthetic accounts, in-memory state/observations reset on restart, and
  loopback binding only; it remains independent from SQLite/dashboard code.
  Milestones 7-9 add separate collector/QA/report modules and an additive schema
  (schema version 3) with nullable request metadata and QA run/result tables;
  collected/QA data is local synthetic data only.
- Demo app implementation notes: use only `http.server`/standard library; never
  collect or store raw paths, query strings, form data, headers, cookies,
  tokens, passwords, usernames, profile text, or search terms; observations
  contain only allowed route label, allowed method, status code, duration, and
  UTC timestamp in a bounded in-memory deque (500); responses close
  connections; keep demo code independent from SentinelLens layers.

## Exact next task

Milestones 10-12 and Milestone 13 Task 13.1 were committed/pushed to
`origin/main` (`f8d7c22`) on 2026-12-27 following explicit approval. Milestone
13 Task 13.2 (`src/models/cli.py`, `src/models/__main__.py`,
`tests/test_model_cli.py`, and documentation updates) is implemented and
verified through **591 passed** tests and the `/tmp/opencode/m13-cli-smoke`
copy smoke check, and committed/pushed on 2026-12-27 following explicit owner
approval. Task 13.3 parity tests are implemented and verified through
**594 passed** tests and the `/tmp/opencode/m133-smoke` copy smoke check, and
likewise committed/pushed. The 2026-12-27 documentation reconciliation (master
blueprint + project memory) is included in the same publication.

**Exact next unstarted task:** **Milestone 14 Task 14.1 — Application identity
and registration**. **Entry point:** read Task 14.1 in
`docs/SENTINELLENS_MASTER_BLUEPRINT.md`; inspect `src/data/storage.py`,
`src/data/ingestion.py`, and existing test/database conventions; baseline
command `.venv/bin/python -m pytest -q`. Prepare a plan and wait for explicit
project-owner approval before editing code. Milestones 14–19 are not
implemented.

## Next OpenCode action

1. Read `AGENTS.md`, `docs/SENTINELLENS_MASTER_BLUEPRINT.md`,
   `PROJECT_STATUS.md`, `docs/SESSION_HANDOVER.md`, and
   `docs/learning_journal.md`; inspect `git status`, `git diff`, local HEAD, and
   remote `origin/main` before making changes.
2. Do not start Task 14.1 or any Milestone 14–19 task without explicit
   task-level owner approval. Await owner approval before any future
   commit/push.
3. Never force-push or rewrite history; never modify
   `data/sentinel_lens.db` during smoke tests (use `/tmp/opencode` copies).
4. For verification, run `.venv/bin/python -m pytest -q`, `git diff --check`,
   and `git status --short`; update the 18-field handover control panel after
   every commit/push.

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
  labels. Local artifact/metadata persistence exists in Task 3.4; database
  model-output storage and dashboard integration exist in Task 3.5. Label-safe
  evaluation exists separately in `src/evaluation` and compares stored
  predictions with stored labels only at reporting time; evaluation code must
  not mutate telemetry, labels, runs, or predictions, and training/prediction
  code must never import evaluation labels or metrics. Model runs/predictions
  use separate tables, `insert_model_run()` is idempotent for identical replays
  and rejects conflicts, and `run_isolation_forest_pipeline()` never reads
  labels.
- Evaluation aligns predictions and labels by event ID, excludes predictions
  without labels and labels without predictions with explicit counts, and
  represents undefined precision/recall/F1 as `None`/`N/A`. Confusion matrix and
  false-positive/false-negative details belong only in evaluation reports, not
  in telemetry or model-input queries.
- Model artifacts live in a caller-provided directory with `model.joblib`
  (joblib-serialized fitted estimator) and versioned `metadata.json` (schema
  version 1). Save/load must validate metadata, feature order, config, training
  row count, checksum, estimator type/params, and feature count. Only load
  trusted local artifacts because joblib/pickle can execute code. Any schema or
  format change must update the version and docs.
- The approved scikit-learn dependency is `scikit-learn>=1.8,<2.0`; do not add
  further dependencies without explanation and approval. joblib 1.6.0 is
  already installed as its transitive dependency and is used for artifact
  serialization.
- Request metadata and test-run fields exist only through versioned additive
  migrations (v2/v3) and remain nullable; do not change schema ad hoc. The
  approved ML feature set remains the five numeric telemetry measurements.
- SQLite remains the canonical database; CSV import/export remains supported,
  and historical rows keep NULL metadata.
- Preserve backward compatibility wherever possible through additive,
  versioned migrations tracked in `schema_migrations`.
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
- Milestone 5 explanation decisions: `src/llm/` is separate from training,
  prediction, and evaluation; `OllamaClient` accepts only local hosts
  (`localhost`, `127.0.0.1`, `::1`) on `/api/generate`, uses standard-library
  HTTP/JSON with no Ollama Python package, `think=False`, `temperature=0`,
  non-streaming requests, structured JSON schema, default model `qwen3:8b`, and
  default timeout 600 seconds. Evidence reads only stored telemetry/model
  runs/predictions, selects top predicted anomalies by descending stored score
  (default 5, max 20), never reads evaluation labels, and never mutates stored
  outputs. Response JSON must contain exactly `summary`, `hypotheses`, and
  `recommendations`. Explanations are unverified, not persisted, and displayed
  separately from observed evidence; Ollama unavailable/timeout/malformed/HTTP
  errors are mapped to specific `OllamaError` subclasses and shown gracefully.
- Do not commit or push automatically; never force-push or rewrite history.
  Commit/push approval was granted for Task 3.3 and then explicitly for Task
  3.4, Task 3.5, and Milestones 4-9 on 2026-12-24 after verification.
- Milestone 6 demo-app decisions: `src/demo_app/` stays independent from
  SentinelLens storage/dashboard/ML/evaluation/LLM layers and uses only the
  standard library; all accounts, password hashes, sessions, profile edits,
  catalog content, and in-app request observations are in-memory synthetic
  data that reset on restart (persistence is through the separate
  `src/collection/` subscriber); the server binds only to `127.0.0.1` or
  `localhost`; HTML is escaped; sessions are opaque HttpOnly cookies with
  TTL/cap; state-changing requests require CSRF tokens and responses send
  security headers and close connections; instrumentation accepts only a fixed
  route-label allow-list and allowed HTTP methods/statuses/durations and never
  stores raw request content or credentials.
- Milestones 7-9 decisions: schema changes only through versioned additive
  migrations tracked in `schema_migrations` (v1 baseline, v2 nullable request
  metadata columns + indexes, v3 `test_runs`/`test_results` tables + indexes);
  historical rows keep NULL metadata and CSV import remains compatible. The
  demo app stays independent while `src/collection/` subscribes to
  `RequestInstrumentation`, buffers/flushes rows (default batch 50), validates
  active test-run association, uses a 0.001 ms duration floor, volume 1, error
  count 1 for status >= 400, and clamped local process resource samples with
  0.0 fallbacks; never stores credentials/cookies/usernames/paths/queries/
  profile text/search terms. `src/qa/` runs Playwright against a temporary
  loopback demo server/collector per run with unique `qa-...` run IDs, isolated
  browser contexts, stored individual/suite results, infrastructure failures as
  status `error`, deterministic analysis thresholds (error rate >= 20%,
  regression >= 1.5x and >= 5 ms, improvement <= 0.67x and <= -5 ms, error-rate
  delta >= 10 percentage points, volume >= 2x with baseline >= 5 requests, plus
  missing telemetry/failed tests/HTTP 4xx-5xx/status changes/run-error),
  default baseline newest prior passed run, and chronological trends.
  `src/reports/` is deterministic Markdown/JSON reporting/trends plus optional
  read-only local Ollama explanations grounded only in report evidence (labels
  and raw test errors excluded, strict JSON parsing, unverified marking, no
  database writes).
- Milestones 10-12 decisions: canonical CSV export uses exact
  `TELEMETRY_COLUMNS`/`LABEL_COLUMNS` headers in separate files, excludes
  collected request metadata and labels from telemetry export, is read-only
  against SQLite, writes UTF-8 atomically via temp file + `os.replace`, and
  rejects directory targets; the CLI requires at least one output and rejects
  missing databases without creating them. Time-series aggregation uses only
  filtered telemetry (never labels), UTC whole-hour/day bucket starts, returns
  populated buckets only, and exposes event count, rounded average response
  time, total errors, error-event count, and total request volume. Label
  explorer queries remain label-only and parameterized/escaped, normalize
  blank filter strings to `None`, validate filter types, and never join labels
  to telemetry or QA report tables; labels remain evaluation-only and never
  model inputs.
- Milestone 13 Task 13.1 decisions: the dashboard exposes only trees (1-500,
  default 100), random state (0-2^32-1, default 42), and chronological
  training split fraction (0.50-0.95, default 0.80); `max_samples` and
  `contamination` stay fixed at `auto` so they are not tuned using evaluation
  labels. Configuration applies only to the next new run, stored runs remain
  immutable, and training/prediction continue to read telemetry only.
- Milestone 13 Task 13.2 decisions: `python -m src.models` reuses
  `run_isolation_forest_pipeline()` and enforces the same dashboard bounds for
  trees (1-500), random state (0-2^32-1), and split fraction (0.50-0.95);
  `max_samples`/`contamination` stay fixed at `auto`. The CLI requires an
  existing database file with at least three stored events (never creates a
  database), reads telemetry only (never labels), supports optional
  `--run-id` (default UTC `cli-<timestamp>`) and `--created-at` for
  reproducible replays, and prints a stored-run summary; identical replay is
  idempotent and conflicting settings for an existing run ID are rejected.
