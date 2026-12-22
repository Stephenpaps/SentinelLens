# SentinelLens Project Status

Last updated: 2026-12-23

## Project overview

SentinelLens is a local, privacy-conscious software QA anomaly monitoring
application. It currently provides a verified synthetic telemetry pipeline:
data generation, CSV validation and ingestion, separate evaluation-label
handling, and SQLite storage. Dashboard, machine learning, evaluation, Ollama,
and live telemetry collection are planned for later milestones.

## Current milestone

- **Milestone 1 — Telemetry foundation:** complete.
- **Milestone 2 — Streamlit dashboard:** not started.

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

## Current implementation

- The default generated dataset in `data/raw/` contains 5,000 telemetry events
  and 5,000 matching labels, including 250 injected anomalies.
- The local SQLite database `data/sentinel_lens.db` contains 5,000 telemetry
  events and 5,000 evaluation labels after import.
- Generated CSV files and SQLite databases are ignored by Git and must be
  recreated locally using the documented commands.

## Existing modules and responsibilities

| Module | Responsibility |
|---|---|
| `src/data/generate.py` | Generate deterministic synthetic telemetry and labels; write CSV files and provide generator CLI |
| `src/data/ingestion.py` | Validate telemetry and label CSV headers/rows; report issues; skip malformed rows and duplicates |
| `src/data/storage.py` | SQLite schema and repository for telemetry events and evaluation labels |
| `src/data/importer.py` | Orphan-safe, idempotent CSV-to-SQLite import workflow and CLI |
| `app.py` | Empty placeholder for the future Streamlit dashboard |
| `src/features/`, `src/models/`, `src/llm/`, `src/reports/` | Empty placeholder packages for future milestones |

## Dependencies

- Python 3 (tested with Python 3.14.11)
- Runtime: Python standard library only (`csv`, `sqlite3`, `random`, `math`,
  `dataclasses`, `datetime`, `argparse`, `pathlib`)
- Test dependency: `pytest>=8.0` (latest local run: pytest 9.2.0)
- Planned but not installed/implemented: Streamlit, scikit-learn, Ollama.

## Tests

- Latest result: **34 passed** (2026-12-23), command:
  `.venv/bin/python -m pytest -q`
- Test files:
  - `tests/test_generate.py` (16 tests)
  - `tests/test_ingestion.py` (10 tests)
  - `tests/test_storage.py` (6 tests)
  - `tests/test_importer.py` (2 tests)

## Database status

- Local path: `data/sentinel_lens.db` (ignored by Git)
- Tables: `telemetry_events`, `evaluation_labels`
- Stored telemetry events: 5,000
- Stored evaluation labels: 5,000
- Injected anomalies: 250 (`error_burst`: 67, `resource_pressure`: 58,
  `latency_spike`: 59, `traffic_surge`: 66)
- Re-importing the same CSV files inserts 0 records and skips all duplicates.

## GitHub publication status

- Repository branch: `master` (no remote configured at last check).
- Initial commit message: `Initial release: SentinelLens telemetry foundation`.
- Commit hash: check `git log -1 --format=%H` (hash cannot be embedded in the
  commit that creates this file).
- Push status: **not pushed** — no `origin` remote is configured. A GitHub
  repository URL and explicit visibility confirmation are required before
  pushing.

## Known issues

- No GitHub remote exists yet; push is pending user-provided URL and visibility.
- Dashboard, anomaly detection, evaluation reporting, Ollama integration, and
  demo web telemetry collection are not implemented yet.
- Generated CSV files and SQLite database are not versioned; recreate them
  after cloning.
- Synthetic anomaly labels represent injected simulation scenarios, not real
  production defects.

## Next milestone

**Milestone 2 — Streamlit monitoring dashboard backed by SQLite.**

## Immediate next task

1. Obtain the GitHub repository URL and visibility confirmation from the user,
   add the remote, verify it, and push the initial commit.
2. After explicit approval to begin Milestone 2, design and implement the
   read-only Streamlit dashboard and CSV upload flow using the existing
   ingestion and storage modules.
