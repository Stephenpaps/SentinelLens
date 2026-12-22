"""SQLite storage for SentinelLens telemetry and evaluation labels.

Telemetry events and evaluation labels live in separate tables so ground-truth
labels cannot accidentally be selected as model features.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from src.data.generate import GroundTruthLabel, TelemetryEvent

DEFAULT_DATABASE_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "sentinel_lens.db"
)

_SCHEMA_SQL = """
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

CREATE INDEX IF NOT EXISTS idx_telemetry_events_timestamp
    ON telemetry_events(timestamp);
"""


@dataclass(frozen=True, slots=True)
class InsertSummary:
    """Counts returned after inserting records into SQLite."""

    inserted: int
    skipped: int


class TelemetryDatabase:
    """Small SQLite repository for telemetry events and evaluation labels."""

    def __init__(self, db_path: str | Path = DEFAULT_DATABASE_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        """Open a connection, commit on success, and roll back on error."""
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        """Create tables and indexes if they do not already exist."""
        with self._connection() as connection:
            connection.executescript(_SCHEMA_SQL)

    def insert_events(
        self, events: Iterable[TelemetryEvent]
    ) -> InsertSummary:
        """Insert telemetry events, ignoring duplicate event IDs."""
        rows = [
            (
                event.event_id,
                event.timestamp,
                event.response_time_ms,
                event.error_count,
                event.request_volume,
                event.cpu_utilization_pct,
                event.memory_utilization_pct,
            )
            for event in events
        ]
        if not rows:
            return InsertSummary(inserted=0, skipped=0)

        with self._connection() as connection:
            before = connection.total_changes
            connection.executemany(
                """
                INSERT OR IGNORE INTO telemetry_events (
                    event_id,
                    timestamp,
                    response_time_ms,
                    error_count,
                    request_volume,
                    cpu_utilization_pct,
                    memory_utilization_pct
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            inserted = connection.total_changes - before
        return InsertSummary(inserted=inserted, skipped=len(rows) - inserted)

    def insert_labels(
        self, labels: Iterable[GroundTruthLabel]
    ) -> InsertSummary:
        """Insert evaluation labels, ignoring duplicates.

        The foreign key requires each label's event to exist in
        ``telemetry_events``. A missing event raises ``sqlite3.IntegrityError``
        and rolls back the whole batch.
        """
        rows = [
            (label.event_id, label.is_anomaly, label.anomaly_type)
            for label in labels
        ]
        if not rows:
            return InsertSummary(inserted=0, skipped=0)

        with self._connection() as connection:
            before = connection.total_changes
            connection.executemany(
                """
                INSERT OR IGNORE INTO evaluation_labels (
                    event_id,
                    is_anomaly,
                    anomaly_type
                ) VALUES (?, ?, ?)
                """,
                rows,
            )
            inserted = connection.total_changes - before
        return InsertSummary(inserted=inserted, skipped=len(rows) - inserted)

    def fetch_events(
        self, limit: int | None = None, offset: int = 0
    ) -> list[TelemetryEvent]:
        """Return telemetry events ordered by timestamp and event ID."""
        if limit is not None and limit < 0:
            raise ValueError("limit must be at least 0 or None")
        if offset < 0:
            raise ValueError("offset must be at least 0")

        base_query = """
            SELECT
                event_id,
                timestamp,
                response_time_ms,
                error_count,
                request_volume,
                cpu_utilization_pct,
                memory_utilization_pct
            FROM telemetry_events
            ORDER BY timestamp, event_id
        """
        with self._connection() as connection:
            if limit is None:
                rows = connection.execute(
                    base_query + " LIMIT -1 OFFSET ?", (offset,)
                ).fetchall()
            else:
                rows = connection.execute(
                    base_query + " LIMIT ? OFFSET ?", (limit, offset)
                ).fetchall()
        return [self._row_to_event(row) for row in rows]

    def get_event(self, event_id: str) -> TelemetryEvent | None:
        """Return one telemetry event by ID, or None if not found."""
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT
                    event_id,
                    timestamp,
                    response_time_ms,
                    error_count,
                    request_volume,
                    cpu_utilization_pct,
                    memory_utilization_pct
                FROM telemetry_events
                WHERE event_id = ?
                """,
                (event_id,),
            ).fetchone()
        return self._row_to_event(row) if row is not None else None

    def fetch_labels(self) -> list[GroundTruthLabel]:
        """Return all evaluation labels ordered by event ID."""
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT event_id, is_anomaly, anomaly_type
                FROM evaluation_labels
                ORDER BY event_id
                """
            ).fetchall()
        return [
            GroundTruthLabel(
                event_id=row["event_id"],
                is_anomaly=row["is_anomaly"],
                anomaly_type=row["anomaly_type"],
            )
            for row in rows
        ]

    def get_label(self, event_id: str) -> GroundTruthLabel | None:
        """Return one evaluation label by event ID, or None if not found."""
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT event_id, is_anomaly, anomaly_type
                FROM evaluation_labels
                WHERE event_id = ?
                """,
                (event_id,),
            ).fetchone()
        if row is None:
            return None
        return GroundTruthLabel(
            event_id=row["event_id"],
            is_anomaly=row["is_anomaly"],
            anomaly_type=row["anomaly_type"],
        )

    def event_ids(self) -> set[str]:
        """Return the set of stored telemetry event IDs."""
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT event_id FROM telemetry_events"
            ).fetchall()
        return {row["event_id"] for row in rows}

    def count_events(self) -> int:
        """Return the number of stored telemetry events."""
        with self._connection() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS count FROM telemetry_events"
            ).fetchone()
        return int(row["count"])

    def count_labels(self) -> int:
        """Return the number of stored evaluation labels."""
        with self._connection() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS count FROM evaluation_labels"
            ).fetchone()
        return int(row["count"])

    @staticmethod
    def _row_to_event(row: sqlite3.Row) -> TelemetryEvent:
        return TelemetryEvent(
            event_id=row["event_id"],
            timestamp=row["timestamp"],
            response_time_ms=row["response_time_ms"],
            error_count=row["error_count"],
            request_volume=row["request_volume"],
            cpu_utilization_pct=row["cpu_utilization_pct"],
            memory_utilization_pct=row["memory_utilization_pct"],
        )
