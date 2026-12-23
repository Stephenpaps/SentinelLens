"""SQLite storage for SentinelLens telemetry and evaluation labels.

Telemetry events and evaluation labels live in separate tables so ground-truth
labels cannot accidentally be selected as model features.
"""

from __future__ import annotations

import math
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


@dataclass(frozen=True, slots=True)
class TelemetryOverview:
    """Read-only aggregate statistics for the dashboard overview.

    Telemetry statistics come only from ``telemetry_events``. Evaluation
    counts come only from the separate ``evaluation_labels`` table and are
    named explicitly so they cannot be mistaken for telemetry features.
    """

    total_events: int
    average_response_time_ms: float | None
    total_error_count: int
    events_with_errors: int
    evaluation_label_count: int
    evaluation_anomaly_count: int


def _validate_limit_offset(limit: int | None, offset: int) -> None:
    """Validate optional limit and offset arguments for query methods."""
    if limit is not None:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
            raise ValueError("limit must be a non-negative integer or None")
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("offset must be a non-negative integer")


def _escape_like(value: str) -> str:
    """Escape SQL LIKE wildcard characters using ``!`` as the escape char."""
    return value.replace("!", "!!").replace("%", "!%").replace("_", "!_")


def _validate_optional_text(value: str | None, name: str) -> str | None:
    """Validate an optional filter string and return it stripped."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{name} must be a string or None")
    text = value.strip()
    return text or None


def _validate_response_bound(value: float | None, name: str) -> None:
    """Validate an optional non-negative finite response-time bound."""
    if value is None:
        return
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
        or float(value) < 0
    ):
        raise ValueError(f"{name} must be a finite non-negative number or None")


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

    def fetch_overview(self) -> TelemetryOverview:
        """Return dashboard overview aggregates from both tables.

        Telemetry and evaluation-label aggregates are computed with separate
        queries and kept as separate fields on the result. An empty database
        returns zeros with ``average_response_time_ms`` set to ``None``.
        """
        with self._connection() as connection:
            event_row = connection.execute(
                """
                SELECT
                    COUNT(*) AS total_events,
                    AVG(response_time_ms) AS average_response_time_ms,
                    COALESCE(SUM(error_count), 0) AS total_error_count,
                    COALESCE(
                        SUM(CASE WHEN error_count > 0 THEN 1 ELSE 0 END), 0
                    ) AS events_with_errors
                FROM telemetry_events
                """
            ).fetchone()
            label_row = connection.execute(
                """
                SELECT
                    COUNT(*) AS evaluation_label_count,
                    COALESCE(
                        SUM(CASE WHEN is_anomaly = 1 THEN 1 ELSE 0 END), 0
                    ) AS evaluation_anomaly_count
                FROM evaluation_labels
                """
            ).fetchone()

        average = event_row["average_response_time_ms"]
        return TelemetryOverview(
            total_events=int(event_row["total_events"]),
            average_response_time_ms=(
                float(average) if average is not None else None
            ),
            total_error_count=int(event_row["total_error_count"]),
            events_with_errors=int(event_row["events_with_errors"]),
            evaluation_label_count=int(label_row["evaluation_label_count"]),
            evaluation_anomaly_count=(
                int(label_row["evaluation_anomaly_count"])
            ),
        )

    def query_events(
        self,
        *,
        event_id_contains: str | None = None,
        start_timestamp: str | None = None,
        end_timestamp: str | None = None,
        has_errors: bool | None = None,
        min_response_time_ms: float | None = None,
        max_response_time_ms: float | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> tuple[list[TelemetryEvent], int]:
        """Return filtered, paginated telemetry events and the match count.

        All filter values are passed as SQL parameters. Timestamps are
        compared as normalized UTC ISO 8601 strings. The returned total
        counts every matching event regardless of ``limit`` and ``offset``.
        Evaluation-label fields are never selected or joined here.
        """
        _validate_limit_offset(limit, offset)
        event_id_contains = _validate_optional_text(
            event_id_contains, "event_id_contains"
        )
        start_timestamp = _validate_optional_text(
            start_timestamp, "start_timestamp"
        )
        end_timestamp = _validate_optional_text(end_timestamp, "end_timestamp")
        if (
            start_timestamp is not None
            and end_timestamp is not None
            and start_timestamp > end_timestamp
        ):
            raise ValueError(
                "start_timestamp must be earlier than or equal to end_timestamp"
            )
        if has_errors is not None and not isinstance(has_errors, bool):
            raise ValueError("has_errors must be a bool or None")
        _validate_response_bound(
            min_response_time_ms, "min_response_time_ms"
        )
        _validate_response_bound(
            max_response_time_ms, "max_response_time_ms"
        )
        if (
            min_response_time_ms is not None
            and max_response_time_ms is not None
            and float(min_response_time_ms) > float(max_response_time_ms)
        ):
            raise ValueError(
                "min_response_time_ms must be less than or equal to "
                "max_response_time_ms"
            )

        clauses: list[str] = []
        params: list[object] = []
        if event_id_contains is not None:
            clauses.append("event_id LIKE ? ESCAPE '!'")
            params.append(f"%{_escape_like(event_id_contains)}%")
        if start_timestamp is not None:
            clauses.append("timestamp >= ?")
            params.append(start_timestamp)
        if end_timestamp is not None:
            clauses.append("timestamp <= ?")
            params.append(end_timestamp)
        if has_errors is not None:
            clauses.append("error_count > 0" if has_errors else "error_count = 0")
        if min_response_time_ms is not None:
            clauses.append("response_time_ms >= ?")
            params.append(float(min_response_time_ms))
        if max_response_time_ms is not None:
            clauses.append("response_time_ms <= ?")
            params.append(float(max_response_time_ms))

        where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        select_sql = """
            SELECT
                event_id,
                timestamp,
                response_time_ms,
                error_count,
                request_volume,
                cpu_utilization_pct,
                memory_utilization_pct
            FROM telemetry_events
        """
        with self._connection() as connection:
            total_row = connection.execute(
                f"SELECT COUNT(*) AS count FROM telemetry_events{where_sql}",
                params,
            ).fetchone()
            total = int(total_row["count"])
            if limit is None:
                rows = connection.execute(
                    f"{select_sql}{where_sql} "
                    "ORDER BY timestamp, event_id LIMIT -1 OFFSET ?",
                    (*params, offset),
                ).fetchall()
            else:
                rows = connection.execute(
                    f"{select_sql}{where_sql} "
                    "ORDER BY timestamp, event_id LIMIT ? OFFSET ?",
                    (*params, limit, offset),
                ).fetchall()
        return [self._row_to_event(row) for row in rows], total

    def query_labels(
        self,
        *,
        limit: int | None = None,
        offset: int = 0,
    ) -> tuple[list[GroundTruthLabel], int]:
        """Return paginated evaluation labels and the total label count.

        Labels are read only from ``evaluation_labels`` and are never joined
        to or mixed with telemetry feature queries.
        """
        _validate_limit_offset(limit, offset)
        with self._connection() as connection:
            total_row = connection.execute(
                "SELECT COUNT(*) AS count FROM evaluation_labels"
            ).fetchone()
            total = int(total_row["count"])
            if limit is None:
                rows = connection.execute(
                    """
                    SELECT event_id, is_anomaly, anomaly_type
                    FROM evaluation_labels
                    ORDER BY event_id
                    LIMIT -1 OFFSET ?
                    """,
                    (offset,),
                ).fetchall()
            else:
                rows = connection.execute(
                    """
                    SELECT event_id, is_anomaly, anomaly_type
                    FROM evaluation_labels
                    ORDER BY event_id
                    LIMIT ? OFFSET ?
                    """,
                    (limit, offset),
                ).fetchall()
        labels = [
            GroundTruthLabel(
                event_id=row["event_id"],
                is_anomaly=row["is_anomaly"],
                anomaly_type=row["anomaly_type"],
            )
            for row in rows
        ]
        return labels, total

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
