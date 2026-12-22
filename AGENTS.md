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
- Planned for later milestones only: Streamlit, scikit-learn Isolation Forest,
  local Ollama, and a local instrumented demo web application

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
- **Milestone 2:** Streamlit monitoring dashboard backed by SQLite — not started.
- **Milestone 3:** ML-based anomaly detection using Isolation Forest — not started.
- **Milestone 4:** Evaluation using ground-truth labels — not started.
- **Milestone 5:** Local Ollama-based anomaly explanations — not started.
- **Milestone 6:** Local demo application with login and telemetry collection —
  not started.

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
- Current documented baseline: 34 tests passing (Milestone 1).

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
