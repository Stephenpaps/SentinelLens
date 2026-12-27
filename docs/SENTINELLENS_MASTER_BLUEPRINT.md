# SentinelLens Master Blueprint

**Document role:** central product blueprint and authoritative roadmap for
SentinelLens (Milestones 0–19), architecture, acceptance criteria, approval
protocol, and handover/Git rules.

**Last updated:** 2026-12-27

**Repository:** <https://github.com/Stephenpaps/SentinelLens>

**Status authority:** this document defines the approved planning baseline.
Implementation status, verification evidence, and current Git publication state
live in `PROJECT_STATUS.md` and `docs/SESSION_HANDOVER.md`. Planning a task does
not approve implementing it.

## 1. Product vision

SentinelLens is a local, privacy-conscious software QA monitoring application.
It demonstrates an end-to-end monitoring workflow using synthetic or explicitly
authorized local applications:

1. Generate or collect privacy-safe application telemetry.
2. Validate and store telemetry in local SQLite while keeping evaluation labels
   separate.
3. Detect unusual behaviour with machine learning (Isolation Forest) and, in
   later milestones, endpoint-specific historical baselines.
4. Evaluate detection quality against ground-truth labels only at reporting
   time.
5. Optionally explain evidence with a local Ollama model; explanations are
   generated text, never verified fact and never predictors.
6. Run Playwright QA checks and produce deterministic reports and trends.
7. In later milestones, register multiple applications, manage collector
   lifecycles, view live monitoring, raise alerts, and complete release
   readiness.

Everything remains local by default. No cloud account, API key, real user data,
or production system is required.

## 2. Architecture principles

- **SQLite is canonical.** Generated CSVs, uploads, and exports support
  interchange; SQLite is the source of truth.
- **CSV import and export remain supported.** Canonical exports must stay
  round-trippable with the importer.
- **Evaluation labels stay isolated.** Ground-truth labels (`is_anomaly`,
  `anomaly_type`) never enter model features, training, prediction, alert
  evidence, or LLM evidence/prompts. Labels are used only in evaluation and the
  dedicated label explorer.
- **ML detects; Ollama explains.** Isolation Forest and other approved ML
  components detect anomalies. Ollama explains evidence and never decides or
  overrides anomaly predictions or scores.
- **Monitoring scope is explicit.** Monitor only the user's own demo
  applications or explicitly authorized environments. Use synthetic data for
  development and tests.
- **Privacy-safe telemetry only.** Never store passwords, tokens, cookies,
  personal information, raw search queries, raw paths, form data, profile
  contents, or credentials.
- **Additive, versioned migrations only.** Schema changes require reviewed,
  tested migrations tracked by `schema_migrations`; historical data must be
  preserved.
- **Modular and independently testable components.** CLI, dashboard, storage,
  collectors, services, and reporting remain decoupled.
- **Avoid unnecessary dependencies.** New libraries require an explanation and
  owner approval. Prefer standard library and existing dependencies.
- **Local inference and operation first.** External notification integrations
  require separate explicit approval.
- **No label-tuned configuration.** `max_samples` and `contamination` stay
  fixed at `auto` unless a separately approved, documented change is made.
- **No silent ML changes.** Existing Isolation Forest features and behaviour
  are not changed implicitly by later milestones; architectural changes require
  comparison of alternatives and explicit approval.

## 3. Target architecture and component responsibilities

```text
User demo apps / manually uploaded CSV / synthetic generator
        │
        ├── Application registry + monitoring lifecycle (M14–M15)
        │
        ▼
Privacy-safe collector / ingestion / validation
        │
        ▼
SQLite canonical database (schema_migrations)
  ├── telemetry_events (+ application association, M14)
  ├── evaluation_labels (evaluation only)
  ├── model_runs / model_predictions
  ├── test_runs / test_results
  ├── applications / monitoring configs (M14–M15)
  └── alerts (M18, additive migration)
        │
        ├── Query/analytics layer (bounded live queries, time series, labels)
        │        │
        │        ├── Streamlit dashboard (monitoring, models, QA, alerts)
        │        ├── CLI tools (export, model runs, reporting, future controls)
        │        └── Deterministic reports/trends
        │
        ├── Detection
        │        ├── Approved Isolation Forest pipeline (unchanged features)
        │        └── Endpoint/method historical baselines (M17)
        │
        ├── Evaluation (labels only at reporting time)
        ├── Local Ollama explanations (evidence only, unverified)
        └── Alert generation / local notifications (M18)
```

### Component responsibilities

| Component | Responsibility |
|---|---|
| `src/data/` | Synthetic generation, CSV ingestion/validation, SQLite storage, additive migrations, importer, canonical CSV export |
| `src/features/` | Approved numeric feature preparation and deterministic chronological splitting |
| `src/models/` | Isolation Forest configuration/training, predictions, artifacts, pipeline, model-run CLI |
| `src/evaluation/` | Label-safe evaluation metrics/reports, labels used only at reporting time |
| `src/llm/` | Local-only Ollama client, grounded evidence/prompt building, strict response parsing, unverified explanations |
| `src/dashboard/` | Read-only query helpers, filters, analytics, Streamlit UI |
| `src/demo_app/` | Independent loopback-only synthetic demo web application with privacy-safe instrumentation |
| `src/collection/` | Privacy-safe collector mapping request observations to telemetry rows, resource sampling, CLI runner |
| `src/qa/` | Playwright runner, test-run correlation, summaries/comparison/patterns/trends |
| `src/reports/` | Deterministic Markdown/JSON reports, trends, optional local Ollama report explanations |
| `src/applications/` (M14, planned) | Application identity, validation, registry access, isolation helpers |
| `src/monitoring/` (M15, planned) | Monitoring configuration model and collector lifecycle services |
| `src/baselines/` (M17, planned) | Endpoint/method historical baseline calculation and analysis |
| `src/alerts/` (M18, planned) | Alert rules/evidence, severity, deduplication, lifecycle, notifications |
| `docs/SENTINELLENS_MASTER_BLUEPRINT.md` | Authoritative product vision, roadmap M0–M19, acceptance rules, approval/handover protocol |

## 4. Data flow

1. **Telemetry in:** synthetic generator, CSV upload, or privacy-safe collector
   produces telemetry. Identity/application metadata is attached only through an
   approved registry association.
2. **Validation and storage:** ingestion validates headers, rows, timestamps,
   and duplicates; storage writes to SQLite via short-lived transactions.
3. **Model path:** approved feature preparation reads telemetry only → chronological
   split → Isolation Forest training → event-aligned predictions/scores stored
   with run metadata. Labels are never read.
4. **Baseline path (M17):** telemetry with endpoint/method metadata is compared
   against endpoint-specific historical baselines; outputs remain separate from
   the existing Isolation Forest unless an approved change says otherwise.
5. **Evaluation path:** stored predictions and stored labels are aligned by
   event ID only when evaluation is requested. Undefined metrics are shown as
   `N/A`; results are not persisted unless a later approved task adds that.
6. **Explanation path:** evidence builder reads telemetry and model outputs
   (never labels) → local Ollama response is strictly parsed and marked
   unverified; it never writes predictions or alerts as facts.
7. **QA/report path:** Playwright runs synthetic demo flows, collects
   privacy-safe telemetry associated with test-run IDs, analyzes results, and
   renders deterministic reports/trends.
8. **Alert path (M18):** approved detection/baseline evidence generates
   deduplicated alerts with severity and evidence references; alerts are stored
   and shown locally; external notifications are separately approval-gated.

## 5. Full milestone roadmap M0–M19

Status legend:

- **Published/complete:** implemented, verified, committed and pushed.
- **Complete locally (uncommitted):** implemented and verified in the working
  tree but not yet committed/pushed; requires owner approval.
- **Planned/not started:** approved roadmap baseline; implementation requires
  explicit task approval.

| Milestone | Name | Status |
|---|---|---|
| M0 | Project foundation | Published/complete |
| M1 | Telemetry ingestion and SQLite storage | Published/complete |
| M2 | Streamlit dashboard and CSV import | Published/complete |
| M3 | Isolation Forest anomaly detection | Published/complete |
| M4 | Machine learning evaluation | Published/complete |
| M5 | Local Ollama explanations | Published/complete |
| M6 | Local synthetic demo web application | Published/complete |
| M7 | Automatic telemetry collection and database migrations | Published/complete |
| M8 | Playwright QA integration | Published/complete |
| M9 | QA intelligence and reporting | Published/complete |
| M10 | Canonical CSV export | Published/complete (`f8d7c22`, 2026-12-27) |
| M11 | Telemetry time-series analytics | Published/complete (`f8d7c22`, 2026-12-27) |
| M12 | Evaluation-label explorer | Published/complete (`f8d7c22`, 2026-12-27) |
| M13 | Configurable and reproducible model runs | Published/complete (13.1–13.3, 2026-12-27) |
| M14 | Application registration and monitoring lifecycle | Planned/not started |
| M15 | Monitoring lifecycle and configuration | Planned/not started |
| M16 | Live monitoring dashboard | Planned/not started |
| M17 | Endpoint-specific baselines and anomaly intelligence | Planned/not started |
| M18 | Alerting and anomaly notifications | Planned/not started |
| M19 | End-to-end integration and release readiness | Planned/not started |

### Published-baseline note (2026-12-27)

Published `origin/main` at `f8d7c22` contains Milestones 0–12 and Milestone 13
Task 13.1, verified by an archived `f8d7c22` test run at **573 passed**. The
published `PROJECT_STATUS.md` at that commit lists Task 13.2 as pending/next.

Tasks 13.2 (18 CLI tests) and 13.3 (3 parity tests) were subsequently
implemented, verified at **594 passed**, and committed/pushed to `main` on
2026-12-27 following explicit owner approval. Milestones 14–19 are not
implemented.

## 6. Milestone 0–12 — delivered history

The following summarizes delivered scope. Detailed task-level implementation
history remains in `PROJECT_STATUS.md` and `docs/SESSION_HANDOVER.md`.

- **M0 — Project foundation / baseline preservation:** preserved existing
  generator/tests, inspected repository baseline, reviewed/extended
  `.gitignore`, established documentation and GitHub publication preparation.
- **M1 — Telemetry ingestion and SQLite storage:** synthetic generator with
  fixed-seed reproducibility and injected anomaly types; CSV validation and
  ingestion; separate evaluation-label handling; SQLite storage with foreign-key
  protection; duplicate-safe importer; tests.
- **M2 — Streamlit dashboard and CSV import:** Task 2.1 read-only query layer;
  Task 2.2 Streamlit-free stream upload adapter; Task 2.3 Streamlit UI shell
  with overview, telemetry filters/pagination, and separate CSV uploaders.
- **M3 — Isolation Forest anomaly detection:** Task 3.1 feature engineering;
  Task 3.2 deterministic chronological splitting and Isolation Forest training;
  Task 3.3 prediction/scores; Task 3.4 local artifacts/metadata; Task 3.5
  database-backed pipeline and dashboard model outputs.
- **M4 — Machine learning evaluation:** label-safe precision, recall, F1,
  confusion matrix, false positives/negatives; labels aligned only at reporting
  time.
- **M5 — Local Ollama explanations:** local-only grounded evidence/prompts,
  strict JSON parsing, unverified explanations, graceful failure handling;
  labels excluded and explanations not persisted.
- **M6 — Local synthetic demo web application:** independent loopback-only
  standard-library HTTP app with synthetic accounts/sessions, login, dashboard,
  profile, search, CSRF/security headers, privacy-safe instrumentation.
- **M7 — Automatic telemetry collection and database migrations:** additive
  versioned migrations v1–v3, nullable request metadata and QA tables,
  privacy-safe collector with buffering/active-run association/resource
  sampling.
- **M8 — Playwright QA integration:** Python Playwright runner, temporary demo
  server/collector per run, unique run IDs, correlated telemetry, stored
  per-case/suite results, summaries/comparison/patterns/trends.
- **M9 — QA intelligence and reporting:** deterministic Markdown/JSON reports
  and trends, dashboard downloads, optional local Ollama report explanations
  grounded in report evidence only (labels/raw test errors excluded).
- **M10 — Canonical CSV export:** exact canonical headers, separate
  telemetry/label files, atomic UTF-8 writes, read-only SQLite access, CLI and
  dashboard downloads; collected metadata/labels excluded from telemetry
  export.
- **M11 — Telemetry time-series analytics:** deterministic UTC hourly/daily
  telemetry buckets and three dashboard line charts with interval selector;
  telemetry-only.
- **M12 — Evaluation-label explorer:** optional parameterized/escaped event-ID,
  anomaly-status, and anomaly-type filters with pagination in a separate
  label-only dashboard table.

## 7. Milestone 13 — Configurable and reproducible model runs

### Task 13.1 — Dashboard model-run configuration controls

**Status:** Complete and published (`f8d7c22`).

**Delivered:** bounded dashboard controls for trees (1–500, default 100),
random state (0–2^32−1, default 42), and chronological split fraction
(0.50–0.95, default 0.80); `max_samples` and `contamination` fixed at `auto`;
stored run metadata records configuration; stored runs immutable; labels never
read.

### Task 13.2 — Model-run CLI

**Status:** Complete and published (committed/pushed 2026-12-27 following
explicit owner approval; cumulative suite **594 passed**).

**Purpose:** expose the same label-free model pipeline as an offline CLI.

**Defined scope:**
- Create `python -m src.models` entry point.
- Reuse existing `run_isolation_forest_pipeline()` and
  `IsolationForestConfig`.
- Support validated configuration arguments matching dashboard bounds.
- Require an existing database file (never create one) with sufficient
  telemetry.
- Print a stored-run summary.
- Preserve label separation (`max_samples`/`contamination` fixed `auto`).
- Add CLI tests and regression tests.

**Local implementation evidence:** `src/models/cli.py`,
`src/models/__main__.py`, `tests/test_model_cli.py` (18 tests); CLI smoke on a
database copy under `/tmp/opencode/m13-cli-smoke` stored a run with 12 trees,
random state 9, split 0.70, 3,500 training rows, 1,500 predictions, 162
predicted anomalies, and left the original database untouched. Full suite:
591 passed.

**Acceptance criteria:**
- [x] CLI parses and validates `--db`, `--run-id`, `--created-at`,
  `--n-estimators`/`--trees`, `--random-state`, `--train-fraction`.
- [x] Out-of-range/non-finite values fail with exit code 2 before DB mutation.
- [x] Missing/directory DB paths fail without creating a database.
- [x] Fewer than three telemetry events fail clearly.
- [x] Pipeline executes without reading evaluation labels.
- [x] Stored run metadata and summary reflect requested configuration and
  `auto` guardrails.
- [x] Labels/events in test databases remain unchanged; original local DB hash
  unchanged.
- [x] Focused tests (18) and full suite (591) pass; docs updated.
- [x] Owner approval to commit/push (granted 2026-12-27; committed/pushed).

### Task 13.3 — Reproducibility and configuration parity

**Status:** Complete and published (committed/pushed 2026-12-27 following
explicit owner approval; **594 passed**). No production-code changes were
required: inspection found no parity gap.

- **Purpose:** prove dashboard and CLI use the same pipeline/configuration
  semantics and produce reproducible, immutable model runs, and document how to
  compare runs.
- **Scope completed:** parity and regression tests plus documentation; verified
  dashboard and CLI call the same pipeline; verified identical configurations
  produce deterministic identical results; verified new configuration changes
  affect only new runs; verified previously stored runs remain immutable;
  documented model-run comparison. The approved model feature set,
  `max_samples`, and `contamination` semantics were not changed, and no
  production gap was found.
- **Dependencies:** Task 13.2 local implementation.
- **Files changed:** new `tests/test_model_run_parity.py` (3 tests), plus
  documentation updates in `AGENTS.md`, `PROJECT_STATUS.md`, `README.md`,
  `docs/SESSION_HANDOVER.md`, `docs/learning_journal.md`, and this blueprint.
  Production files (`src/models/pipeline.py`, `src/models/cli.py`,
  `src/dashboard/ui.py`) were inspected only and not modified.
- **Acceptance criteria:**
  - [x] Dashboard and CLI paths converge on the identical
    `run_isolation_forest_pipeline` function with identical
    `IsolationForestConfig`, `train_fraction`, and `auto` guardrails
    (verified by module-identity checks and captured calls from both entry
    points).
  - [x] Same data/config/run ID/`created_at` produces byte-for-byte identical
    stored `model_runs` and `model_predictions` rows across interfaces and on
    replay.
  - [x] Changed configuration affects only a new run; previously stored runs
    and predictions remain unchanged.
  - [x] Label-bearing vs label-free databases produce identical runs and
    predictions; labels are never read or changed.
  - [x] Documented comparison workflow below.
  - [x] Owner approval to commit/push (granted 2026-12-27; committed/pushed).
- **Tests and smoke:** focused run
  `.venv/bin/python -m pytest -q tests/test_model_run_parity.py
  tests/test_model_cli.py tests/test_model_run_controls.py
  tests/test_model_pipeline.py` → **39 passed**; full suite → **594 passed**.
  CLI copy smoke on `/tmp/opencode/m133-smoke/copy.db` ran `smoke-parity-1`
  twice with identical parameters (12 trees, random state 9, split 0.70):
  both printed 3,500 training rows, 1,500 predictions, and 162 predicted
  anomalies, and exactly one run was stored. Original
  `data/sentinel_lens.db` SHA-256 unchanged.
- **Privacy and data integrity:** labels unchanged in all tests; no schema or
  dependency changes; original database hash unchanged.

#### Documented model-run comparison workflow

To compare two stored runs (for example a dashboard run and a CLI run):

1. Open the dashboard **Model outputs** table, or inspect the database:
   `TelemetryDatabase(db_path).get_model_run(run_id)` and
   `fetch_model_predictions(run_id)`.
2. Compare `n_estimators`, `max_samples`, `contamination`, `random_state`,
   `training_row_count`, `prediction_count`, and
   `predicted_anomaly_count`. Parity runs share `max_samples="auto"` and
   `contamination="auto"` and, for identical data/config/`created_at`, have
   identical prediction rows including `anomaly_score` values.
3. Reproduce a CLI run deterministically, for example:
   `python -m src.models --db <copy.db> --run-id parity-check --created-at
   2026-12-27T09:00:00Z --n-estimators 12 --random-state 9
   --train-fraction 0.70`. Re-running with the same run ID and parameters is
   idempotent; changing parameters under the same run ID fails rather than
   overwriting the stored run.
4. Verify the original database is untouched during smokes by hashing it
   before and after (`sha256sum data/sentinel_lens.db`) and using copies under
   `/tmp/opencode`.

## 8. Milestones 14–19 — approved roadmap baseline

Implementation of any task below requires an explicit task plan (purpose,
scope, dependencies, expected files, acceptance criteria, tests, smoke-test
instructions, privacy/data-integrity checks, and Definition of Done) and
explicit owner approval. Approval of one task does not approve another.

### Milestone 14 — Application registration and monitoring lifecycle

**Goal:** manage multiple monitored applications without mixing telemetry.

#### Task 14.1 — Application identity and registration

- **Purpose:** define a validated identity and registration contract for
  monitored applications.
- **Scope:** validated immutable application identity (stable ID, display name,
  optional bounded description, UTC creation metadata); reject duplicate/invalid
  identities and secrets/PII; no telemetry association or schema change yet.
- **Dependencies:** Milestone 13 completion and owner approval.
- **Expected files:** `src/applications/__init__.py`,
  `src/applications/models.py`, `tests/test_applications.py`, docs updates.
- **Acceptance criteria:** canonical ID/name validation with clear errors;
  duplicates rejected; immutable validated records; no credentials/raw paths/
  personal data accepted; deterministic serialization/validation.
- **Tests and smoke:** unit tests for valid/invalid/duplicate identities;
  smoke validation script with synthetic metadata.
- **Privacy and data integrity:** application metadata is non-sensitive and
  local; labels/telemetry untouched; no migration or database write yet.
- **Definition of Done:** criteria/tests pass, docs updated, report delivered,
  approval obtained before commit/push; scope changes require re-approval.

#### Task 14.2 — Application registry storage and reviewed migration

- **Purpose:** persist registered applications in SQLite through a reviewed
  additive migration.
- **Scope:** next versioned additive migration creating application registry
  storage; storage validation/CRUD methods; idempotent migration; preserve all
  historical rows; no telemetry association yet.
- **Dependencies:** Task 14.1 approval/completion and owner migration review.
- **Expected files:** `src/data/migrations.py`, `src/data/storage.py`, migration/
  storage tests, docs.
- **Acceptance criteria:** fresh and existing schema-v3 databases migrate
  additively; `schema_migrations` records the new version; migration is
  idempotent; historical telemetry/labels/model/QA rows preserved; registry
  CRUD validates inputs and rejects duplicates.
- **Tests and smoke:** migration tests for fresh, already migrated, and v3
  copies; copy-DB smoke in `/tmp/opencode` verifying preserved counts; original
  database hash unchanged after tests.
- **Privacy and data integrity:** additive only, no destructive rewrite; no
  secrets stored; label separation preserved.
- **Definition of Done:** acceptance criteria, migration tests, full suite,
  smoke evidence, docs, report, and owner approval before commit/push.

#### Task 14.3 — Application management dashboard

- **Purpose:** provide a local dashboard to register and manage applications.
- **Scope:** dashboard section for listing and registering/managing validated
  applications with clear errors; no telemetry mixing yet; no direct process
  control.
- **Dependencies:** Tasks 14.1 and 14.2.
- **Expected files:** `src/dashboard/ui.py`, `src/dashboard/queries.py` if
  needed, dashboard tests, docs.
- **Acceptance criteria:** registration validates and surfaces errors without
  partial writes; registered applications listed deterministically; duplicate
  rejection visible; widgets tested with Streamlit `AppTest`; empty/error states
  handled.
- **Tests and smoke:** `AppTest` against temporary copy databases; smoke verify
  no label or secret display.
- **Privacy and data integrity:** never display credentials, raw paths, labels,
  or telemetry in the registry form; labels remain isolated.
- **Definition of Done:** criteria, unit/AppTest tests, full suite, smoke
  evidence, docs, report, owner approval before commit/push.

#### Task 14.4 — Application-to-telemetry association

- **Purpose:** associate telemetry rows with registered applications without
  losing historical data.
- **Scope:** reviewed additive migration/additive association fields and
  indexes; assign application IDs for newly collected telemetry; define
  explicit handling for historical/CSV rows (for example NULL/unassigned);
  support app-scoped queries and canonical export behaviour; no cross-app
  aggregation.
- **Dependencies:** Tasks 14.1–14.3 and owner schema/CSV-format review.
- **Expected files:** `src/data/migrations.py`, `src/data/storage.py`,
  `src/collection/` and importer/export modules as approved,
  `src/dashboard/queries.py`, tests, docs.
- **Acceptance criteria:** historical rows and labels preserved; existing CSV
  import remains supported; app association validated by foreign key; queries
  can filter by application without mixing; unassigned legacy rows visible
  explicitly; migrations additive/idempotent.
- **Tests and smoke:** migration/storage/collector/importer/export tests;
  copy-DB smoke verifying isolation and preserved counts; canonical CSV
  round-trip tests; original database untouched.
- **Privacy and data integrity:** application association contains no personal
  data; labels never used; historical rows never deleted or rewritten.
- **Definition of Done:** criteria/tests/full suite/smoke/docs/report pass,
  owner approval before commit/push.

#### Task 14.5 — Multiple application isolation and integration tests

- **Purpose:** verify multiple monitored applications never mix telemetry or
  analysis.
- **Scope:** integration and regression tests across registration, collection,
  storage, queries, dashboard, export, model outputs, and reports for at least
  two synthetic applications; fix isolation bugs only with approved scope.
- **Dependencies:** Tasks 14.1–14.4.
- **Expected files:** integration tests (for example
  `tests/test_application_isolation.py`), docs updates; production fixes only
  with explicit approval.
- **Acceptance criteria:** two synthetic applications with distinct telemetry
  produce isolated overviews, queries, exports, model-run inputs, and reports;
  legacy/unassigned handling is explicit; no cross-app leakage; labels stay
  separate.
- **Tests and smoke:** end-to-end integration tests with temporary databases
  and Streamlit `AppTest`; copy-DB smoke; original DB hash unchanged.
- **Privacy and data integrity:** no credentials/PII; synthetic data only;
  historical data preserved.
- **Definition of Done:** criteria/tests/full suite/smoke/docs/report pass,
  owner approval before commit/push.

### Milestone 15 — Monitoring lifecycle and configuration

**Goal:** let the user control collection from SentinelLens instead of manually
managing collector processes.

#### Task 15.1 — Monitoring configuration model

- **Purpose:** define validated per-application monitoring configuration.
- **Scope:** approved configuration model (application reference, desired
  enabled/disabled state, bounded safe options) with validation and persistence
  approach requiring migration approval if needed; no process start/stop yet.
- **Dependencies:** Milestone 14; owner approval of configuration fields.
- **Expected files:** `src/monitoring/__init__.py`,
  `src/monitoring/config.py`, optional reviewed migration, tests, docs.
- **Acceptance criteria:** configuration validates application IDs, state, and
  bounds; rejects secrets/unsafe values; defaults are safe; deterministic
  serialization; persistence (if approved) preserves history.
- **Tests and smoke:** unit tests for validation/defaults/invalid configs;
  smoke on temporary DB copy if persistence added.
- **Privacy and data integrity:** no credentials/paths; configuration local;
  labels untouched; migrations additive only.
- **Definition of Done:** criteria/tests/full suite/smoke/docs/report pass,
  owner approval before commit/push.

#### Task 15.2 — Start, stop, pause, resume and status services

- **Purpose:** provide safe local collector lifecycle control.
- **Scope:** service/state-machine layer for start/stop/pause/resume/status with
  validated transitions, timeouts, graceful shutdown, no shell interpolation,
  and no orphan processes; no arbitrary command execution.
- **Dependencies:** Task 15.1.
- **Expected files:** `src/monitoring/service.py` (and process/state helpers as
  approved), tests, docs.
- **Acceptance criteria:** valid transitions enforce expected state; invalid
  transitions rejected clearly; start/stop idempotent where defined;
  pause/resume behave safely; status reflects actual lifecycle; bounded failure
  handling; no `shell=True` or arbitrary commands.
- **Tests and smoke:** unit tests with fake processes/collectors; integration
  test with a temp loopback-only collector process; clean shutdown check.
- **Privacy and data integrity:** local loopback only; no secrets in logs;
  labels untouched; no database corruption.
- **Definition of Done:** criteria/tests/full suite/smoke/docs/report pass,
  owner approval before commit/push.

#### Task 15.3 — Collector lifecycle integration

- **Purpose:** connect lifecycle controls to the actual privacy-safe collector.
- **Scope:** wire start/stop/pause/resume to `DemoTelemetryCollector` with
  clean buffer flush/shutdown and approved application association; no new
  telemetry fields outside approved migrations.
- **Dependencies:** Tasks 15.2 and 14.4.
- **Expected files:** `src/collection/`, `src/monitoring/`, tests, docs.
- **Acceptance criteria:** start runs collector; pause stops collecting without
  losing buffered valid rows; stop flushes and exits cleanly; status accurate;
  no duplicate/lost rows; failures surfaced safely.
- **Tests and smoke:** integration tests with temporary loopback demo server/
  collector and temp DB; copy-DB smoke verifying event/label counts; original
  DB unchanged.
- **Privacy and data integrity:** collector never stores forbidden fields;
  labels untouched; graceful flush prevents partial/corrupt data.
- **Definition of Done:** criteria/tests/full suite/smoke/docs/report pass,
  owner approval before commit/push.

#### Task 15.4 — Dashboard monitoring controls

- **Purpose:** let the user control and observe collection from the dashboard.
- **Scope:** dashboard controls for start/stop/pause/resume/status per
  registered application with confirmation/error handling and safe status
  refresh; calls service layer only.
- **Dependencies:** Tasks 15.1–15.3.
- **Expected files:** `src/dashboard/ui.py`, query/helper modules, tests, docs.
- **Acceptance criteria:** controls reflect lifecycle state accurately; invalid
  transitions/errors shown clearly without crashing; no direct shell/process
  calls in UI; empty/unregistered states handled; AppTest coverage.
- **Tests and smoke:** `AppTest` with temp DB/service fakes; smoke verify
  status rendering and no secret/label display.
- **Privacy and data integrity:** no secrets displayed; labels isolated from
  monitoring controls.
- **Definition of Done:** criteria/tests/full suite/smoke/docs/report pass,
  owner approval before commit/push.

#### Task 15.5 — Collector failure and restart handling

- **Purpose:** handle collector failures and restarts safely.
- **Scope:** bounded retries/backoff, failure/status recording, startup
  reconciliation of stale running states, safe restart without duplicate
  collectors/orphans, documented limits.
- **Dependencies:** Tasks 15.2–15.4.
- **Expected files:** `src/monitoring/`, `src/collection/`, tests, docs.
- **Acceptance criteria:** injected failures transition to clear error state;
  retries bounded; no infinite loops; no duplicate collectors or orphan
  processes after restart; existing valid telemetry preserved.
- **Tests and smoke:** failure-injection unit/integration tests; restart smoke
  against temporary resources; original DB untouched.
- **Privacy and data integrity:** errors/logs exclude secrets and raw request
  data; no label access; buffered privacy-safe rows flushed or safely dropped
  with reporting.
- **Definition of Done:** criteria/tests/full suite/smoke/docs/report pass,
  owner approval before commit/push.

### Milestone 16 — Live monitoring dashboard

**Goal:** make collected telemetry visible without CSV upload or manual
refresh.

#### Task 16.1 — Bounded recent telemetry queries

- **Purpose:** safely query recent telemetry for live views without unbounded
  loads.
- **Scope:** parameterized recent-time-window queries with hard caps and
  deterministic ordering; app-scoped filtering; indexes only through approved
  additive migration; telemetry-only.
- **Dependencies:** Milestone 14 association and owner approval.
- **Expected files:** `src/data/storage.py`, `src/dashboard/queries.py`,
  migrations if approved, tests, docs.
- **Acceptance criteria:** time window/limit bounds validated and enforced;
  deterministic order; empty/out-of-range inputs handled; queries never read
  labels or load unbounded history.
- **Tests and smoke:** unit/query tests with synthetic temp databases; bounded
  smoke query; original DB untouched.
- **Privacy and data integrity:** telemetry only; parameterized SQL; no raw
  sensitive fields.
- **Definition of Done:** criteria/tests/full suite/smoke/docs/report pass,
  owner approval before commit/push.

#### Task 16.2 — Configurable automatic dashboard refresh

- **Purpose:** allow bounded automatic dashboard refresh.
- **Scope:** refresh interval selector with safe bounds/default, off mode,
  lifecycle safe with Streamlit; avoid refresh storms and preserve filter state
  where expected; no new dependency without approval.
- **Dependencies:** Task 16.1.
- **Expected files:** `src/dashboard/ui.py`, tests, docs.
- **Acceptance criteria:** interval bounds validated; off/default behavior
  predictable; repeated refresh does not grow state or spam queries; errors
  handled; AppTest coverage.
- **Tests and smoke:** deterministic/fake-clock or AppTest tests; smoke verify
  live refresh on temporary DB copy.
- **Privacy and data integrity:** no labels in live view; no stored query text/
  secrets.
- **Definition of Done:** criteria/tests/full suite/smoke/docs/report pass,
  owner approval before commit/push.

#### Task 16.3 — Live response-time, request-volume and error metrics

- **Purpose:** show bounded live metrics from collected telemetry.
- **Scope:** response-time aggregate, request-volume total, and error
  count/rate over bounded recent window per application; explicit empty state;
  descriptive metrics only (not anomaly predictions); no labels.
- **Dependencies:** Task 16.1.
- **Expected files:** `src/dashboard/queries.py`, `src/dashboard/ui.py`, tests,
  docs.
- **Acceptance criteria:** metrics compute accurately on synthetic data; bounded
  window respected; isolation by application; empty window displays meaningful
  empty state; clearly labeled descriptive.
- **Tests and smoke:** query/unit tests + AppTest; smoke with copy DB; original
  DB hash unchanged.
- **Privacy and data integrity:** telemetry-only, labels never queried.
- **Definition of Done:** criteria/tests/full suite/smoke/docs/report pass,
  owner approval before commit/push.

#### Task 16.4 — Endpoint-level monitoring views

- **Purpose:** view live metrics by endpoint/method/status safely.
- **Scope:** grouped endpoint/method views from collected metadata; explicit
  handling for legacy/NULL endpoint metadata; bounded rows; no raw paths/
  queries or sensitive data.
- **Dependencies:** Tasks 16.1 and 16.3.
- **Expected files:** `src/dashboard/queries.py`, `src/dashboard/ui.py`, tests,
  docs.
- **Acceptance criteria:** grouping deterministic; NULL/legacy rows represented
  safely; app isolation; bounded output; empty state; no label access.
- **Tests and smoke:** query/UI tests with synthetic endpoint metadata; AppTest
  smoke; original DB untouched.
- **Privacy and data integrity:** only fixed privacy-safe labels; no raw paths/
  queries/credentials; labels excluded.
- **Definition of Done:** criteria/tests/full suite/smoke/docs/report pass,
  owner approval before commit/push.

#### Task 16.5 — Application monitoring overview and collector status

- **Purpose:** combine per-application live overview with collector lifecycle
  status.
- **Scope:** dashboard overview for a selected application showing live
  metrics and collector status from M15; no cross-app leakage; no schema
  changes unless separately approved.
- **Dependencies:** Milestones 15 and 16.1–16.4.
- **Expected files:** `src/dashboard/ui.py`, query helpers, tests, docs.
- **Acceptance criteria:** selected application only; live metrics and status
  accurate; empty/error/unregistered states handled; no secrets; AppTest
  coverage.
- **Tests and smoke:** integration/AppTest tests with two synthetic applications;
  copy-DB smoke; original DB unchanged.
- **Privacy and data integrity:** app isolation, no labels, no secrets/raw data.
- **Definition of Done:** criteria/tests/full suite/smoke/docs/report pass,
  owner approval before commit/push.

### Milestone 17 — Endpoint-specific baselines and anomaly intelligence

**Goal:** identify abnormal behaviour relative to each endpoint's own
historical characteristics. Do not assume every endpoint has the same normal
behaviour. Do not silently change the existing Isolation Forest model or
feature set; compare alternative approaches and request approval for
architectural changes.

#### Task 17.1 — Endpoint and method baseline architecture

- **Purpose:** design endpoint/method-aware baselines and decide integration
  boundaries before implementation.
- **Scope:** documentation-only architecture/decision record comparing at least
  two approaches (for example deterministic statistical thresholds versus
  baseline-residual features for a separately approved model), defining
  dimensions, minimum sample rules, windows, evidence, storage, and dashboard
  separation; explicitly states existing Isolation Forest/features remain
  unchanged unless separately approved.
- **Dependencies:** Milestones 14–16 and explicit owner approval.
- **Expected files:** design/decision documentation (for example a baseline
  architecture section/file under `docs/`) and updates to blueprint/status/
  handover/learning journal; no production code.
- **Acceptance criteria:** alternatives compared with trade-offs; data/privacy
  rules defined; small-sample and missing-endpoint behavior defined; approval
  gate recorded; no code/model/schema changed by this task.
- **Tests and smoke:** documentation-only task; consistency checks via
  `git diff --check` and documentation review; no runtime tests required unless
  scope changes.
- **Privacy and data integrity:** endpoint/method metadata only; no raw paths/
  queries/PII; labels excluded; existing model unchanged.
- **Definition of Done:** approved design decision documented, owner sign-off,
  docs consistent, report delivered; no implementation until separate approval.

#### Task 17.2 — Historical baseline calculation

- **Purpose:** calculate deterministic historical baselines per endpoint and
  method.
- **Scope:** baseline calculator for approved metrics (response time, error
  rate/counts, request volume) with approved minimum sample thresholds, time
  window, handling of sparse/missing metadata, and app isolation; no labels; no
  changes to Isolation Forest features.
- **Dependencies:** Task 17.1 approval and Milestones 14/16 association/queries.
- **Expected files:** `src/baselines/` modules, query/storage helpers only if
  approved, tests, docs.
- **Acceptance criteria:** baseline statistics deterministic and bounded;
  insufficient samples explicitly handled; legacy NULL endpoint behavior
  explicit; app isolation; no label access.
- **Tests and smoke:** unit/integration tests on synthetic temp DBs; copy-DB
  smoke; original DB unchanged.
- **Privacy and data integrity:** no labels; no raw paths/secrets; historical
  data untouched.
- **Definition of Done:** criteria/tests/full suite/smoke/docs/report pass,
  owner approval before commit/push.

#### Task 17.3 — Endpoint-aware anomaly analysis

- **Purpose:** identify anomalies relative to endpoint/method historical
  baselines.
- **Scope:** deterministic baseline comparison producing evidence-backed
  anomaly signals distinct from existing Isolation Forest outputs; approved
  thresholds/rules from 17.1; no silent ML/feature changes; no labels.
- **Dependencies:** Task 17.2.
- **Expected files:** `src/baselines/` analysis modules, tests, docs.
- **Acceptance criteria:** signals deterministic and explainable with baseline
  evidence; insufficient baseline handled; app/endpoint isolation; existing ML
  predictions unchanged; no labels read.
- **Tests and smoke:** synthetic scenario tests (spike/regression/normal) and
  copy-DB smoke; original DB untouched.
- **Privacy and data integrity:** labels excluded; privacy-safe telemetry only;
  existing stored model data unchanged.
- **Definition of Done:** criteria/tests/full suite/smoke/docs/report pass,
  owner approval before commit/push.

#### Task 17.4 — Baseline versus ML anomaly dashboard

- **Purpose:** show baseline analysis and ML outputs side by side without
  conflating them.
- **Scope:** dashboard view with application/endpoint filters, clear
  provenance labels, baseline evidence and existing Isolation Forest results
  displayed separately; read-only; labels stay in separate evaluation surface.
- **Dependencies:** Task 17.3 and existing model dashboard.
- **Expected files:** `src/dashboard/ui.py`, query helpers, tests, docs.
- **Acceptance criteria:** both approaches clearly distinguished; app/endpoint
  isolation; empty/error states; no label mixing in telemetry views; AppTest
  coverage.
- **Tests and smoke:** AppTest with temp DBs; copy-DB smoke; original DB
  unchanged.
- **Privacy and data integrity:** labels excluded from telemetry/baseline
  tables; no raw sensitive fields.
- **Definition of Done:** criteria/tests/full suite/smoke/docs/report pass,
  owner approval before commit/push.

#### Task 17.5 — Synthetic validation and false-positive analysis

- **Purpose:** validate endpoint-aware anomaly analysis against synthetic
  scenarios and quantify false positives/negatives.
- **Scope:** evaluation-only validation scripts/tests using synthetic labelled
  data; labels used only at scoring/reporting time; document thresholds,
  limitations, and comparison with existing ML; no production model changes
  unless separately approved.
- **Dependencies:** Tasks 17.2–17.4.
- **Expected files:** validation tests/scripts, docs/learning journal updates.
- **Acceptance criteria:** reproducible synthetic scenarios; measured
  true/false positives/negatives and documented methodology; labels never enter
  detection; limitations explicitly recorded.
- **Tests and smoke:** automated validation tests and documented smoke command
  on temporary data; original DB untouched.
- **Privacy and data integrity:** synthetic only; label access isolated to
  evaluation/reporting; no secret/PII handling.
- **Definition of Done:** criteria/tests/full suite/smoke/docs/report pass,
  owner approval before commit/push.

### Milestone 18 — Alerting and anomaly notifications

**Goal:** make important monitoring events visible and actionable while
preventing duplicate alerts and notification flooding.

#### Task 18.1 — Alert architecture and severity definitions

- **Purpose:** define alert architecture, severity levels, evidence rules,
  deduplication, and lifecycle before implementation.
- **Scope:** documentation-only design; define severity taxonomy, alert
  evidence sources, dedup/flood controls, lifecycle states, and approval gates;
  no notification runtime or schema yet.
- **Dependencies:** Milestones 16–17 and owner approval.
- **Expected files:** alert architecture documentation (under `docs/`) and
  blueprint/status/handover/learning-journal updates; no production code.
- **Acceptance criteria:** severity meanings and mapping defined; evidence-based
  alert requirements and dedup key policy documented; lifecycle states defined;
  privacy and label-exclusion rules explicit; alternatives/trade-offs recorded.
- **Tests and smoke:** documentation-only task; `git diff --check` and owner
  review; no runtime tests required unless scope changes.
- **Privacy and data integrity:** labels never alert evidence; no secrets/raw
  request data; local default.
- **Definition of Done:** approved architecture documented and owner sign-off;
  no implementation until separate task approval.

#### Task 18.2 — Evidence-based alert generation

- **Purpose:** generate deterministic, evidence-backed alert candidates with
  severity.
- **Scope:** pure deterministic alert generation from approved anomaly/baseline
  evidence using severity/dedup rules from 18.1; no persistence/notification
  yet; no labels; no raw sensitive data in evidence.
- **Dependencies:** Task 18.1 approval, Milestone 17 outputs.
- **Expected files:** `src/alerts/` models/rules, tests, docs.
- **Acceptance criteria:** alerts deterministic; severity mapping matches
  approved taxonomy; evidence references traceable; duplicate candidates
  suppressed per policy; normal/empty inputs produce no alert; labels excluded.
- **Tests and smoke:** unit tests for each severity/dedup path; synthetic smoke
  showing generated alert evidence; no DB mutation until approved.
- **Privacy and data integrity:** evidence uses privacy-safe telemetry/model
  outputs only; labels excluded.
- **Definition of Done:** criteria/tests/full suite/smoke/docs/report pass,
  owner approval before commit/push.

#### Task 18.3 — Alert persistence and lifecycle

- **Purpose:** persist alerts and manage their lifecycle via additive schema.
- **Scope:** reviewed additive migration for alerts and lifecycle history
  (for example open/acknowledged/resolved), idempotent alert insertion, dedup
  enforcement, UTC timestamps, validated state transitions; no notifications.
- **Dependencies:** Tasks 18.1 and 18.2, owner migration review.
- **Expected files:** `src/data/migrations.py`, `src/data/storage.py`,
  `src/alerts/` storage helpers, tests, docs.
- **Acceptance criteria:** migration additive/idempotent; duplicate alerts
  prevented; invalid transitions rejected; historical rows preserved; app
  isolation supported; queries bounded/paginated.
- **Tests and smoke:** migration tests for fresh/v3 copies; persistence/
  lifecycle tests; copy-DB smoke verifying preservation; original DB untouched.
- **Privacy and data integrity:** no secrets in alerts; labels excluded;
  additive migration only.
- **Definition of Done:** criteria/tests/full suite/smoke/docs/report pass,
  owner approval before commit/push.

#### Task 18.4 — Alert dashboard and history

- **Purpose:** display and manage alert history in the dashboard.
- **Scope:** alert table with filters/pagination and acknowledge/resolve
  actions through validated storage APIs; no external notifications; separate
  from labels.
- **Dependencies:** Task 18.3.
- **Expected files:** `src/dashboard/ui.py`, query helpers, tests, docs.
- **Acceptance criteria:** alert list deterministic and paginated; filters
  work; lifecycle actions validate and refresh; empty/error states handled;
  app/severity/status filtering; AppTest coverage.
- **Tests and smoke:** AppTest on temp DBs; copy-DB smoke; original DB
  unchanged.
- **Privacy and data integrity:** labels not mixed; no secrets displayed; no
  external calls.
- **Definition of Done:** criteria/tests/full suite/smoke/docs/report pass,
  owner approval before commit/push.

#### Task 18.5 — Local notifications and separately approved external notification integrations

- **Purpose:** notify locally about important alerts; enable external
  integrations only with separate explicit approval.
- **Scope:** local notification mechanism with dedup/rate limiting and failure
  isolation; external connectors disabled by default and implemented only after
  separate design/privacy/dependency approval; no credentials committed.
- **Dependencies:** Task 18.4; separate approval for any external integration
  and any new dependency.
- **Expected files:** `src/alerts/` notification modules, tests, docs; external
  integration files only if separately approved.
- **Acceptance criteria:** local notifications respect dedup/flood controls;
  notification failure does not lose persisted alerts; external integrations
  are off by default and cannot run without explicit configuration/approval;
  secrets never stored/logged.
- **Tests and smoke:** unit tests with fake transports and failure injection;
  local-only smoke; verify no network call in default mode.
- **Privacy and data integrity:** privacy-safe alert payloads only; no labels/
  secrets; optional external integrations require separate owner approval.
- **Definition of Done:** criteria/tests/full suite/smoke/docs/report pass,
  owner approval before commit/push (and separate approval for external work).

### Milestone 19 — End-to-end integration and release readiness

**Goal:** deliver a reliable, reproducible, locally installable SentinelLens
application.

#### Task 19.1 — Complete application-to-report workflow

- **Purpose:** connect application registration, monitoring, telemetry,
  anomaly analysis, alerts, QA, and reporting into one coherent local workflow.
- **Scope:** integration wiring and tests for an end-to-end synthetic
  application journey; no silent model/feature changes; report identifies
  application and evidence while keeping labels/LLM outputs properly bounded.
- **Dependencies:** Milestones 14–18.
- **Expected files:** integration wiring in approved modules (`src/reports/`,
  `src/applications/`, `src/monitoring/`, `src/alerts/`, dashboard/CLI as
  approved), tests, docs.
- **Acceptance criteria:** registered synthetic app → monitored/collected
  telemetry → analysis → report/alerts works end to end; app isolation holds;
  no forbidden data/labels in evidence; failures handled.
- **Tests and smoke:** integration tests and documented copy-DB smoke; original
  DB untouched; full suite.
- **Privacy and data integrity:** labels only at evaluation/reporting; no
  secrets/raw request data; historical data preserved.
- **Definition of Done:** criteria/tests/full suite/smoke/docs/report pass,
  owner approval before commit/push.

#### Task 19.2 — Cross-component regression

- **Purpose:** verify interactions across all components remain stable.
- **Scope:** cross-component integration/regression test coverage and fixes
  only for defects within approved scope; no new features.
- **Dependencies:** Task 19.1.
- **Expected files:** regression/integration tests, docs updates.
- **Acceptance criteria:** critical journeys covered across storage,
  collection, dashboard, CLI, models, baselines, alerts, QA, reports, and LLM
  boundaries; tests deterministic and isolated; full suite passes.
- **Tests and smoke:** full pytest suite plus documented cross-component smoke
  commands on temporary data; original DB untouched.
- **Privacy and data integrity:** regression tests assert label/privacy
  boundaries and migration preservation.
- **Definition of Done:** criteria/tests/full suite/smoke/docs/report pass,
  owner approval before commit/push.

#### Task 19.3 — Performance and reliability validation

- **Purpose:** validate bounded resource use and reliability under realistic
  local synthetic load.
- **Scope:** local benchmarks/load checks for bounded queries, lifecycle/
  restart stability, and no duplicate collectors/alerts; document measured
  limits; no new dependency without approval; no production feature changes
  unless approved.
- **Dependencies:** Tasks 19.1–19.2.
- **Expected files:** benchmark/validation tests or scripts, docs, results
  recorded in learning journal/status.
- **Acceptance criteria:** documented thresholds/timeouts for bounded queries;
  no unbounded memory/process leaks; collector/alert dedup holds under load;
  reliability results recorded with environment details.
- **Tests and smoke:** automated reliability tests + documented local load smoke
  on temporary data; original DB untouched.
- **Privacy and data integrity:** synthetic data only; no real targets; labels
  isolated.
- **Definition of Done:** criteria/tests/full suite/smoke/docs/report pass,
  owner approval before commit/push.

#### Task 19.4 — Installation, configuration and troubleshooting documentation

- **Purpose:** make local installation, setup, configuration, and
  troubleshooting clear and verified.
- **Scope:** documentation-only updates to README/handover/learning journal/
  blueprint references; verify fresh-clone commands in a temporary copy without
  modifying the working repo or original database; no feature claims beyond
  implemented behavior; no secrets.
- **Dependencies:** Task 19.3 and stabilized feature set.
- **Expected files:** `README.md`, `docs/` installation/troubleshooting
  guidance, consistency updates in project memory files; no application code.
- **Acceptance criteria:** fresh-install steps verified; prerequisites,
  commands, expected outputs, common errors, privacy/config guidance accurate;
  implemented vs planned features clearly separated.
- **Tests and smoke:** documentation command verification in a temp copy plus
  `git diff --check`; no runtime code changes.
- **Privacy and data integrity:** no secrets/machine-specific private config;
  synthetic-only instructions.
- **Definition of Done:** docs reviewed/verified, full suite still passes,
  report delivered, owner approval before commit/push.

#### Task 19.5 — Final release verification

- **Purpose:** perform the final release gate and verify the complete
  application is ready.
- **Scope:** full-suite verification, end-to-end smoke checklist, documentation/
  status/roadmap reconciliation, and release notes/status; no new features.
- **Dependencies:** Tasks 19.1–19.4.
- **Expected files:** status/handover/learning journal/README release updates;
  no application code unless a release-blocking defect is separately approved.
- **Acceptance criteria:** full suite passes; documented smoke checklist covers
  installation, data import/export, dashboard, model runs, QA/reports, monitoring
  lifecycle, baselines, alerts, and privacy/label boundaries; docs match actual
  behavior; handover fields complete; original database untouched.
- **Tests and smoke:** full `.venv/bin/python -m pytest -q`, `git diff --check`,
  and all documented smoke Commands on `/tmp/opencode` copies.
- **Privacy and data integrity:** verify no secrets/labels leakage; original
  database hash unchanged; migrations preserve historical data.
- **Definition of Done:** all criteria/tests/smokes/docs pass, owner approval
  obtained for commit/push and any release action; handover updated after
  commit/push.

## 9. Mandatory acceptance criteria for every task

Every implementation task plan and completed task report must define:

1. **Clear purpose** — the problem being solved and why.
2. **Defined scope** — included work and explicit exclusions.
3. **Dependencies** — prior tasks/milestones and approvals required.
4. **Expected files** — files/directories to be created or modified.
5. **Acceptance criteria** — testable conditions that define success.
6. **Unit tests** — focused automated tests for new/changed behaviour.
7. **Integration tests where necessary** — cross-component or database/UI
   integration tests.
8. **Smoke-test instructions** — exact commands on `/tmp/opencode` copies or
   similarly isolated resources; never modify `data/sentinel_lens.db`.
9. **Privacy and data-integrity checks** — confirm label isolation, no secrets/
   PII, additive migrations, historical data preservation, and safe cleanup.
10. **Definition of Done** — acceptance criteria and tests pass, full suite
    passes, smoke evidence recorded, docs updated, report delivered, and
    commit/push approval handled according to protocol.

If tests fail: identify root cause, fix only the current approved task, add
regression coverage where appropriate, rerun focused tests, rerun the full
suite, and do not proceed until successful. A passing test suite alone does not
prove end-to-end integration; smoke checks are also required.

## 10. Strict owner approval protocol

Approved development workflow:

```text
INSPECT → PLAN → REQUEST APPROVAL → IMPLEMENT → TEST → FIX → VERIFY → DOCUMENT → REPORT → STOP
```

Rules:

- Do not begin an unapproved task.
- Approval of Task 13.2 does not approve Task 13.3.
- Approval of one milestone does not approve the next milestone.
- Discussion, questions, or silence are never approval.
- If a task reveals a need for scope change, stop and explain it; wait for
  explicit approval before expanding scope.
- Present the task plan with purpose, scope, dependencies, expected files,
  acceptance criteria, tests, smoke checks, privacy checks, and Definition of
  Done before implementing.
- After reporting a completed task, stop and wait for the next explicit
  instruction or approval.
- Never claim unrun tests, unverified smokes, or unpublished pushes succeeded.

## 11. Handover, documentation, and Git rules

### Permanent project memory

- `docs/SENTINELLENS_MASTER_BLUEPRINT.md` — authoritative roadmap M0–M19,
  architecture, acceptance standards, approval/handover/Git protocol.
- `AGENTS.md` — identity, principles, standards, approval-gated workflow, Git
  safety, documentation/handover requirements, link to this blueprint.
- `PROJECT_STATUS.md` — current milestone/task state, completed/in-progress/
  pending work, actual test count/date, verified implementation, limitations,
  Git publication status, exact next task.
- `docs/SESSION_HANDOVER.md` — most important continuity document; must include
  the 18 required fields below with exact instructions.
- `docs/learning_journal.md` — architecture decisions, lessons, design reasons,
  verification outcomes, limitations.
- `README.md` — accurate user-facing description distinguishing available
  features, planned features, installation, running, tests, and privacy
  boundaries. Reference this blueprint for planned roadmap details instead of
  duplicating a conflicting roadmap copy.

### Required `docs/SESSION_HANDOVER.md` fields

Every handover must include:

1. Project name.
2. Last updated date and time.
3. Current milestone.
4. Last fully completed task.
5. Current task status.
6. Last verified full-suite test result.
7. Last successful integration/smoke-test result.
8. Files changed in the latest task.
9. Known issues and unresolved work.
10. Current branch.
11. Current HEAD commit hash.
12. Latest published `origin/main` commit hash.
13. Whether the working tree is clean.
14. Whether the latest work is committed.
15. Whether the latest work is pushed.
16. Exact next task ID and name.
17. Exact command or entry point for beginning the next task.
18. Whether that task is awaiting owner approval.

Never use vague next-step text such as "continue ML development." Use exact
instructions naming the task and required first action.

### Documentation update rule

When behaviour, milestones, tests, or publication status change, update
`PROJECT_STATUS.md`, `docs/SESSION_HANDOVER.md`, `docs/learning_journal.md`,
`AGENTS.md`, and `README.md` as appropriate (plus this blueprint when roadmap
or architecture changes). Keep status distinctions explicit: implemented,
verified locally, committed, pushed, planned.

### Before a commit

1. Verify the task's acceptance criteria.
2. Run the full test suite.
3. Run `git diff --check`.
4. Update `PROJECT_STATUS.md`.
5. Update `docs/SESSION_HANDOVER.md`.
6. Update `docs/learning_journal.md` if needed.
7. Ensure the handover identifies the exact next task.
8. Inspect staged and unstaged changes.
9. Report proposed commit contents.
10. Wait for explicit commit approval.

### Immediately after a commit

1. Verify the commit succeeded.
2. Retrieve the exact commit hash.
3. Verify branch and working-tree state.
4. Update `docs/SESSION_HANDOVER.md` with the exact new HEAD.
5. Update `PROJECT_STATUS.md` with accurate committed status.
6. Report whether changes remain local or have been pushed.

### Immediately after a push

1. Verify the push succeeded.
2. Verify local HEAD matches `origin/main` when pushing main.
3. Update `docs/SESSION_HANDOVER.md` with the latest published hash.
4. Update `PROJECT_STATUS.md` with publication status.
5. Record the task/milestone now published.
6. Record the exact next task.
7. Record the current test count and verification date.

Do not claim a push succeeded without checking remote state. If handover updates
are needed after a commit or push, keep those changes safe and clearly report
whether they are committed and published; do not create extra commits/pushes
without owner permission.

### If the owner manually commits or pushes

At the next OpenCode session: inspect Git history and remote status first,
identify the latest commit and pushed commit, reconcile project documents with
actual Git state, and update the handover before beginning new development.
Never assume an existing handover is accurate.

### Git safety rules

- Do not commit or push without explicit owner approval.
- Never force-push or rewrite published history.
- Never reset, clean, rebase, or discard uncommitted work.
- Do not modify `data/sentinel_lens.db` during tests or smokes; use isolated
  copies under `/tmp/opencode`.
- Do not commit generated data, databases, virtual environments, or secrets.
- If local and GitHub contain conflicting work, report differences and stop
  before any destructive reconciliation.
