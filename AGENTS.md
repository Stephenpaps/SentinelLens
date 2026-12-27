# SentinelLens — AI Development Instructions

## Roadmap authority

The authoritative product vision, complete M0–M19 roadmap, task-level
breakdown, acceptance-criteria standard, approval protocol, and handover/Git
rules live in **`docs/SENTINELLENS_MASTER_BLUEPRINT.md`**. Read it before
planning or implementing any task. Other documents summarize or link to the
blueprint; if roadmap details conflict, the blueprint and actual verified Git
state govern, and the discrepancy must be reported before changes.

## What SentinelLens is

SentinelLens is a local, privacy-conscious software QA anomaly monitoring
application built with Python. It uses synthetic application telemetry, SQLite
storage, scikit-learn Isolation Forest detection, and a local Ollama model for
grounded explanations to demonstrate an end-to-end telemetry monitoring
workflow.

The project is a teaching/learning project. Development must proceed in small,
verified increments with clear explanations, explicit task-by-task owner
approval, and accurate project-memory updates.

## Project objectives and architecture

Long-term architecture:

```text
Synthetic generator / CSV upload / local demo web application telemetry
                              │
                              ▼
                  CSV validation and ingestion
                              │
                              ▼
                   SQLite local storage
                              │
                ┌─────────────┴─────────────┐
                ▼                           ▼
     Streamlit monitoring dashboard   Isolation Forest detector
                                            │
                                            ▼
                                 Evaluation with labels
                                            │
                                            ▼
                              Grounded prompt builder
                                            │
                                            ▼
                                Local Ollama explanation
```

Core boundaries:

- Machine learning detects anomalies; Ollama explains detected anomalies.
- LLM explanations are never treated as verified facts.
- Ground-truth labels are for evaluation only and never model inputs.
- Everything is local and uses synthetic, non-sensitive data.

## Current technology choices

- Python 3 (developed and tested with Python 3.14.11)
- Python standard library: `csv`, `sqlite3`, `random`, `math`, `dataclasses`,
  `datetime`, `argparse`, `pathlib`, `urllib.request`, `urllib.error`, `json`,
  `http.server`, `http.cookies`, `secrets`, `hmac`, `hashlib`, `html`,
  `threading`, `time`
- `pytest>=8.0` for tests
- `scikit-learn>=1.8,<2.0` for Isolation Forest training and prediction (tested
  with 1.10.0); its transitive `joblib 1.6.0` is used for local model artifacts
- `streamlit>=1.69,<2.0` for the local monitoring dashboard
- Local Ollama runtime at `http://127.0.0.1:11434` for grounded explanations
  (default model `qwen3:8b`, installed locally; accessed over HTTP with the
  Python standard library, not an Ollama Python package)
- Independent local demo web application in `src/demo_app/` (standard library
  `http.server`; no new dependency)
- `playwright>=1.66,<2.0` for Python Playwright QA integration (tested with
  1.66.1); uses installed system Chrome/Chromium or Playwright's browser

Do not introduce new dependencies without explaining why they are needed and
waiting for approval where required.

## Milestone sequence

- **Milestone 0:** Baseline preservation and architecture review — complete.
- **Milestone 1:** Telemetry foundation — complete:
  - synthetic telemetry generator
  - CSV validation and ingestion
  - separate evaluation-label ingestion
  - SQLite storage
  - duplicate-safe CSV-to-SQLite importer
  - automated tests
- **Milestone 2:** Streamlit monitoring dashboard backed by SQLite — complete
  and verified (Tasks 2.1-2.3):
  - read-only dashboard query layer
  - in-memory CSV stream upload/import adapter
  - Streamlit overview, telemetry explorer, and separate CSV upload UI
  - automated tests
- **Milestone 3:** ML anomaly detection — complete:
  - Task 3.1 — feature-engineering layer with approved numeric features,
    validation, immutable matrix, and separate event-ID mapping: complete
  - Task 3.2 — Isolation Forest configuration, deterministic chronological
    train/evaluation splitting, in-memory scikit-learn training, validation,
    and reproducibility tests: complete
  - Task 3.3 — prediction and anomaly score generation: complete
  - Task 3.4 — model artifact and metadata management: complete
  - Task 3.5 — integration with telemetry and dashboard layers: complete
- **Milestone 4:** ML evaluation — complete:
  - evaluate stored predictions against separate ground-truth labels
  - precision, recall, F1-score, confusion matrix, false positives, and false
    negatives
  - prevent evaluation-label leakage and report evaluation in the dashboard
    with undefined metrics shown as not applicable
- **Milestone 5:** Ollama AI explanations — complete:
  - local-only Ollama inference grounded in stored telemetry and ML results
  - LLM never generates or overrides anomaly predictions or scores
  - evidence-grounded summaries, hypotheses, and recommendations marked
    unverified, with graceful unavailable/timeout/malformed-response handling
  - evaluation labels are never included in explanation prompts
- **Milestone 6:** Local demo web application — complete:
  - independent local login-based synthetic demo app in `src/demo_app/` with
    login/logout, dashboard, profile, and search workflows
  - loopback-only standard-library HTTP server with server-rendered escaped
    HTML, in-memory synthetic accounts/sessions, CSRF-protected state changes,
    and privacy-safe in-memory request instrumentation
  - never reads or writes SentinelLens SQLite data or imports dashboard/storage
    code
- **Milestone 7:** Automatic telemetry collection — complete:
  - additive versioned schema migrations (v1-v3) with nullable endpoint,
    HTTP method, response status, and test-run metadata plus QA tables
  - privacy-safe demo collector with buffering/flush, active test-run
    association, and best-effort local process resource sampling
  - CSV import compatibility and historical data preserved; never stores
    passwords, tokens, cookies, usernames, paths/queries, profile text, or
    search terms
- **Milestone 8:** Playwright QA integration — complete:
  - Python Playwright runner with temporary loopback demo server/collector,
    unique test-run IDs, isolated browser contexts, and stored per-test and
    suite results
  - telemetry correlation, deterministic run summaries, baseline comparison,
    operational pattern detection, and chronological trends
- **Milestone 9:** QA intelligence and reporting — complete:
  - deterministic test-run reports, performance trends, and normal-vs-abnormal
    comparisons in Markdown/JSON with dashboard download controls
  - evidence-grounded, strictly parsed, read-only local Ollama report
    explanations marked unverified; labels and raw test error messages excluded
- **Milestone 10:** Canonical CSV export — complete (committed/pushed):
  - `src/data/export.py` read-only canonical CSV rendering/exports using exact
    `TELEMETRY_COLUMNS` and `LABEL_COLUMNS`, separate files, and atomic UTF-8
    writes
  - `python -m src.data.export` CLI (`--db`, `--telemetry-out`,
    `--labels-out`; requires at least one output and an existing database)
  - dashboard Data export download buttons; collected request metadata and
    labels excluded from telemetry CSV
- **Milestone 11:** Telemetry time-series analytics — complete
  (committed/pushed):
  - `TelemetrySeriesPoint` and `build_telemetry_timeseries()` aggregate
    filtered telemetry into deterministic chronological UTC hourly/daily
    buckets with counts, average response time, errors, and request volume
  - telemetry-only queries; dashboard interval selector and three
    `st.line_chart` charts
- **Milestone 12:** Evaluation-label explorer — complete (committed/pushed):
  - optional escaped `event_id_contains`, `is_anomaly`, and `anomaly_type`
    filters on `TelemetryDatabase.query_labels()`
  - `LabelFilters`/`build_label_filters()` and filtered
    `query_evaluation_labels()`; separate dashboard label filters, pagination,
    and label-only table
- **Milestone 13:** Configurable and reproducible model runs — complete
  (committed/pushed 2026-12-27 following explicit owner approval):
  - **Task 13.1 — Dashboard model-run configuration controls:** complete
    (committed/pushed, `f8d7c22`). Bounded controls for Isolation Forest trees
    (1-500, default 100), random state (0-2^32-1, default 42), and
    chronological training split fraction (0.50-0.95, default 0.80) are passed
    to the existing pipeline and stored in run metadata. `max_samples` and
    `contamination` stay fixed at `auto`; stored runs remain immutable; labels
    are never read.
  - **Task 13.2 — Model-run CLI:** complete (committed/pushed 2026-12-27
    following explicit owner approval). `python -m src.models` exposes
    validated `--db`, `--run-id`, `--created-at`, `--n-estimators`/`--trees`,
    `--random-state`, and `--train-fraction` options with the same dashboard
    bounds, requires an existing database file with at least three stored
    events, runs the label-free pipeline, and prints a stored-run summary.
  - **Task 13.3 — Reproducibility and configuration parity:** complete
    (committed/pushed 2026-12-27 following explicit owner approval).
    `tests/test_model_run_parity.py` proves dashboard/CLI pipeline and
    configuration parity, byte-identical deterministic replay, label-free
    equivalence, and stored-run immutability. No production code changed.
- **Milestones 14–19:** planned/not started approved roadmap baseline:
  - M14 Application registration and monitoring lifecycle
  - M15 Monitoring lifecycle and configuration
  - M16 Live monitoring dashboard
  - M17 Endpoint-specific baselines and anomaly intelligence
  - M18 Alerting and anomaly notifications
  - M19 End-to-end integration and release readiness
  Task-level breakdown, expected files, acceptance criteria, tests, smokes, and
  privacy checks are defined in `docs/SENTINELLENS_MASTER_BLUEPRINT.md`. Do not
  implement them without explicit task-by-task owner approval.

All Milestones 0-9 are complete and were committed/pushed to `origin/main` on
2026-12-24 following explicit user approval after verification. Milestones
10-12 and Milestone 13 Task 13.1 are implemented and verified (published
`f8d7c22` archived suite: 573 passed on 2026-12-27) and were committed/pushed
to `origin/main` on 2026-12-27 as `f8d7c22` following explicit user approval,
including a plain-language README rewrite for non-technical readers. Milestone
13 Tasks 13.2 and 13.3 are implemented, verified (594 passed on 2026-12-27),
and were committed/pushed to `origin/main` on 2026-12-27 following explicit
owner approval. Milestones 14–19 are not implemented; do not claim
unimplemented future work exists.

## Important implementation decisions

- `src/data/generate.py` is the canonical synthetic generator. Preserve it
  unless an approved change specifically requires extending it.
- Telemetry and ground-truth labels are written to separate CSV files and
  stored in separate SQLite tables.
- Evaluation labels (`is_anomaly`, `anomaly_type`) must never be selected as
  model input features.
- CSV ingestion validates headers and values, reports invalid rows as
  structured issues, and skips malformed rows rather than aborting an import.
- Duplicate event IDs are handled in ingestion and by SQLite primary keys.
  Imports are idempotent.
- Label rows use a foreign key to telemetry events.
- Timestamps are normalized to UTC ISO 8601 format during ingestion.
- SQLite connections are short-lived, commit on success, and roll back on
  error.
- Generated data (`data/raw/`, `data/processed/`), SQLite databases, virtual
  environments, caches, and secrets are excluded from Git.
- SQLite remains the canonical database; CSV import/export remains supported.
- Model outputs are stored separately from telemetry events and evaluation
  labels:
  - `telemetry_events` remains the canonical telemetry table.
  - `evaluation_labels` remains evaluation-only ground truth and a foreign-key
    child of telemetry events.
  - `model_runs` stores validated run metadata (run ID, UTC creation timestamp,
    model type, feature order, configuration, training row count, and
    prediction/anomaly counts).
  - `model_predictions` stores event-aligned model outputs with foreign keys to
    both `model_runs` and `telemetry_events`.
  - `TelemetryDatabase.insert_model_run()` writes the run and predictions in one
    transaction; an identical `run_id` replay is idempotent, while conflicting
    metadata or predictions raise `ValueError`.
- ML is responsible for detection; Ollama is responsible only for explanation.
- Local inference is preferred; build incrementally, test every milestone, and
  preserve backward compatibility wherever possible.
- Use only synthetic data and the user's own local demo application or
  explicitly authorized environments.
- Schema changes must use the versioned additive migrations in
  `src/data/migrations.py` tracked by `schema_migrations`. Version 1 is the
  baseline, version 2 adds nullable `endpoint`, `http_method`,
  `response_status`, and `test_run_id` columns plus indexes on
  `telemetry_events`, and version 3 adds `test_runs` and `test_results`. Never
  break historical CSV-imported rows or mutate existing data in migrations.
- Feature preparation uses only the approved observable numeric telemetry
  measurements; `event_id` is preserved separately as a row mapping, and
  `timestamp`, `is_anomaly`, and `anomaly_type` are not feature inputs.
- Feature preparation validates strictly, reports all invalid records, never
  silently skips or coerces them, and never mutates source telemetry records.
- Do not add unnecessary scaling or transformation; any future preprocessing
  must be fit only on training data to prevent leakage.
- Request metadata is stored as nullable columns but is not part of the
  approved five-feature ML input set. Do not add endpoint fields ad hoc outside
  the versioned migration path.
- Training consumes validated `FeatureMatrix` objects, never loads evaluation
  labels, and uses a deterministic chronological train/evaluation split.
  Prediction consumes a `TrainedIsolationForest` and `FeatureMatrix` and returns
  immutable event-aligned `PredictionResult` rows: `predicted_anomalies` are
  scikit-learn outlier decisions (`-1` mapped to `True`) and `anomaly_scores`
  are negated `score_samples` values so higher means more anomalous.
- Isolation Forest training and prediction remain in-memory; artifact
  persistence uses a local directory containing a joblib-serialized fitted
  estimator (`model.joblib`) and versioned `metadata.json` (schema version 1,
  feature order, config, training row count, library versions, SHA-256 model
  checksum). Loading validates metadata, checksum, estimator type, params, and
  feature count against the metadata, and must only use trusted local artifacts
  because joblib/pickle deserialization can execute code.
- `run_isolation_forest_pipeline()` in `src/models/pipeline.py` integrates
  SQLite telemetry, feature preparation, chronological split, training,
  prediction, and model-output storage without reading evaluation labels. It
  defaults to an 80/20 split and the approved Isolation Forest defaults; the
  dashboard "Model outputs" section can trigger a run with those defaults and
  displays stored runs and predictions separately from telemetry and labels.
- `src/evaluation/metrics.py` provides `evaluate_model_predictions()` and
  `evaluate_stored_model_run()` returning immutable `EvaluationReport` rows
  with confusion-matrix counts, precision/recall/F1, and false-positive/false-
  negative details. Evaluation code does not mutate telemetry, labels, runs, or
  predictions, and training/prediction code never imports evaluation labels or
  metrics.
- Model-output persistence and display must never calculate evaluation metrics
  or compare predictions with evaluation labels during training/prediction; that
  belongs exclusively to the separate `src/evaluation` package. Evaluation
  aligns stored or in-memory predictions with separate labels by event ID only
  at reporting time, excludes predictions without labels and labels without
  predictions with explicit counts, and represents undefined precision, recall,
  or F1 as `None`/`N/A`. The dashboard shows evaluation metrics, confusion
  matrix, false positives, and false negatives in the model-outputs section.
- Isolation Forest defaults (`contamination="auto"`, `max_samples="auto"`,
  `random_state=42`) must not be tuned using evaluation labels. Any change to
  contamination or preprocessing requires documented justification and
  approval.
- `src/llm/` contains the separate Milestone 5 explanation layer:
  - `build_explanation_evidence()` reads only stored telemetry, model runs, and
    model predictions. It selects at most `max_anomalies` predicted anomalies
    (default 5, maximum 20) ordered by descending stored anomaly score with
    event ID as a deterministic tie-breaker, and computes telemetry averages
    across all stored events. It never queries evaluation labels or modifies
    the database.
  - `build_explanation_prompt()` supplies exact evidence JSON and explicit
    rules forbidding the model from creating, changing, re-ranking, or
    overriding anomaly predictions or scores. Evaluation labels and label
    fields are never included.
  - `OllamaClient` accepts only local hosts (`localhost`, `127.0.0.1`, `::1`),
    uses standard-library `urllib.request` and `json` (no new dependency), and
    calls `/api/generate` with `think=False`, `temperature=0`, non-streaming
    requests, a structured JSON response schema, default model `qwen3:8b`, and
    default timeout 600 seconds (300 seconds was too tight for measured CPU
    inference over 3 anomalies at about 273 seconds). Transport/HTTP/malformed-
    response failures map to `OllamaUnavailableError`, `OllamaTimeoutError`,
    and `OllamaResponseError` (all subclasses of `OllamaError`).
  - `parse_explanation_response()` requires a JSON object with exactly
    `summary`, `hypotheses`, and `recommendations`, with non-empty summary and
    non-empty string list items. `explain_stored_run()` validates the stored run,
    requires at least one predicted anomaly, calls local Ollama, and returns an
    immutable `GroundedExplanation` without writing to SQLite or changing
    stored predictions, runs, or labels.
  - Generated explanations are unverified and not persisted. The dashboard
    displays observed evidence separately from generated summaries, hypotheses,
    and recommendations, disables generation for runs with no predicted
    anomalies or blank model names, and shows timeout/unavailable/response
    failures gracefully.
- `src/demo_app/` is the independent Milestone 6 local synthetic demo web app:
  - `data.py` holds fictional synthetic accounts, salted PBKDF2 password
    hashes, and a fictional searchable knowledge base. Never store plaintext
    passwords or real user data.
  - `state.py` provides in-memory server-side sessions (opaque token, one-hour
    TTL, 256-session cap), CSRF tokens for profile updates/logout, profile
    validation, and catalog search. No SQLite access.
  - `views.py` renders escaped server-side HTML; always escape user-controlled
    values. `server.py` binds only to `127.0.0.1` or `localhost`, validates
    bounded form/query input, sends security headers, and closes each
    connection after a response.
  - `instrumentation.py` records only a fixed allowed route label, allowed HTTP
    method, status code, duration, and UTC timestamp in a bounded in-memory
    deque. Never accept or store raw paths, query strings, form data, headers,
    cookies, tokens, passwords, usernames, profile text, or search terms.
- Keep `src/demo_app/` independent of SQLite/collection/dashboard imports;
  `src/collection/` subscribes to `RequestInstrumentation` to persist
  privacy-safe rows. Never store passwords, tokens, cookies, usernames, raw
  paths, query strings, profile text, or search terms.
- `src/collection/` keeps the demo app independent while collecting one
  telemetry row per observed request: UTC timestamp, fixed endpoint label,
  method, status, duration, error count (1 when status >= 400), request volume
  (1), and best-effort local process CPU/memory percentages clamped to 0-100
  with 0.0 fallbacks. Response duration uses a 0.001 ms floor for the existing
  positive-duration constraint. Buffers flush in batches, on close/shutdown,
  and support associating rows with an active validated QA test-run ID.
- `src/qa/playwright_runner.py` runs a temporary loopback demo server/collector
  per run, generates unique `qa-...` run IDs unless supplied, uses isolated
  browser contexts per case, stores individual results and final suite status,
  and marks infrastructure/browser failures as `error`. Resolve system
  Chrome/Chromium or Playwright's browser; never require network access.
- `src/qa/analysis.py` contains deterministic summaries, baseline comparison
  (default newest prior passed run), operational pattern findings, and
  chronological trends. Thresholds: error rate >= 20%, regression >= 1.5x and
  >= 5 ms, improvement <= 0.67x and <= -5 ms, error-rate delta >= 10 percentage
  points, request volume >= 2x with baseline >= 5 requests, plus missing
  telemetry, failed tests, HTTP 4xx/5xx, run status changes, and run-error
  findings. These are deterministic heuristics, not ML.
- `src/reports/` builds deterministic per-run reports and Markdown/JSON
  report/trend renderers. `generate_report_explanation()` uses the existing
  local Ollama client, sends only deterministic report evidence (no labels or
  raw test error messages), strictly parses summary/hypotheses/recommendations,
  marks output unverified, and never writes to SQLite. Dashboard report
  controls include downloads and the optional explanation button.
- `src/data/export.py` provides read-only canonical CSV export. Telemetry
  export writes only `TELEMETRY_COLUMNS` to its own file and never includes
  evaluation labels or collected request metadata (`endpoint`, `http_method`,
  `response_status`, `test_run_id`); label export writes only `LABEL_COLUMNS`
  to a separate file. Files are UTF-8 canonical CSV with headers and
  round-trip through the existing importer. Writes use a temporary file in the
  target directory plus `os.replace`; reject directory targets, create parent
  directories, and leave no temporary files behind. The CLI requires at least
  one output path and must reject missing/non-file databases without creating
  a new database. Export must never modify SQLite.
- `src/dashboard/queries.py` time-series analytics (`TelemetrySeriesPoint`,
  `build_telemetry_timeseries()`) aggregate only telemetry events matching the
  validated `TelemetryFilters` into chronological UTC bucket starts aligned to
  whole hours (`interval="hour"`) or midnight (`interval="day"`, default).
  Buckets contain event count, rounded average response time, total error
  count, events with errors, and total request volume. Empty results return an
  empty tuple; buckets cover only populated intervals (no zero-filled gaps) and
  label tables are never queried or joined.
- `src/data/storage.py` `query_labels()` and `src/dashboard/queries.py`
  `LabelFilters`/`build_label_filters()`/`query_evaluation_labels()` provide
  label-only filtering and pagination: escaped, parameterized
  `event_id_contains` substring matching, optional boolean `is_anomaly`, and
  exact `anomaly_type` (blank inputs normalize to `None`). Labels remain
  evaluation-only, are never joined to telemetry rows, and are never model
  inputs. The dashboard label explorer is a separate table/section from the
  telemetry explorer, CSV upload, and QA report tables.
- Milestone 13 Task 13.1 dashboard controls in `src/dashboard/ui.py` configure
  only `n_estimators` (1-500, default 100), `random_state` (0-2^32-1, default
  42), and `train_fraction` (0.50-0.95, default 0.80) for the next new model
  run. `max_samples` and `contamination` remain fixed at `"auto"` so they are
  not tuned against evaluation labels. Controls are passed as an
  `IsolationForestConfig` plus `train_fraction` to
  `run_isolation_forest_pipeline()`, stored run metadata records the chosen
  values, stored runs remain immutable, and evaluation labels are never read
  during training or prediction.
- Milestone 13 Task 13.2 in `src/models/cli.py` and `src/models/__main__.py`
  exposes `python -m src.models` with the same tree/random-state/split bounds
  as the dashboard, requires an existing database file with at least three
  events, delegates to the same label-free `run_isolation_forest_pipeline()`
  with `max_samples`/`contamination` fixed at `auto`, and prints a stored-run
  summary (run ID, UTC created-at, model type, settings, training rows,
  predictions, predicted anomalies). `--run-id` defaults to a UTC timestamped
  `cli-<timestamp>` ID; `--created-at` supports reproducible replays; identical
  replay is idempotent and conflicting settings for an existing run ID fail.

## Development principles

Before implementing any feature:

1. Explain the problem being solved.
2. Explain the proposed approach and why it was selected.
3. Describe the files that will be created or modified.
4. Explain any new libraries, functions, and algorithms.
5. Implement one small, manageable step at a time.

After implementing a feature:

1. Explain the code in beginner-friendly language.
2. Explain important variables, functions, and classes.
3. Describe the data flow.
4. Explain alternative approaches and trade-offs.
5. Provide commands to run and test the feature.
6. Explain expected output and common errors.
7. Ask for approval before proceeding to the next feature.

Additional rules:

- Use Python with clear naming and type hints.
- Prefer simple, maintainable solutions.
- Write automated tests for important functions.
- Do not modify unrelated files.
- Do not fabricate evidence, test results, or model evaluation results.
- Never expose credentials, tokens, private information, or proprietary data.
- Maintain `PROJECT_STATUS.md`, `docs/SESSION_HANDOVER.md`,
  `docs/learning_journal.md`, `AGENTS.md`, `README.md`, and
  `docs/SENTINELLENS_MASTER_BLUEPRINT.md` as the project evolves.

## Mandatory acceptance criteria for every task

Every task plan and completion report must define and verify:

1. Clear purpose.
2. Defined scope (including exclusions).
3. Dependencies.
4. Expected files.
5. Acceptance criteria.
6. Unit tests.
7. Integration tests where necessary.
8. Smoke-test instructions (using `/tmp/opencode` copies or isolated
   resources, never modifying `data/sentinel_lens.db`).
9. Privacy and data-integrity checks where applicable.
10. Definition of Done.

A task is complete only after its acceptance criteria pass. If tests fail,
identify root cause, fix only the current approved task, add regression
coverage, rerun focused tests, and rerun the full suite before proceeding. A
passing test suite alone does not prove integration works; smoke checks are
also required.

## Approval-gated workflow

Required process for all future development:

```text
INSPECT → PLAN → REQUEST APPROVAL → IMPLEMENT → TEST → FIX → VERIFY → DOCUMENT → REPORT → STOP
```

- Do not begin an unapproved task.
- Approval of one task does not approve the next task; approval of one
  milestone does not approve the next milestone.
- Discussion, questions, or silence are not approval.
- If a task reveals a need for scope change, stop and explain it; wait for
  explicit owner approval.
- After reporting a completed task, stop and await the next explicit approval.
- Never claim tests passed, smokes succeeded, or pushes completed without
  verifying and reporting actual evidence.

## Documentation and handover requirements

- `docs/SENTINELLENS_MASTER_BLUEPRINT.md` is the authoritative roadmap source
  (M0–M19) and must contain product vision, target architecture, component
  responsibilities, data flow, full milestone/task breakdown, acceptance
  criteria, approval protocol, and handover/Git rules.
- `PROJECT_STATUS.md` must contain current milestone, completed tasks,
  in-progress task, pending tasks, full milestone roadmap summary, actual test
  count/date, verified implementation, known limitations, current Git
  publication status, and exact next task.
- `docs/SESSION_HANDOVER.md` is the most important continuity document and must
  always include all 18 required fields: project name; last updated date/time;
  current milestone; last fully completed task; current task status; last
  verified full-suite result; last successful integration/smoke result; files
  changed in latest task; known issues/unresolved work; current branch; current
  HEAD hash; latest published `origin/main` hash; clean/dirty working tree;
  committed status; pushed status; exact next task ID/name; exact command/entry
  point to begin it; and whether it is awaiting owner approval.
- Never use vague handover text such as "continue ML development"; name the
  exact task and first action.
- `docs/learning_journal.md` records architecture decisions, technical lessons,
  design reasons, verification outcomes, and important limitations.
- `README.md` must accurately describe actual behavior and clearly separate
  available features from planned features, installation, running, tests, and
  privacy boundaries; link to the master blueprint instead of duplicating a
  conflicting roadmap copy.
- Update all affected documents whenever behaviour, milestones, tests, or
  publication status change.

## Commit and push handover protocol

Before a commit: verify acceptance criteria; run the full test suite; run
`git diff --check`; update `PROJECT_STATUS.md`, `docs/SESSION_HANDOVER.md`, and
`docs/learning_journal.md` if needed; ensure the handover names the exact next
task; inspect staged/unstaged changes; report proposed commit contents; and wait
for explicit commit approval.

Immediately after a commit: verify commit success and exact hash, verify branch
and working-tree state, update `docs/SESSION_HANDOVER.md` with the new HEAD and
`PROJECT_STATUS.md` with committed status, and report whether changes are local
or pushed.

Immediately after a push: verify push success and that local HEAD matches
`origin/main` when pushing main; update `docs/SESSION_HANDOVER.md` with the
published hash and `PROJECT_STATUS.md` with publication status; record the
published milestone/task, exact next task, and current test count/verification
date. Never claim a push succeeded without checking remote state.

If documentation/handover changes are needed after a commit or push, keep them
safe and report whether they are uncommitted and unpublished; do not create
extra commits or pushes without owner permission.

If the owner manually commits or pushes, inspect Git history and remote status
first at the next session, reconcile all project documents with actual Git
state, and update the handover before new work. Never assume an existing
handover is accurate.

## Machine learning requirements

- Explain feature engineering.
- Separate training and evaluation data.
- Prevent data leakage, especially from ground-truth labels and future data.
- Explain model parameters and their trade-offs.
- Evaluate using appropriate metrics.
- Document false positives and false negatives.
- Never use ground-truth evaluation labels as model input features.

## LLM requirements

- Use Ollama for local inference only.
- Ground explanations in the supplied event data and ML outputs.
- Clearly distinguish observed facts from hypotheses.
- Never treat LLM-generated explanations as verified facts.
- Explain model limitations and hallucination risks.
- Handle Ollama being unavailable, timing out, or returning malformed responses
  gracefully in UI code.

## Security and privacy requirements

- Use synthetic, non-sensitive application data only.
- Do not interact with external production systems or real user data.
- Never commit secrets, credentials, `.env` files, tokens, or local databases.
- Do not create a public repository or push to a remote without explicit user
  approval of destination and visibility.
- Never force-push or overwrite remote history.
- Do not expose machine-specific paths or private configuration in public docs.

## Testing expectations

- Add automated tests for new important behavior and bug fixes.
- Run the full suite before completing work:
  `python -m pytest -q` (with `.venv` active, or `.venv/bin/python -m pytest -q`).
- Verify documented commands against the actual implementation.
- Never claim tests passed without running them.
- Current documented baseline: **594 passed** for published `origin/main`
  (Milestones 0–13, verified 2026-12-27 and committed/pushed following explicit
  owner approval). The previous published baseline at `f8d7c22` was **573
  passed** (verified from an archive of that commit on 2026-12-27). The Task 2.3
  baseline before the upload-message follow-up was 97 tests; after that
  follow-up it was 103 tests, after Task 3.1 it was 138 tests, after Task 3.2
  it was 212 tests, after Task 3.3 it was 228 tests, after Task 3.4 it was 271
  tests, after Task 3.5 it was 306 tests, after Milestone 4 evaluation it was
  325 tests, Milestone 5 explanations added 60 tests for 385 total, Milestone 6
  demo-app tests added 95 tests for 480 total, Milestones 7-9 added 63
  collection/QA/report tests for 543 total, Milestones 10-12 added 27
  export/analytics/label-explorer tests for 570 total, Milestone 13 Task 13.1
  added 3 model-run-control tests for 573 total, Milestone 13 Task 13.2
  added 18 model-CLI tests for 591 total, and Milestone 13 Task 13.3 added
  3 model-run parity tests for 594 total.

## How to resume work in a new session

Whenever a new OpenCode session starts:

1. Read `AGENTS.md`.
2. Read `docs/SENTINELLENS_MASTER_BLUEPRINT.md`.
3. Read `PROJECT_STATUS.md`.
4. Read `docs/SESSION_HANDOVER.md`.
5. Read `docs/learning_journal.md`.
6. Inspect the current Git branch, status, latest local commit, and remote
   `origin/main` state; compare local and published state.
7. Inspect the actual code before making assumptions.
8. Identify the exact unfinished task and whether it is awaiting approval.
9. Continue only from the last verified stopping point; never restart completed
   work or start an unapproved task.

Do not ask the user to repeat information already documented in these files.
If the repository state conflicts with these documents, report the discrepancy
before making changes. At the end of every working session, update
`PROJECT_STATUS.md`, `docs/SESSION_HANDOVER.md`, `docs/learning_journal.md`,
`AGENTS.md`, `README.md`, and the master blueprint as appropriate.
