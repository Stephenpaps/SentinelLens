"""Feature engineering for SentinelLens telemetry.

This module prepares raw numeric telemetry features for future anomaly
detection. It does not train a model and it never selects evaluation-label
fields (``is_anomaly``, ``anomaly_type``) as model inputs.

The approved inputs are the five observable telemetry measurements already
present in the canonical schema. Identifier and time fields are excluded from
the matrix; the event ID is preserved separately as a parallel row mapping so
predictions can be traced back to telemetry events.

No scaling or transformation is applied here. Isolation Forest is tree-based
and generally insensitive to feature scale, and any preprocessing that is
needed later (for example for a different model) must be fit only on training
data to avoid leakage. Endpoint-specific baselines are not supported yet
because the canonical schema has no endpoint, HTTP method, status-code, or
test-run fields; adding them requires a later reviewed schema migration.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from src.data.generate import TelemetryEvent

APPROVED_FEATURE_COLUMNS: tuple[str, ...] = (
    "response_time_ms",
    "error_count",
    "request_volume",
    "cpu_utilization_pct",
    "memory_utilization_pct",
)
EXCLUDED_FIELDS: tuple[str, ...] = (
    "event_id",
    "timestamp",
    "is_anomaly",
    "anomaly_type",
)
_INTEGER_FEATURES = frozenset(("error_count", "request_volume"))
_PERCENTAGE_FEATURES = frozenset(
    ("cpu_utilization_pct", "memory_utilization_pct")
)
_MISSING = object()

TelemetryRecord = TelemetryEvent | Mapping[str, object]


@dataclass(frozen=True, slots=True)
class FeatureIssue:
    """One validation problem found while preparing telemetry features."""

    record_index: int
    event_id: str | None
    field: str
    message: str

    def format(self) -> str:
        """Return a clear human-readable description of the issue."""
        location = f"record {self.record_index + 1}"
        if self.event_id is not None:
            location += f" (event {self.event_id})"
        return f"{location}: {self.field}: {self.message}"


class FeaturePreparationError(ValueError):
    """Raised when one or more telemetry records cannot be prepared.

    All issues collected from the input are available through the ``issues``
    attribute, and the exception message lists each invalid record clearly.
    """

    def __init__(self, issues: Iterable[FeatureIssue]) -> None:
        self.issues = tuple(issues)
        if not self.issues:
            raise ValueError("FeaturePreparationError requires at least one issue")
        details = "\n".join(f"- {issue.format()}" for issue in self.issues)
        super().__init__(
            f"Invalid telemetry records for feature preparation:\n{details}"
        )


@dataclass(frozen=True, slots=True)
class FeatureMatrix:
    """Immutable numeric feature matrix plus a separate event-ID mapping.

    Row ``i`` in :attr:`rows` corresponds to event ``event_ids[i]``. The
    matrix contains only :data:`APPROVED_FEATURE_COLUMNS`, in that fixed order.
    """

    feature_names: tuple[str, ...]
    rows: tuple[tuple[float, ...], ...]
    event_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.feature_names != APPROVED_FEATURE_COLUMNS:
            raise ValueError(
                "feature_names must match APPROVED_FEATURE_COLUMNS exactly"
            )
        if len(self.event_ids) != len(self.rows):
            raise ValueError("event_ids and rows must have the same length")
        for index, event_id in enumerate(self.event_ids):
            if not isinstance(event_id, str) or not event_id.strip():
                raise ValueError(
                    f"event_ids[{index}] must be a non-empty string"
                )
        if len(set(self.event_ids)) != len(self.event_ids):
            raise ValueError("event_ids must be unique")
        expected_width = len(self.feature_names)
        for index, row in enumerate(self.rows):
            if len(row) != expected_width:
                raise ValueError(
                    f"row {index} has {len(row)} features; expected "
                    f"{expected_width}"
                )
            for feature_name, value in zip(self.feature_names, row):
                error = _validate_normalized_feature(feature_name, value)
                if error is not None:
                    raise ValueError(
                        f"row {index} field {feature_name}: {error}"
                    )

    @property
    def row_count(self) -> int:
        """Return the number of feature rows."""
        return len(self.rows)

    @property
    def feature_count(self) -> int:
        """Return the number of feature columns."""
        return len(self.feature_names)


def _get_field(record: object, field: str) -> object:
    """Read a field from a mapping or attribute-based telemetry record."""
    if isinstance(record, Mapping):
        return record.get(field, _MISSING)
    return getattr(record, field, _MISSING)


def _validate_event_id(
    value: object,
) -> tuple[str | None, str | None]:
    """Validate an event ID without modifying it."""
    if value is _MISSING:
        return None, "event_id is missing"
    if not isinstance(value, str) or not value.strip():
        return None, "event_id must be a non-empty string"
    return value, None


def _validate_feature_value(
    field: str, value: object
) -> tuple[float | None, str | None]:
    """Validate one approved feature and convert it to ``float``."""
    if value is _MISSING:
        return None, f"{field} is missing"

    if field in _INTEGER_FEATURES:
        if isinstance(value, bool) or not isinstance(value, int):
            return None, f"{field} must be an integer"
        if value < 0:
            return None, f"{field} must be at least 0"
        try:
            number = float(value)
        except OverflowError:
            return None, f"{field} must be finite"
        if not math.isfinite(number):
            return None, f"{field} must be finite"
        return number, None

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None, f"{field} must be a number"

    try:
        number = float(value)
    except OverflowError:
        return None, f"{field} must be finite"
    if not math.isfinite(number):
        return None, f"{field} must be finite"

    if field == "response_time_ms":
        if number <= 0:
            return None, "response_time_ms must be greater than 0"
    elif field in _PERCENTAGE_FEATURES:
        if not 0.0 <= number <= 100.0:
            return None, f"{field} must be between 0 and 100"

    return number, None


def _validate_normalized_feature(field: str, value: object) -> str | None:
    """Validate one already-converted value stored in a ``FeatureMatrix``."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return f"{field} must be a number"
    try:
        number = float(value)
    except OverflowError:
        return f"{field} must be finite"
    if not math.isfinite(number):
        return f"{field} must be finite"
    if field in _INTEGER_FEATURES:
        if not number.is_integer() or number < 0:
            return f"{field} must be a non-negative integer"
    elif field == "response_time_ms":
        if number <= 0:
            return "response_time_ms must be greater than 0"
    elif field in _PERCENTAGE_FEATURES:
        if not 0.0 <= number <= 100.0:
            return f"{field} must be between 0 and 100"
    return None


def prepare_feature_matrix(
    records: Iterable[TelemetryRecord],
) -> FeatureMatrix:
    """Build a validated, reproducible feature matrix from telemetry records.

    Records may be :class:`~src.data.generate.TelemetryEvent` instances from
    the existing data layer or mapping objects with the same fields. Only
    :data:`APPROVED_FEATURE_COLUMNS` are selected; extra fields such as
    ``timestamp``, ``is_anomaly``, and ``anomaly_type`` are ignored. Input
    records are never modified, and input row order is preserved.

    An empty input returns an empty :class:`FeatureMatrix`. If any record is
    invalid, all issues are collected and :class:`FeaturePreparationError` is
    raised so no partial matrix is returned silently.
    """
    issues: list[FeatureIssue] = []
    rows: list[tuple[float, ...]] = []
    event_ids: list[str] = []
    seen_event_ids: dict[str, int] = {}

    for index, record in enumerate(records):
        record_start = len(issues)

        raw_event_id = _get_field(record, "event_id")
        event_id, event_id_error = _validate_event_id(raw_event_id)
        if event_id_error is not None:
            issues.append(
                FeatureIssue(index, None, "event_id", event_id_error)
            )
        elif event_id in seen_event_ids:
            first_index = seen_event_ids[event_id]
            issues.append(
                FeatureIssue(
                    index,
                    event_id,
                    "event_id",
                    "duplicate event_id; first seen on record "
                    f"{first_index + 1}",
                )
            )
        else:
            seen_event_ids[event_id] = index

        features: list[float] = []
        for field in APPROVED_FEATURE_COLUMNS:
            raw_value = _get_field(record, field)
            value, error = _validate_feature_value(field, raw_value)
            if error is not None:
                issues.append(FeatureIssue(index, event_id, field, error))
            else:
                assert value is not None
                features.append(value)

        if len(issues) == record_start:
            assert event_id is not None
            event_ids.append(event_id)
            rows.append(tuple(features))

    if issues:
        raise FeaturePreparationError(issues)

    return FeatureMatrix(
        feature_names=APPROVED_FEATURE_COLUMNS,
        rows=tuple(rows),
        event_ids=tuple(event_ids),
    )


__all__ = [
    "APPROVED_FEATURE_COLUMNS",
    "EXCLUDED_FIELDS",
    "FeatureIssue",
    "FeatureMatrix",
    "FeaturePreparationError",
    "TelemetryRecord",
    "prepare_feature_matrix",
]
