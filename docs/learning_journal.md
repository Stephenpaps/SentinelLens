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
