"""Additive, versioned SQLite schema migrations for SentinelLens.

Existing databases were created before schema version tracking existed. The
first migration creates the baseline tables with ``IF NOT EXISTS`` and records
version 1, so historical databases keep all existing rows. Later migrations are
strictly additive: nullable telemetry metadata columns and separate QA run
tables. No existing table, column, constraint, or CSV column is removed or
renamed.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timezone

BASELINE_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS telemetry_events (
    event_id TEXT PRIMARY KEY,
    timestamp TEXT NOT NULL,
    response_time_ms REAL NOT NULL CHECK (response_time_ms > 0),
    error_count INTEGER NOT NULL CHECK (error_count >= 0),
    request_volume INTEGER NOT NULL CHECK (request_volume >= 0),
    cpu_utilization_pct REAL NOT NULL
        CHECK (cpu_utilization_pct BETWEEN 0 AND 100),
    memory_utilization_pct REAL NOT NULL
        CHECK (memory_utilization_pct BETWEEN 0 AND 100)
);

CREATE TABLE IF NOT EXISTS evaluation_labels (
    event_id TEXT PRIMARY KEY
        REFERENCES telemetry_events(event_id) ON DELETE CASCADE,
    is_anomaly INTEGER NOT NULL CHECK (is_anomaly IN (0, 1)),
    anomaly_type TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS model_runs (
    run_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    model_type TEXT NOT NULL,
    feature_names_json TEXT NOT NULL,
    n_estimators INTEGER NOT NULL CHECK (n_estimators >= 1),
    max_samples_json TEXT NOT NULL,
    contamination_json TEXT NOT NULL,
    random_state INTEGER NOT NULL CHECK (random_state >= 0),
    training_row_count INTEGER NOT NULL CHECK (training_row_count >= 1),
    prediction_count INTEGER NOT NULL CHECK (prediction_count >= 1),
    predicted_anomaly_count INTEGER NOT NULL CHECK (predicted_anomaly_count >= 0)
);

CREATE TABLE IF NOT EXISTS model_predictions (
    run_id TEXT NOT NULL
        REFERENCES model_runs(run_id) ON DELETE CASCADE,
    event_id TEXT NOT NULL
        REFERENCES telemetry_events(event_id) ON DELETE CASCADE,
    predicted_anomaly INTEGER NOT NULL CHECK (predicted_anomaly IN (0, 1)),
    anomaly_score REAL NOT NULL,
    PRIMARY KEY (run_id, event_id)
);

CREATE INDEX IF NOT EXISTS idx_telemetry_events_timestamp
    ON telemetry_events(timestamp);

CREATE INDEX IF NOT EXISTS idx_model_predictions_event_id
    ON model_predictions(event_id);
"""


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _table_columns(connection: sqlite3.Connection, table_name: str) -> set[str]:
    return {
        str(row[1])
        for row in connection.execute(f"PRAGMA table_info({table_name})").fetchall()
    }


def _apply_baseline(connection: sqlite3.Connection) -> None:
    connection.executescript(BASELINE_SCHEMA_SQL)


def _apply_telemetry_metadata(connection: sqlite3.Connection) -> None:
    columns = _table_columns(connection, "telemetry_events")
    additions = (
        ("endpoint", "TEXT"),
        ("http_method", "TEXT"),
        ("response_status", "INTEGER"),
        ("test_run_id", "TEXT"),
    )
    for name, declaration in additions:
        if name not in columns:
            connection.execute(
                f"ALTER TABLE telemetry_events ADD COLUMN {name} {declaration}"
            )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_telemetry_events_test_run_id "
        "ON telemetry_events(test_run_id)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_telemetry_events_endpoint "
        "ON telemetry_events(endpoint)"
    )


def _apply_qa_run_tables(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS test_runs (
            run_id TEXT PRIMARY KEY,
            started_at TEXT NOT NULL,
            finished_at TEXT,
            suite_name TEXT NOT NULL,
            status TEXT NOT NULL
                CHECK (status IN ('running', 'passed', 'failed', 'error')),
            base_url TEXT,
            test_count INTEGER NOT NULL CHECK (test_count >= 0),
            passed_count INTEGER NOT NULL CHECK (passed_count >= 0),
            failed_count INTEGER NOT NULL CHECK (failed_count >= 0),
            total_duration_ms REAL NOT NULL CHECK (total_duration_ms >= 0),
            notes TEXT
        );

        CREATE TABLE IF NOT EXISTS test_results (
            run_id TEXT NOT NULL
                REFERENCES test_runs(run_id) ON DELETE CASCADE,
            test_name TEXT NOT NULL,
            status TEXT NOT NULL
                CHECK (status IN ('passed', 'failed', 'skipped')),
            started_at TEXT NOT NULL,
            duration_ms REAL NOT NULL CHECK (duration_ms >= 0),
            error_message TEXT,
            PRIMARY KEY (run_id, test_name)
        );

        CREATE INDEX IF NOT EXISTS idx_test_runs_started_at
            ON test_runs(started_at);

        CREATE INDEX IF NOT EXISTS idx_test_results_run_id
            ON test_results(run_id);
        """
    )


@dataclass(frozen=True, slots=True)
class Migration:
    """One ordered, additive database schema migration."""

    version: int
    name: str
    apply: Callable[[sqlite3.Connection], None]


MIGRATIONS: tuple[Migration, ...] = (
    Migration(version=1, name="baseline_telemetry_schema", apply=_apply_baseline),
    Migration(
        version=2,
        name="telemetry_request_metadata",
        apply=_apply_telemetry_metadata,
    ),
    Migration(
        version=3,
        name="qa_test_runs_and_results",
        apply=_apply_qa_run_tables,
    ),
)
CURRENT_SCHEMA_VERSION = MIGRATIONS[-1].version


def _applied_versions(connection: sqlite3.Connection) -> set[int]:
    rows = connection.execute(
        "SELECT version FROM schema_migrations"
    ).fetchall()
    return {int(row[0]) for row in rows}


def run_migrations(connection: sqlite3.Connection) -> tuple[int, ...]:
    """Apply pending schema migrations in order and return their versions.

    The tracker table and each migration's tracker row are created on demand.
    Existing databases without a tracker are treated as baseline databases:
    the baseline DDL uses ``IF NOT EXISTS``, so existing data is preserved
    before later additive migrations run.
    """
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL
        )
        """
    )
    applied = _applied_versions(connection)
    newly_applied: list[int] = []
    for migration in MIGRATIONS:
        if migration.version in applied:
            continue
        migration.apply(connection)
        connection.execute(
            """
            INSERT INTO schema_migrations (version, name, applied_at)
            VALUES (?, ?, ?)
            """,
            (migration.version, migration.name, _utc_now_iso()),
        )
        newly_applied.append(migration.version)
    return tuple(newly_applied)


def applied_migrations(
    connection: sqlite3.Connection,
) -> tuple[tuple[int, str, str], ...]:
    """Return recorded migrations ordered by version."""
    rows = connection.execute(
        "SELECT version, name, applied_at FROM schema_migrations ORDER BY version"
    ).fetchall()
    return tuple((int(row[0]), str(row[1]), str(row[2])) for row in rows)


__all__ = [
    "BASELINE_SCHEMA_SQL",
    "CURRENT_SCHEMA_VERSION",
    "MIGRATIONS",
    "Migration",
    "applied_migrations",
    "run_migrations",
]
