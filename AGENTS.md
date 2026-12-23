# SentinelLens — AI Development Instructions

## What SentinelLens is

SentinelLens is a local, privacy-conscious software QA anomaly monitoring
application built with Python. It uses synthetic application telemetry, SQLite
storage, and later machine learning and a local Ollama model to demonstrate an
end-to-end telemetry monitoring workflow.

The project is a teaching/learning project. Development must proceed in small,
verified increments with clear explanations.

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
  `datetime`, `argparse`, `pathlib`
- `pytest>=8.0` for tests
- `scikit-learn>=1.8,<2.0` for Isolation Forest training (tested with 1.10.0)
- `streamlit>=1.69,<2.0` for the local monitoring dashboard
- Planned for later milestones only: local Ollama, a local instrumented demo web
  application, and Playwright with Python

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
- **Milestone 3:** ML anomaly detection — in progress:
  - Task 3.1 — feature-engineering layer with approved numeric features,
    validation, immutable matrix, and separate event-ID mapping: complete
  - Task 3.2 — Isolation Forest configuration, deterministic chronological
    train/evaluation splitting, in-memory scikit-learn training, validation,
    and reproducibility tests: complete
  - Task 3.3 — prediction and anomaly score generation: complete
  - Task 3.4 — model artifact and metadata management: next, not started;
    await approval
  - Task 3.5 — integration with telemetry and dashboard layers: not started
- **Milestone 4:** ML evaluation — not started:
  - evaluate predictions against ground-truth labels
  - precision, recall, F1-score, confusion matrix, false positives, and false
    negatives
  - prevent evaluation-label leakage and add evaluation reporting to dashboard
- **Milestone 5:** Ollama AI explanations — not started:
  - local Ollama inference grounded in actual telemetry and ML results
  - LLM never generates or overrides anomaly predictions
  - evidence-grounded summaries/recommendations and graceful unavailable-model
    handling
- **Milestone 6:** Local demo web application — not started:
  - local login-based synthetic demo app with login, dashboard, profile, search
  - independent from the SentinelLens dashboard UI
  - instrument normal application request processing
- **Milestone 7:** Automatic telemetry collection — not started:
  - collector for the local demo app
  - reviewed schema migration before endpoint, HTTP method, response status, and
    test-run fields are added
  - preserve CSV import compatibility and historical data; never collect
    passwords, tokens, cookies, or personal data
- **Milestone 8:** Playwright QA integration — not started:
  - Python Playwright integration and unique test-run IDs
  - correlate application telemetry with test execution results
  - individual and suite-level reporting and cross-run comparison
- **Milestone 9:** QA intelligence and reporting — not started:
  - test-run-specific reports, performance trends, and anomaly summaries
  - normal vs abnormal run comparison, evidence-based Ollama explanations, and
    downloadable reports

Do not skip ahead or claim planned features are implemented.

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
  labels.
- ML is responsible for detection; Ollama is responsible only for explanation.
- Local inference is preferred; build incrementally, test every milestone, and
  preserve backward compatibility wherever possible.
- Use only synthetic data and the user's own local demo application or
  explicitly authorized environments.
- Milestone 7 must use a reviewed database schema migration before adding
  endpoint, HTTP method, response status, and test-run fields.
- Feature preparation uses only the approved observable numeric telemetry
  measurements; `event_id` is preserved separately as a row mapping, and
  `timestamp`, `is_anomaly`, and `anomaly_type` are not feature inputs.
- Feature preparation validates strictly, reports all invalid records, never
  silently skips or coerces them, and never mutates source telemetry records.
- Do not add unnecessary scaling or transformation; any future preprocessing
  must be fit only on training data to prevent leakage.
- Endpoint-specific baselines require the reviewed Milestone 7 schema
  migration; do not add endpoint fields ad hoc.
- Training consumes validated `FeatureMatrix` objects, never loads evaluation
  labels, and uses a deterministic chronological train/evaluation split.
  Prediction consumes a `TrainedIsolationForest` and `FeatureMatrix` and returns
  immutable event-aligned `PredictionResult` rows: `predicted_anomalies` are
  scikit-learn outlier decisions (`-1` mapped to `True`) and `anomaly_scores`
  are negated `score_samples` values so higher means more anomalous.
- Isolation Forest training and prediction remain in-memory through Tasks
  3.2-3.3; artifact persistence belongs to Task 3.4 and integration to Task 3.5.
- Isolation Forest defaults (`contamination="auto"`, `max_samples="auto"`,
  `random_state=42`) must not be tuned using evaluation labels. Any change to
  contamination or preprocessing requires documented justification and
  approval.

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
- Maintain `PROJECT_STATUS.md`, `docs/SESSION_HANDOVER.md`, and
  `docs/learning_journal.md` as the project evolves.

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
- Handle Ollama being unavailable or timing out gracefully in future UI code.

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
- Current documented baseline: 228 tests passing (Milestone 3, Task 3.3). The
  Task 2.3 baseline before the upload-message follow-up was 97 tests; after
  that follow-up it was 103 tests, after Task 3.1 it was 138 tests, and after
  Task 3.2 it was 212 tests.

## How to resume work in a new session

Whenever a new OpenCode session starts:

1. Read `AGENTS.md`.
2. Read `PROJECT_STATUS.md`.
3. Read `docs/SESSION_HANDOVER.md`.
4. Read `docs/learning_journal.md`.
5. Inspect the current Git branch, status, and latest commit.
6. Inspect the actual code before making assumptions.
7. Identify the exact unfinished task.
8. Continue from the last verified stopping point rather than restarting
   completed work.

Do not ask the user to repeat information already documented in these files.
If the repository state conflicts with these documents, report the discrepancy
before making changes. At the end of every working session, update
`PROJECT_STATUS.md`, `docs/SESSION_HANDOVER.md`, and `docs/learning_journal.md`
as appropriate.
