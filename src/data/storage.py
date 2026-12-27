"""SQLite storage for SentinelLens telemetry, labels, and model outputs.

Telemetry events, evaluation labels, and model outputs live in separate tables
so ground-truth labels cannot accidentally be selected as model features and
model predictions remain traceable but independent from telemetry rows.
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from src.data.generate import GroundTruthLabel, TelemetryEvent
from src.data.migrations import (
    CURRENT_SCHEMA_VERSION,
    applied_migrations,
    run_migrations,
)

DEFAULT_DATABASE_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "sentinel_lens.db"
)

COLLECTED_ENDPOINT_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
ALLOWED_HTTP_METHODS = frozenset(
    {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"}
)
TEST_RUN_STATUSES = frozenset({"running", "passed", "failed", "error"})
TEST_RESULT_STATUSES = frozenset({"passed", "failed", "skipped"})


@dataclass(frozen=True, slots=True)
class InsertSummary:
    """Counts returned after inserting records into SQLite."""

    inserted: int
    skipped: int


@dataclass(frozen=True, slots=True)
class TelemetryOverview:
    """Read-only aggregate statistics for the dashboard overview.

    Telemetry statistics come only from ``telemetry_events``. Evaluation
    counts come only from the separate ``evaluation_labels`` table, and model
    output counts come only from the separate ``model_runs`` and
    ``model_predictions`` tables. All sections are named explicitly so they
    cannot be confused with each other.
    """

    total_events: int
    average_response_time_ms: float | None
    total_error_count: int
    events_with_errors: int
    evaluation_label_count: int
    evaluation_anomaly_count: int
    model_run_count: int = 0
    model_prediction_count: int = 0
    predicted_anomaly_count: int = 0


@dataclass(frozen=True, slots=True)
class ModelRunMetadata:
    """Validated metadata supplied when storing a model run.

    Prediction counts are computed from the predictions inserted with the run
    and returned as part of :class:`StoredModelRun`.
    """

    run_id: str
    created_at: str
    model_type: str
    feature_names: tuple[str, ...]
    n_estimators: int
    max_samples: int | float | str
    contamination: float | str
    random_state: int
    training_row_count: int

    def __post_init__(self) -> None:
        for name, value in (
            ("run_id", self.run_id),
            ("created_at", self.created_at),
            ("model_type", self.model_type),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")
        if not isinstance(self.feature_names, tuple) or not self.feature_names:
            raise ValueError("feature_names must be a non-empty tuple")
        for index, feature_name in enumerate(self.feature_names):
            if not isinstance(feature_name, str) or not feature_name.strip():
                raise ValueError(
                    f"feature_names[{index}] must be a non-empty string"
                )
        if len(set(self.feature_names)) != len(self.feature_names):
            raise ValueError("feature_names must be unique")
        if (
            isinstance(self.n_estimators, bool)
            or not isinstance(self.n_estimators, int)
            or self.n_estimators < 1
        ):
            raise ValueError("n_estimators must be an integer of at least 1")
        if isinstance(self.max_samples, str):
            if self.max_samples != "auto":
                raise ValueError("max_samples string value must be 'auto'")
        elif isinstance(self.max_samples, bool):
            raise ValueError(
                "max_samples must be 'auto', a positive integer, or a "
                "finite float in (0, 1]"
            )
        elif isinstance(self.max_samples, int):
            if self.max_samples < 1:
                raise ValueError(
                    "max_samples must be an integer of at least 1"
                )
        elif isinstance(self.max_samples, float):
            if (
                not math.isfinite(self.max_samples)
                or not 0.0 < self.max_samples <= 1.0
            ):
                raise ValueError(
                    "max_samples must be a finite float in (0, 1]"
                )
        else:
            raise ValueError(
                "max_samples must be 'auto', a positive integer, or a "
                "finite float in (0, 1]"
            )
        if isinstance(self.contamination, str):
            if self.contamination != "auto":
                raise ValueError("contamination string value must be 'auto'")
        elif isinstance(self.contamination, bool) or not isinstance(
            self.contamination, (int, float)
        ):
            raise ValueError(
                "contamination must be 'auto' or a finite number in (0, 0.5]"
            )
        else:
            contamination = float(self.contamination)
            if not math.isfinite(contamination) or not 0.0 < contamination <= 0.5:
                raise ValueError("contamination must be a finite number in (0, 0.5]")
        if (
            isinstance(self.random_state, bool)
            or not isinstance(self.random_state, int)
            or not 0 <= self.random_state < 2**32
        ):
            raise ValueError(
                "random_state must be an integer between 0 and 2**32 - 1"
            )
        if (
            isinstance(self.training_row_count, bool)
            or not isinstance(self.training_row_count, int)
            or self.training_row_count < 1
        ):
            raise ValueError("training_row_count must be an integer of at least 1")


@dataclass(frozen=True, slots=True)
class StoredModelRun:
    """A persisted model run and its stored prediction counts."""

    run_id: str
    created_at: str
    model_type: str
    feature_names: tuple[str, ...]
    n_estimators: int
    max_samples: int | float | str
    contamination: float | str
    random_state: int
    training_row_count: int
    prediction_count: int
    predicted_anomaly_count: int


@dataclass(frozen=True, slots=True)
class ModelPrediction:
    """One stored model prediction aligned to a telemetry event ID."""

    event_id: str
    predicted_anomaly: bool
    anomaly_score: float

    def __post_init__(self) -> None:
        if not isinstance(self.event_id, str) or not self.event_id.strip():
            raise ValueError("event_id must be a non-empty string")
        if not isinstance(self.predicted_anomaly, bool):
            raise ValueError("predicted_anomaly must be a bool")
        if isinstance(self.anomaly_score, bool) or not isinstance(
            self.anomaly_score, (int, float)
        ):
            raise ValueError("anomaly_score must be a finite number")
        try:
            score = float(self.anomaly_score)
        except OverflowError:
            raise ValueError("anomaly_score must be a finite number") from None
        if not math.isfinite(score):
            raise ValueError("anomaly_score must be a finite number")


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _validate_non_empty_text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value.strip()


def _validate_optional_text_field(value: object, name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{name} must be a string or None")
    text = value.strip()
    return text or None


def _validate_utc_timestamp(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty UTC ISO 8601 timestamp")
    text = value.strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(
            f"{name} must be a non-empty UTC ISO 8601 timestamp"
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(None):
        raise ValueError(f"{name} must use UTC")
    return text


def _validate_non_negative_int_value(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a non-negative integer")
    return value


def _validate_finite_number(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number")
    try:
        number = float(value)
    except OverflowError:
        raise ValueError(f"{name} must be a finite number") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number")
    return number


@dataclass(frozen=True, slots=True)
class CollectedTelemetryEvent:
    """One privacy-safe request observation stored as telemetry.

    ``endpoint`` is a fixed route label, never a raw request path or query
    string. The four metadata columns are nullable for historical generated
    telemetry rows; this dataclass is only used for collected request rows.
    """

    event_id: str
    timestamp: str
    endpoint: str
    http_method: str
    response_status: int
    response_time_ms: float
    error_count: int
    request_volume: int
    cpu_utilization_pct: float
    memory_utilization_pct: float
    test_run_id: str | None = None

    def __post_init__(self) -> None:
        _validate_non_empty_text(self.event_id, "event_id")
        _validate_utc_timestamp(self.timestamp, "timestamp")
        if not isinstance(self.endpoint, str) or not COLLECTED_ENDPOINT_PATTERN.match(
            self.endpoint
        ):
            raise ValueError(
                "endpoint must be a safe lowercase route label"
            )
        if self.http_method not in ALLOWED_HTTP_METHODS:
            raise ValueError("http_method must be an allowed uppercase HTTP method")
        if (
            isinstance(self.response_status, bool)
            or not isinstance(self.response_status, int)
            or not 100 <= self.response_status <= 599
        ):
            raise ValueError("response_status must be an integer HTTP status")
        response_time = _validate_finite_number(
            self.response_time_ms, "response_time_ms"
        )
        if response_time <= 0.0:
            raise ValueError("response_time_ms must be greater than 0")
        _validate_non_negative_int_value(self.error_count, "error_count")
        _validate_non_negative_int_value(self.request_volume, "request_volume")
        cpu = _validate_finite_number(
            self.cpu_utilization_pct, "cpu_utilization_pct"
        )
        memory = _validate_finite_number(
            self.memory_utilization_pct, "memory_utilization_pct"
        )
        if not 0.0 <= cpu <= 100.0:
            raise ValueError("cpu_utilization_pct must be between 0 and 100")
        if not 0.0 <= memory <= 100.0:
            raise ValueError("memory_utilization_pct must be between 0 and 100")
        if self.test_run_id is not None:
            _validate_non_empty_text(self.test_run_id, "test_run_id")


@dataclass(frozen=True, slots=True)
class TestRun:
    """One stored Playwright QA test run."""

    __test__ = False

    run_id: str
    started_at: str
    finished_at: str | None
    suite_name: str
    status: str
    base_url: str | None
    test_count: int
    passed_count: int
    failed_count: int
    total_duration_ms: float
    notes: str | None = None

    def __post_init__(self) -> None:
        _validate_non_empty_text(self.run_id, "run_id")
        _validate_utc_timestamp(self.started_at, "started_at")
        if self.finished_at is not None:
            _validate_utc_timestamp(self.finished_at, "finished_at")
        _validate_non_empty_text(self.suite_name, "suite_name")
        if self.status not in TEST_RUN_STATUSES:
            raise ValueError("status must be a supported test-run status")
        if self.base_url is not None:
            _validate_non_empty_text(self.base_url, "base_url")
        for name, value in (
            ("test_count", self.test_count),
            ("passed_count", self.passed_count),
            ("failed_count", self.failed_count),
        ):
            _validate_non_negative_int_value(value, name)
        if self.passed_count + self.failed_count > self.test_count:
            raise ValueError(
                "passed_count plus failed_count cannot exceed test_count"
            )
        duration = _validate_finite_number(
            self.total_duration_ms, "total_duration_ms"
        )
        if duration < 0.0:
            raise ValueError("total_duration_ms must be non-negative")
        if self.notes is not None:
            _validate_optional_text_field(self.notes, "notes")


@dataclass(frozen=True, slots=True)
class TestResult:
    """One stored test-case result belonging to a QA test run."""

    __test__ = False

    run_id: str
    test_name: str
    status: str
    started_at: str
    duration_ms: float
    error_message: str | None = None

    def __post_init__(self) -> None:
        _validate_non_empty_text(self.run_id, "run_id")
        _validate_non_empty_text(self.test_name, "test_name")
        if self.status not in TEST_RESULT_STATUSES:
            raise ValueError("status must be a supported test-result status")
        _validate_utc_timestamp(self.started_at, "started_at")
        duration = _validate_finite_number(self.duration_ms, "duration_ms")
        if duration < 0.0:
            raise ValueError("duration_ms must be non-negative")
        if self.error_message is not None and not isinstance(
            self.error_message, str
        ):
            raise ValueError("error_message must be a string or None")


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
    """Small SQLite repository for telemetry, labels, and model outputs."""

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
        """Create or additively migrate the SQLite schema."""
        with self._connection() as connection:
            run_migrations(connection)

    def schema_version(self) -> int:
        """Return the highest applied schema migration version."""
        with self._connection() as connection:
            row = connection.execute(
                "SELECT COALESCE(MAX(version), 0) AS version FROM schema_migrations"
            ).fetchone()
        return int(row["version"])

    @property
    def current_schema_version(self) -> int:
        """Return the schema version expected by this codebase."""
        return CURRENT_SCHEMA_VERSION

    def get_applied_migrations(self) -> tuple[tuple[int, str, str], ...]:
        """Return applied migration records as ``(version, name, applied_at)``."""
        with self._connection() as connection:
            return applied_migrations(connection)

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

    def insert_collected_events(
        self, events: Iterable[CollectedTelemetryEvent]
    ) -> InsertSummary:
        """Insert collected request telemetry rows, ignoring duplicate IDs.

        Collected rows populate the additive endpoint, HTTP method, response
        status, and test-run metadata columns while keeping all canonical
        numeric telemetry columns valid. Historical CSV/generated rows keep
        NULL metadata values.
        """
        collected = tuple(events)
        rows = []
        for index, event in enumerate(collected):
            if not isinstance(event, CollectedTelemetryEvent):
                raise TypeError(
                    f"events[{index}] must be a CollectedTelemetryEvent"
                )
            rows.append(
                (
                    event.event_id,
                    event.timestamp,
                    event.response_time_ms,
                    event.error_count,
                    event.request_volume,
                    event.cpu_utilization_pct,
                    event.memory_utilization_pct,
                    event.endpoint,
                    event.http_method,
                    event.response_status,
                    event.test_run_id,
                )
            )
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
                    memory_utilization_pct,
                    endpoint,
                    http_method,
                    response_status,
                    test_run_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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

    def insert_model_run(
        self,
        metadata: ModelRunMetadata,
        predictions: Iterable[ModelPrediction],
    ) -> StoredModelRun:
        """Store one model run and its event-aligned predictions.

        The run row and all prediction rows are written in a single
        transaction. Re-inserting an identical ``run_id`` is idempotent and
        returns the stored run; reusing a ``run_id`` with different metadata or
        predictions raises ``ValueError``. Predictions reference stored
        telemetry events, and evaluation labels are never read or modified.
        """
        if not isinstance(metadata, ModelRunMetadata):
            raise TypeError("metadata must be a ModelRunMetadata")
        prediction_rows = tuple(predictions)
        for index, prediction in enumerate(prediction_rows):
            if not isinstance(prediction, ModelPrediction):
                raise TypeError(
                    f"predictions[{index}] must be a ModelPrediction"
                )
        if not prediction_rows:
            raise ValueError("at least one prediction is required")
        event_ids = [prediction.event_id for prediction in prediction_rows]
        if len(set(event_ids)) != len(event_ids):
            raise ValueError("prediction event IDs must be unique")
        predicted_anomaly_count = sum(
            1 for prediction in prediction_rows if prediction.predicted_anomaly
        )
        prediction_count = len(prediction_rows)
        prediction_map = {
            prediction.event_id: (
                prediction.predicted_anomaly,
                float(prediction.anomaly_score),
            )
            for prediction in prediction_rows
        }

        with self._connection() as connection:
            existing_row = connection.execute(
                """
                SELECT
                    run_id,
                    created_at,
                    model_type,
                    feature_names_json,
                    n_estimators,
                    max_samples_json,
                    contamination_json,
                    random_state,
                    training_row_count,
                    prediction_count,
                    predicted_anomaly_count
                FROM model_runs
                WHERE run_id = ?
                """,
                (metadata.run_id,),
            ).fetchone()
            if existing_row is not None:
                existing = self._row_to_stored_model_run(existing_row)
                metadata_matches = (
                    existing.created_at == metadata.created_at
                    and existing.model_type == metadata.model_type
                    and existing.feature_names == metadata.feature_names
                    and existing.n_estimators == metadata.n_estimators
                    and existing.max_samples == metadata.max_samples
                    and existing.contamination == metadata.contamination
                    and existing.random_state == metadata.random_state
                    and existing.training_row_count
                    == metadata.training_row_count
                    and existing.prediction_count == prediction_count
                    and existing.predicted_anomaly_count
                    == predicted_anomaly_count
                )
                if not metadata_matches:
                    raise ValueError(
                        f"model run {metadata.run_id!r} already exists with "
                        "different metadata"
                    )
                stored_predictions = connection.execute(
                    """
                    SELECT event_id, predicted_anomaly, anomaly_score
                    FROM model_predictions
                    WHERE run_id = ?
                    """,
                    (metadata.run_id,),
                ).fetchall()
                stored_map = {
                    row["event_id"]: (
                        bool(row["predicted_anomaly"]),
                        float(row["anomaly_score"]),
                    )
                    for row in stored_predictions
                }
                if stored_map != prediction_map:
                    raise ValueError(
                        f"model run {metadata.run_id!r} already exists with "
                        "different predictions"
                    )
                return existing

            connection.execute(
                """
                INSERT INTO model_runs (
                    run_id,
                    created_at,
                    model_type,
                    feature_names_json,
                    n_estimators,
                    max_samples_json,
                    contamination_json,
                    random_state,
                    training_row_count,
                    prediction_count,
                    predicted_anomaly_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    metadata.run_id,
                    metadata.created_at,
                    metadata.model_type,
                    json.dumps(list(metadata.feature_names)),
                    metadata.n_estimators,
                    json.dumps(metadata.max_samples),
                    json.dumps(metadata.contamination),
                    metadata.random_state,
                    metadata.training_row_count,
                    prediction_count,
                    predicted_anomaly_count,
                ),
            )
            connection.executemany(
                """
                INSERT INTO model_predictions (
                    run_id,
                    event_id,
                    predicted_anomaly,
                    anomaly_score
                ) VALUES (?, ?, ?, ?)
                """,
                [
                    (
                        metadata.run_id,
                        prediction.event_id,
                        int(prediction.predicted_anomaly),
                        float(prediction.anomaly_score),
                    )
                    for prediction in prediction_rows
                ],
            )
        return StoredModelRun(
            run_id=metadata.run_id,
            created_at=metadata.created_at,
            model_type=metadata.model_type,
            feature_names=metadata.feature_names,
            n_estimators=metadata.n_estimators,
            max_samples=metadata.max_samples,
            contamination=metadata.contamination,
            random_state=metadata.random_state,
            training_row_count=metadata.training_row_count,
            prediction_count=prediction_count,
            predicted_anomaly_count=predicted_anomaly_count,
        )

    def fetch_model_runs(
        self, limit: int | None = None, offset: int = 0
    ) -> list[StoredModelRun]:
        """Return stored model runs, newest first, with optional pagination."""
        _validate_limit_offset(limit, offset)
        base_query = """
            SELECT
                run_id,
                created_at,
                model_type,
                feature_names_json,
                n_estimators,
                max_samples_json,
                contamination_json,
                random_state,
                training_row_count,
                prediction_count,
                predicted_anomaly_count
            FROM model_runs
            ORDER BY created_at DESC, run_id DESC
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
        return [self._row_to_stored_model_run(row) for row in rows]

    def get_model_run(self, run_id: str) -> StoredModelRun | None:
        """Return one stored model run by ID, or None if not found."""
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must be a non-empty string")
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT
                    run_id,
                    created_at,
                    model_type,
                    feature_names_json,
                    n_estimators,
                    max_samples_json,
                    contamination_json,
                    random_state,
                    training_row_count,
                    prediction_count,
                    predicted_anomaly_count
                FROM model_runs
                WHERE run_id = ?
                """,
                (run_id,),
            ).fetchone()
        return self._row_to_stored_model_run(row) if row is not None else None

    def count_model_runs(self) -> int:
        """Return the number of stored model runs."""
        with self._connection() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS count FROM model_runs"
            ).fetchone()
        return int(row["count"])

    def fetch_model_predictions(
        self,
        run_id: str,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[ModelPrediction]:
        """Return stored predictions for a run ordered by event ID."""
        predictions, _ = self.query_model_predictions(
            run_id, limit=limit, offset=offset
        )
        return predictions

    def query_model_predictions(
        self,
        run_id: str,
        *,
        limit: int | None = None,
        offset: int = 0,
    ) -> tuple[list[ModelPrediction], int]:
        """Return paginated stored predictions for a run and the total count."""
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must be a non-empty string")
        _validate_limit_offset(limit, offset)
        with self._connection() as connection:
            total_row = connection.execute(
                """
                SELECT COUNT(*) AS count
                FROM model_predictions
                WHERE run_id = ?
                """,
                (run_id,),
            ).fetchone()
            total = int(total_row["count"])
            if limit is None:
                rows = connection.execute(
                    """
                    SELECT event_id, predicted_anomaly, anomaly_score
                    FROM model_predictions
                    WHERE run_id = ?
                    ORDER BY event_id
                    LIMIT -1 OFFSET ?
                    """,
                    (run_id, offset),
                ).fetchall()
            else:
                rows = connection.execute(
                    """
                    SELECT event_id, predicted_anomaly, anomaly_score
                    FROM model_predictions
                    WHERE run_id = ?
                    ORDER BY event_id
                    LIMIT ? OFFSET ?
                    """,
                    (run_id, limit, offset),
                ).fetchall()
        return (
            [self._row_to_model_prediction(row) for row in rows],
            total,
        )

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

    def fetch_collected_events(
        self,
        *,
        test_run_id: str | None = None,
        endpoint: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[CollectedTelemetryEvent]:
        """Return collected demo request rows, optionally filtered and paged.

        Rows imported from historical CSV files have NULL endpoint metadata
        and are not returned. Raw paths, query strings, form values, headers,
        cookies, credentials, and user content are never stored in these rows.
        """
        _validate_limit_offset(limit, offset)
        test_run_id = _validate_optional_text(test_run_id, "test_run_id")
        endpoint = _validate_optional_text(endpoint, "endpoint")
        if endpoint is not None and not COLLECTED_ENDPOINT_PATTERN.match(endpoint):
            raise ValueError("endpoint must be a safe lowercase route label")
        clauses = [
            "endpoint IS NOT NULL",
            "http_method IS NOT NULL",
            "response_status IS NOT NULL",
        ]
        params: list[object] = []
        if test_run_id is not None:
            clauses.append("test_run_id = ?")
            params.append(test_run_id)
        if endpoint is not None:
            clauses.append("endpoint = ?")
            params.append(endpoint)
        where_sql = " WHERE " + " AND ".join(clauses)
        base_query = f"""
            SELECT
                event_id,
                timestamp,
                endpoint,
                http_method,
                response_status,
                response_time_ms,
                error_count,
                request_volume,
                cpu_utilization_pct,
                memory_utilization_pct,
                test_run_id
            FROM telemetry_events{where_sql}
            ORDER BY timestamp, event_id
        """
        with self._connection() as connection:
            if limit is None:
                rows = connection.execute(
                    base_query + " LIMIT -1 OFFSET ?", (*params, offset)
                ).fetchall()
            else:
                rows = connection.execute(
                    base_query + " LIMIT ? OFFSET ?",
                    (*params, limit, offset),
                ).fetchall()
        return [self._row_to_collected_event(row) for row in rows]

    def count_collected_events(
        self, *, test_run_id: str | None = None
    ) -> int:
        """Return the number of collected request rows."""
        test_run_id = _validate_optional_text(test_run_id, "test_run_id")
        clauses = [
            "endpoint IS NOT NULL",
            "http_method IS NOT NULL",
            "response_status IS NOT NULL",
        ]
        params: list[object] = []
        if test_run_id is not None:
            clauses.append("test_run_id = ?")
            params.append(test_run_id)
        where_sql = " WHERE " + " AND ".join(clauses)
        with self._connection() as connection:
            row = connection.execute(
                f"SELECT COUNT(*) AS count FROM telemetry_events{where_sql}",
                params,
            ).fetchone()
        return int(row["count"])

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

    def start_test_run(
        self,
        run_id: str,
        suite_name: str,
        *,
        started_at: str | None = None,
        base_url: str | None = None,
        notes: str | None = None,
    ) -> TestRun:
        """Create a running Playwright QA test-run row with unique run ID."""
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must be a non-empty string")
        if not isinstance(suite_name, str) or not suite_name.strip():
            raise ValueError("suite_name must be a non-empty string")
        run = TestRun(
            run_id=run_id.strip(),
            started_at=(
                _utc_now_iso()
                if started_at is None
                else _validate_utc_timestamp(started_at, "started_at")
            ),
            finished_at=None,
            suite_name=suite_name.strip(),
            status="running",
            base_url=_validate_optional_text_field(base_url, "base_url"),
            test_count=0,
            passed_count=0,
            failed_count=0,
            total_duration_ms=0.0,
            notes=_validate_optional_text_field(notes, "notes"),
        )
        with self._connection() as connection:
            existing = connection.execute(
                "SELECT run_id FROM test_runs WHERE run_id = ?",
                (run.run_id,),
            ).fetchone()
            if existing is not None:
                raise ValueError(f"test run {run.run_id!r} already exists")
            connection.execute(
                """
                INSERT INTO test_runs (
                    run_id,
                    started_at,
                    finished_at,
                    suite_name,
                    status,
                    base_url,
                    test_count,
                    passed_count,
                    failed_count,
                    total_duration_ms,
                    notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run.run_id,
                    run.started_at,
                    run.finished_at,
                    run.suite_name,
                    run.status,
                    run.base_url,
                    run.test_count,
                    run.passed_count,
                    run.failed_count,
                    run.total_duration_ms,
                    run.notes,
                ),
            )
        return run

    def record_test_result(self, result: TestResult) -> TestResult:
        """Store one test-case result for an existing running QA run."""
        if not isinstance(result, TestResult):
            raise TypeError("result must be a TestResult")
        with self._connection() as connection:
            run_row = connection.execute(
                "SELECT status FROM test_runs WHERE run_id = ?",
                (result.run_id,),
            ).fetchone()
            if run_row is None:
                raise ValueError(f"test run {result.run_id!r} does not exist")
            if run_row["status"] != "running":
                raise ValueError(
                    f"test run {result.run_id!r} is already finished"
                )
            existing_row = connection.execute(
                """
                SELECT run_id, test_name, status, started_at, duration_ms,
                       error_message
                FROM test_results
                WHERE run_id = ? AND test_name = ?
                """,
                (result.run_id, result.test_name),
            ).fetchone()
            if existing_row is not None:
                existing = self._row_to_test_result(existing_row)
                if existing == result:
                    return existing
                raise ValueError(
                    f"test result {result.test_name!r} already exists with "
                    "different values"
                )
            connection.execute(
                """
                INSERT INTO test_results (
                    run_id,
                    test_name,
                    status,
                    started_at,
                    duration_ms,
                    error_message
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    result.run_id,
                    result.test_name,
                    result.status,
                    result.started_at,
                    result.duration_ms,
                    result.error_message,
                ),
            )
        return result

    def finish_test_run(
        self,
        run_id: str,
        *,
        finished_at: str | None = None,
        status: str | None = None,
        notes: str | None = None,
    ) -> TestRun:
        """Finalize a running QA run and compute counts from stored results."""
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must be a non-empty string")
        normalized_run_id = run_id.strip()
        finished = (
            _utc_now_iso()
            if finished_at is None
            else _validate_utc_timestamp(finished_at, "finished_at")
        )
        if status is not None and status not in {"passed", "failed", "error"}:
            raise ValueError(
                "status must be 'passed', 'failed', 'error', or None"
            )
        with self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM test_runs WHERE run_id = ?",
                (normalized_run_id,),
            ).fetchone()
            if row is None:
                raise ValueError(f"test run {normalized_run_id!r} does not exist")
            existing = self._row_to_test_run(row)
            if existing.status != "running":
                raise ValueError(
                    f"test run {normalized_run_id!r} is already finished"
                )
            aggregate = connection.execute(
                """
                SELECT
                    COUNT(*) AS test_count,
                    COALESCE(
                        SUM(CASE WHEN status = 'passed' THEN 1 ELSE 0 END), 0
                    ) AS passed_count,
                    COALESCE(
                        SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END), 0
                    ) AS failed_count,
                    COALESCE(SUM(duration_ms), 0.0) AS total_duration_ms
                FROM test_results
                WHERE run_id = ?
                """,
                (normalized_run_id,),
            ).fetchone()
            test_count = int(aggregate["test_count"])
            passed_count = int(aggregate["passed_count"])
            failed_count = int(aggregate["failed_count"])
            total_duration_ms = float(aggregate["total_duration_ms"])
            final_status = (
                status
                if status is not None
                else ("passed" if failed_count == 0 else "failed")
            )
            if final_status == "passed" and failed_count > 0:
                raise ValueError(
                    "a passed test run cannot contain failed test results"
                )
            if final_status == "failed" and failed_count == 0:
                raise ValueError(
                    "a failed test run must contain at least one failed result"
                )
            final_notes = (
                existing.notes
                if notes is None
                else _validate_optional_text_field(notes, "notes")
            )
            finished_run = TestRun(
                run_id=existing.run_id,
                started_at=existing.started_at,
                finished_at=finished,
                suite_name=existing.suite_name,
                status=final_status,
                base_url=existing.base_url,
                test_count=test_count,
                passed_count=passed_count,
                failed_count=failed_count,
                total_duration_ms=total_duration_ms,
                notes=final_notes,
            )
            connection.execute(
                """
                UPDATE test_runs
                SET finished_at = ?,
                    status = ?,
                    test_count = ?,
                    passed_count = ?,
                    failed_count = ?,
                    total_duration_ms = ?,
                    notes = ?
                WHERE run_id = ?
                """,
                (
                    finished_run.finished_at,
                    finished_run.status,
                    finished_run.test_count,
                    finished_run.passed_count,
                    finished_run.failed_count,
                    finished_run.total_duration_ms,
                    finished_run.notes,
                    finished_run.run_id,
                ),
            )
        return finished_run

    def get_test_run(self, run_id: str) -> TestRun | None:
        """Return one QA test run by ID, or None if not found."""
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must be a non-empty string")
        with self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM test_runs WHERE run_id = ?",
                (run_id.strip(),),
            ).fetchone()
        return self._row_to_test_run(row) if row is not None else None

    def fetch_test_runs(
        self,
        limit: int | None = None,
        offset: int = 0,
        *,
        status: str | None = None,
    ) -> list[TestRun]:
        """Return QA test runs, newest first, with optional status filtering."""
        _validate_limit_offset(limit, offset)
        if status is not None and status not in TEST_RUN_STATUSES:
            raise ValueError("status must be a supported test-run status or None")
        where_sql = ""
        params: list[object] = []
        if status is not None:
            where_sql = " WHERE status = ?"
            params.append(status)
        base_query = f"SELECT * FROM test_runs{where_sql} ORDER BY started_at DESC, run_id DESC"
        with self._connection() as connection:
            if limit is None:
                rows = connection.execute(
                    base_query + " LIMIT -1 OFFSET ?", (*params, offset)
                ).fetchall()
            else:
                rows = connection.execute(
                    base_query + " LIMIT ? OFFSET ?",
                    (*params, limit, offset),
                ).fetchall()
        return [self._row_to_test_run(row) for row in rows]

    def count_test_runs(self, *, status: str | None = None) -> int:
        """Return the number of stored QA test runs."""
        if status is not None and status not in TEST_RUN_STATUSES:
            raise ValueError("status must be a supported test-run status or None")
        where_sql = ""
        params: list[object] = []
        if status is not None:
            where_sql = " WHERE status = ?"
            params.append(status)
        with self._connection() as connection:
            row = connection.execute(
                f"SELECT COUNT(*) AS count FROM test_runs{where_sql}", params
            ).fetchone()
        return int(row["count"])

    def fetch_test_results(
        self,
        run_id: str,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[TestResult]:
        """Return stored test-case results for one run in stable order."""
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must be a non-empty string")
        _validate_limit_offset(limit, offset)
        base_query = """
            SELECT run_id, test_name, status, started_at, duration_ms,
                   error_message
            FROM test_results
            WHERE run_id = ?
            ORDER BY started_at, test_name
        """
        with self._connection() as connection:
            if limit is None:
                rows = connection.execute(
                    base_query + " LIMIT -1 OFFSET ?", (run_id.strip(), offset)
                ).fetchall()
            else:
                rows = connection.execute(
                    base_query + " LIMIT ? OFFSET ?",
                    (run_id.strip(), limit, offset),
                ).fetchall()
        return [self._row_to_test_result(row) for row in rows]

    def count_test_results(self, run_id: str) -> int:
        """Return the number of stored test-case results for one run."""
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must be a non-empty string")
        with self._connection() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS count FROM test_results WHERE run_id = ?",
                (run_id.strip(),),
            ).fetchone()
        return int(row["count"])

    def fetch_overview(self) -> TelemetryOverview:
        """Return dashboard overview aggregates from separate tables.

        Telemetry, evaluation-label, and model-output aggregates are computed
        with separate queries and kept as separate fields on the result. An
        empty database returns zeros with ``average_response_time_ms`` set to
        ``None``.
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
            run_row = connection.execute(
                "SELECT COUNT(*) AS model_run_count FROM model_runs"
            ).fetchone()
            prediction_row = connection.execute(
                """
                SELECT
                    COUNT(*) AS model_prediction_count,
                    COALESCE(SUM(predicted_anomaly), 0)
                        AS predicted_anomaly_count
                FROM model_predictions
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
            model_run_count=int(run_row["model_run_count"]),
            model_prediction_count=int(prediction_row["model_prediction_count"]),
            predicted_anomaly_count=(
                int(prediction_row["predicted_anomaly_count"])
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
        event_id_contains: str | None = None,
        is_anomaly: bool | None = None,
        anomaly_type: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> tuple[list[GroundTruthLabel], int]:
        """Return filtered, paginated evaluation labels and the match count.

        Labels are read only from ``evaluation_labels`` and are never joined
        to or mixed with telemetry feature queries. Filter values are passed
        as SQL parameters; ``event_id_contains`` performs substring matching
        with LIKE wildcards escaped.
        """
        _validate_limit_offset(limit, offset)
        event_id_contains = _validate_optional_text(
            event_id_contains, "event_id_contains"
        )
        anomaly_type = _validate_optional_text(anomaly_type, "anomaly_type")
        if is_anomaly is not None and not isinstance(is_anomaly, bool):
            raise ValueError("is_anomaly must be a bool or None")

        clauses: list[str] = []
        params: list[object] = []
        if event_id_contains is not None:
            clauses.append("event_id LIKE ? ESCAPE '!'")
            params.append(f"%{_escape_like(event_id_contains)}%")
        if is_anomaly is not None:
            clauses.append("is_anomaly = ?")
            params.append(1 if is_anomaly else 0)
        if anomaly_type is not None:
            clauses.append("anomaly_type = ?")
            params.append(anomaly_type)

        where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connection() as connection:
            total_row = connection.execute(
                f"SELECT COUNT(*) AS count FROM evaluation_labels{where_sql}",
                params,
            ).fetchone()
            total = int(total_row["count"])
            if limit is None:
                rows = connection.execute(
                    f"""
                    SELECT event_id, is_anomaly, anomaly_type
                    FROM evaluation_labels{where_sql}
                    ORDER BY event_id
                    LIMIT -1 OFFSET ?
                    """,
                    (*params, offset),
                ).fetchall()
            else:
                rows = connection.execute(
                    f"""
                    SELECT event_id, is_anomaly, anomaly_type
                    FROM evaluation_labels{where_sql}
                    ORDER BY event_id
                    LIMIT ? OFFSET ?
                    """,
                    (*params, limit, offset),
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

    @staticmethod
    def _row_to_stored_model_run(row: sqlite3.Row) -> StoredModelRun:
        try:
            feature_names = tuple(json.loads(row["feature_names_json"]))
            max_samples = json.loads(row["max_samples_json"])
            contamination = json.loads(row["contamination_json"])
        except (json.JSONDecodeError, TypeError) as exc:
            raise ValueError(
                "stored model run metadata could not be decoded"
            ) from exc
        return StoredModelRun(
            run_id=row["run_id"],
            created_at=row["created_at"],
            model_type=row["model_type"],
            feature_names=feature_names,
            n_estimators=int(row["n_estimators"]),
            max_samples=max_samples,
            contamination=contamination,
            random_state=int(row["random_state"]),
            training_row_count=int(row["training_row_count"]),
            prediction_count=int(row["prediction_count"]),
            predicted_anomaly_count=int(row["predicted_anomaly_count"]),
        )

    @staticmethod
    def _row_to_model_prediction(row: sqlite3.Row) -> ModelPrediction:
        return ModelPrediction(
            event_id=row["event_id"],
            predicted_anomaly=bool(row["predicted_anomaly"]),
            anomaly_score=float(row["anomaly_score"]),
        )

    @staticmethod
    def _row_to_collected_event(row: sqlite3.Row) -> CollectedTelemetryEvent:
        return CollectedTelemetryEvent(
            event_id=row["event_id"],
            timestamp=row["timestamp"],
            endpoint=row["endpoint"],
            http_method=row["http_method"],
            response_status=int(row["response_status"]),
            response_time_ms=float(row["response_time_ms"]),
            error_count=int(row["error_count"]),
            request_volume=int(row["request_volume"]),
            cpu_utilization_pct=float(row["cpu_utilization_pct"]),
            memory_utilization_pct=float(row["memory_utilization_pct"]),
            test_run_id=row["test_run_id"],
        )

    @staticmethod
    def _row_to_test_run(row: sqlite3.Row) -> TestRun:
        return TestRun(
            run_id=row["run_id"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            suite_name=row["suite_name"],
            status=row["status"],
            base_url=row["base_url"],
            test_count=int(row["test_count"]),
            passed_count=int(row["passed_count"]),
            failed_count=int(row["failed_count"]),
            total_duration_ms=float(row["total_duration_ms"]),
            notes=row["notes"],
        )

    @staticmethod
    def _row_to_test_result(row: sqlite3.Row) -> TestResult:
        return TestResult(
            run_id=row["run_id"],
            test_name=row["test_name"],
            status=row["status"],
            started_at=row["started_at"],
            duration_ms=float(row["duration_ms"]),
            error_message=row["error_message"],
        )
