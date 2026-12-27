"""Typed, read-only query helpers for the SentinelLens dashboard.

This module contains no Streamlit code and never selects evaluation-label
fields as telemetry data. Ground-truth labels are exposed only through the
dedicated evaluation-label query helper.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, time, timezone
from typing import Generic, TypeVar

from src.data.generate import GroundTruthLabel, TelemetryEvent
from src.data.storage import (
    ModelPrediction,
    StoredModelRun,
    TelemetryDatabase,
    TelemetryOverview,
    TestRun,
)
from src.evaluation import EvaluationReport, evaluate_stored_model_run
from src.qa.analysis import (
    DEFAULT_TREND_LIMIT,
    PerformanceTrendReport,
    build_performance_trends,
)
from src.reports import TestRunReport, build_test_run_report

T = TypeVar("T")

MAX_PAGE_SIZE = 200
DEFAULT_PAGE_SIZE = 50
TELEMETRY_SERIES_INTERVALS = ("hour", "day")
DEFAULT_TELEMETRY_SERIES_INTERVAL = "day"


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


def _coerce_response_bound(value: float | None, name: str) -> float | None:
    """Validate a response-time bound and convert it to ``float``."""
    _validate_response_bound(value, name)
    return float(value) if value is not None else None


def _normalize_timestamp(
    value: str | date | datetime | None,
    field_name: str,
    *,
    end_of_day: bool,
) -> str | None:
    """Normalize a date or timestamp filter to UTC ISO 8601 format.

    Date objects and date-only strings represent the start or end of that UTC
    day. Naive datetimes are interpreted as UTC. Blank strings mean no filter.
    """
    if value is None:
        return None

    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, date):
        day_time = time(23, 59, 59) if end_of_day else time.min
        parsed = datetime.combine(value, day_time, tzinfo=timezone.utc)
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            if len(text) == 10 and text[4] == "-" and text[7] == "-":
                parsed_date = date.fromisoformat(text)
                day_time = time(23, 59, 59) if end_of_day else time.min
                parsed = datetime.combine(
                    parsed_date, day_time, tzinfo=timezone.utc
                )
            else:
                parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(
                f"{field_name} must be an ISO 8601 date or timestamp"
            ) from exc
    else:
        raise ValueError(
            f"{field_name} must be an ISO 8601 date, timestamp, date/datetime, "
            "or None"
        )

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass(frozen=True, slots=True)
class TelemetryFilters:
    """Validated filters for telemetry event queries.

    Use :func:`build_telemetry_filters` to normalize dates, datetimes, and
    blank inputs before constructing this structure.
    """

    event_id_contains: str | None = None
    start_timestamp: str | None = None
    end_timestamp: str | None = None
    has_errors: bool | None = None
    min_response_time_ms: float | None = None
    max_response_time_ms: float | None = None

    def __post_init__(self) -> None:
        if self.event_id_contains is not None:
            if not isinstance(self.event_id_contains, str):
                raise ValueError("event_id_contains must be a string or None")
            if not self.event_id_contains.strip():
                raise ValueError("event_id_contains must not be blank")

        for name in ("start_timestamp", "end_timestamp"):
            value = getattr(self, name)
            if value is not None:
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"{name} must be a non-empty string or None")

        if (
            self.start_timestamp is not None
            and self.end_timestamp is not None
            and self.start_timestamp > self.end_timestamp
        ):
            raise ValueError(
                "start_timestamp must be earlier than or equal to end_timestamp"
            )

        if self.has_errors is not None and not isinstance(
            self.has_errors, bool
        ):
            raise ValueError("has_errors must be a bool or None")

        _validate_response_bound(
            self.min_response_time_ms, "min_response_time_ms"
        )
        _validate_response_bound(
            self.max_response_time_ms, "max_response_time_ms"
        )
        if (
            self.min_response_time_ms is not None
            and self.max_response_time_ms is not None
            and float(self.min_response_time_ms)
            > float(self.max_response_time_ms)
        ):
            raise ValueError(
                "min_response_time_ms must be less than or equal to "
                "max_response_time_ms"
            )


def build_telemetry_filters(
    *,
    event_id_contains: str | None = None,
    start_timestamp: str | date | datetime | None = None,
    end_timestamp: str | date | datetime | None = None,
    has_errors: bool | None = None,
    min_response_time_ms: float | None = None,
    max_response_time_ms: float | None = None,
) -> TelemetryFilters:
    """Validate and normalize user-facing telemetry filter inputs.

    Raises:
        ValueError: If any filter value is invalid or the ranges are inverted.
    """
    if event_id_contains is not None:
        if not isinstance(event_id_contains, str):
            raise ValueError("event_id_contains must be a string or None")
        event_id_contains = event_id_contains.strip() or None

    if has_errors is not None and not isinstance(has_errors, bool):
        raise ValueError("has_errors must be a bool or None")

    return TelemetryFilters(
        event_id_contains=event_id_contains,
        start_timestamp=_normalize_timestamp(
            start_timestamp, "start_timestamp", end_of_day=False
        ),
        end_timestamp=_normalize_timestamp(
            end_timestamp, "end_timestamp", end_of_day=True
        ),
        has_errors=has_errors,
        min_response_time_ms=_coerce_response_bound(
            min_response_time_ms, "min_response_time_ms"
        ),
        max_response_time_ms=_coerce_response_bound(
            max_response_time_ms, "max_response_time_ms"
        ),
    )


@dataclass(frozen=True, slots=True)
class LabelFilters:
    """Validated filters for evaluation-label queries.

    Use :func:`build_label_filters` to normalize blank text inputs before
    constructing this structure.
    """

    event_id_contains: str | None = None
    is_anomaly: bool | None = None
    anomaly_type: str | None = None

    def __post_init__(self) -> None:
        if self.event_id_contains is not None:
            if not isinstance(self.event_id_contains, str):
                raise ValueError("event_id_contains must be a string or None")
            if not self.event_id_contains.strip():
                raise ValueError("event_id_contains must not be blank")
        if self.is_anomaly is not None and not isinstance(
            self.is_anomaly, bool
        ):
            raise ValueError("is_anomaly must be a bool or None")
        if self.anomaly_type is not None:
            if not isinstance(self.anomaly_type, str):
                raise ValueError("anomaly_type must be a string or None")
            if not self.anomaly_type.strip():
                raise ValueError("anomaly_type must not be blank")


def build_label_filters(
    *,
    event_id_contains: str | None = None,
    is_anomaly: bool | None = None,
    anomaly_type: str | None = None,
) -> LabelFilters:
    """Validate and normalize user-facing evaluation-label filter inputs.

    Raises:
        ValueError: If any filter value is invalid.
    """
    if event_id_contains is not None:
        if not isinstance(event_id_contains, str):
            raise ValueError("event_id_contains must be a string or None")
        event_id_contains = event_id_contains.strip() or None
    if anomaly_type is not None:
        if not isinstance(anomaly_type, str):
            raise ValueError("anomaly_type must be a string or None")
        anomaly_type = anomaly_type.strip() or None
    if is_anomaly is not None and not isinstance(is_anomaly, bool):
        raise ValueError("is_anomaly must be a bool or None")
    return LabelFilters(
        event_id_contains=event_id_contains,
        is_anomaly=is_anomaly,
        anomaly_type=anomaly_type,
    )


@dataclass(frozen=True, slots=True)
class Pagination:
    """One-based page request with a bounded page size."""

    page: int = 1
    page_size: int = DEFAULT_PAGE_SIZE

    def __post_init__(self) -> None:
        if (
            isinstance(self.page, bool)
            or not isinstance(self.page, int)
            or self.page < 1
        ):
            raise ValueError("page must be an integer greater than or equal to 1")
        if isinstance(self.page_size, bool) or not isinstance(
            self.page_size, int
        ):
            raise ValueError("page_size must be an integer")
        if not 1 <= self.page_size <= MAX_PAGE_SIZE:
            raise ValueError(
                f"page_size must be between 1 and {MAX_PAGE_SIZE}"
            )

    @property
    def offset(self) -> int:
        """Return the SQL offset for this page."""
        return (self.page - 1) * self.page_size

    def total_pages(self, total_items: int) -> int:
        """Return the number of pages needed for ``total_items``."""
        if (
            isinstance(total_items, bool)
            or not isinstance(total_items, int)
            or total_items < 0
        ):
            raise ValueError("total_items must be a non-negative integer")
        if total_items == 0:
            return 0
        return (total_items + self.page_size - 1) // self.page_size


@dataclass(frozen=True, slots=True)
class Page(Generic[T]):
    """A page of query results plus navigation metadata."""

    items: tuple[T, ...]
    total: int
    pagination: Pagination

    def __post_init__(self) -> None:
        if (
            isinstance(self.total, bool)
            or not isinstance(self.total, int)
            or self.total < 0
        ):
            raise ValueError("total must be a non-negative integer")

    @property
    def page(self) -> int:
        """Return the one-based page number."""
        return self.pagination.page

    @property
    def page_size(self) -> int:
        """Return the requested page size."""
        return self.pagination.page_size

    @property
    def total_pages(self) -> int:
        """Return the total number of pages for all matching records."""
        return self.pagination.total_pages(self.total)

    @property
    def has_previous(self) -> bool:
        """Return True when there are matching records and a prior page."""
        return self.total > 0 and self.page > 1

    @property
    def has_next(self) -> bool:
        """Return True when another page of matching records exists."""
        return self.page < self.total_pages


def get_overview(database: TelemetryDatabase) -> TelemetryOverview:
    """Return aggregate telemetry and evaluation-label overview statistics."""
    return database.fetch_overview()


@dataclass(frozen=True, slots=True)
class TelemetrySeriesPoint:
    """Aggregated telemetry metrics for one UTC time bucket.

    Bucket timestamps are canonical UTC ISO 8601 strings aligned to a whole
    hour (``hour`` interval) or midnight (``day`` interval). Values are
    computed from stored telemetry events only; evaluation labels are never
    read.
    """

    bucket_start: str
    event_count: int
    average_response_time_ms: float
    total_error_count: int
    events_with_errors: int
    total_request_volume: int

    def __post_init__(self) -> None:
        if not isinstance(self.bucket_start, str) or not self.bucket_start.strip():
            raise ValueError(
                "bucket_start must be a non-empty UTC ISO 8601 timestamp"
            )
        text = self.bucket_start.strip()
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(
                "bucket_start must be a non-empty UTC ISO 8601 timestamp"
            ) from exc
        if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(None):
            raise ValueError("bucket_start must use UTC")
        if (
            parsed.minute != 0
            or parsed.second != 0
            or parsed.microsecond != 0
            or parsed.strftime("%Y-%m-%dT%H:%M:%SZ") != text
        ):
            raise ValueError(
                "bucket_start must be a canonical whole-hour UTC timestamp"
            )
        for name in (
            "event_count",
            "total_error_count",
            "events_with_errors",
            "total_request_volume",
        ):
            value = getattr(self, name)
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or value < 0
            ):
                raise ValueError(f"{name} must be a non-negative integer")
        if self.event_count < 1:
            raise ValueError("event_count must be at least 1")
        if self.events_with_errors > self.event_count:
            raise ValueError(
                "events_with_errors must be less than or equal to event_count"
            )
        if self.total_error_count < self.events_with_errors:
            raise ValueError(
                "total_error_count must be at least events_with_errors"
            )
        average = self.average_response_time_ms
        if (
            isinstance(average, bool)
            or not isinstance(average, (int, float))
            or not math.isfinite(float(average))
            or float(average) <= 0.0
        ):
            raise ValueError(
                "average_response_time_ms must be a finite number greater "
                "than 0"
            )


def _timeseries_bucket_start(timestamp: str, interval: str) -> str:
    """Return the canonical UTC bucket start containing ``timestamp``."""
    try:
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except (AttributeError, ValueError) as exc:
        raise ValueError(
            f"stored telemetry timestamp is not ISO 8601: {timestamp!r}"
        ) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    parsed = parsed.astimezone(timezone.utc)
    if interval == "day":
        bucket = parsed.replace(hour=0, minute=0, second=0, microsecond=0)
    else:
        bucket = parsed.replace(minute=0, second=0, microsecond=0)
    return bucket.strftime("%Y-%m-%dT%H:%M:%SZ")


def build_telemetry_timeseries(
    database: TelemetryDatabase,
    filters: TelemetryFilters | None = None,
    *,
    interval: str = DEFAULT_TELEMETRY_SERIES_INTERVAL,
) -> tuple[TelemetrySeriesPoint, ...]:
    """Aggregate stored telemetry into chronological UTC time buckets.

    Matching events are selected through the same validated telemetry filters
    as the dashboard explorer and are never joined to evaluation labels.
    Empty results return an empty tuple. Buckets are ordered oldest to newest
    and contain deterministic event counts, response-time averages, error
    totals, error-event counts, and request-volume totals.
    """
    if not isinstance(database, TelemetryDatabase):
        raise TypeError("database must be a TelemetryDatabase")
    if filters is not None and not isinstance(filters, TelemetryFilters):
        raise TypeError("filters must be a TelemetryFilters or None")
    if interval not in TELEMETRY_SERIES_INTERVALS:
        raise ValueError("interval must be 'hour' or 'day'")

    active_filters = filters if filters is not None else TelemetryFilters()
    events, _ = database.query_events(
        event_id_contains=active_filters.event_id_contains,
        start_timestamp=active_filters.start_timestamp,
        end_timestamp=active_filters.end_timestamp,
        has_errors=active_filters.has_errors,
        min_response_time_ms=active_filters.min_response_time_ms,
        max_response_time_ms=active_filters.max_response_time_ms,
        limit=None,
        offset=0,
    )

    buckets: dict[str, list[float]] = {}
    for event in events:
        bucket_start = _timeseries_bucket_start(event.timestamp, interval)
        accumulator = buckets.setdefault(bucket_start, [0, 0.0, 0, 0, 0])
        accumulator[0] += 1
        accumulator[1] += event.response_time_ms
        accumulator[2] += event.error_count
        if event.error_count > 0:
            accumulator[3] += 1
        accumulator[4] += event.request_volume

    points: list[TelemetrySeriesPoint] = []
    for bucket_start in sorted(buckets):
        count, response_total, error_total, error_events, request_total = (
            buckets[bucket_start]
        )
        points.append(
            TelemetrySeriesPoint(
                bucket_start=bucket_start,
                event_count=int(count),
                average_response_time_ms=round(response_total / count, 4),
                total_error_count=int(error_total),
                events_with_errors=int(error_events),
                total_request_volume=int(request_total),
            )
        )
    return tuple(points)


def query_telemetry_events(
    database: TelemetryDatabase,
    filters: TelemetryFilters | None = None,
    pagination: Pagination | None = None,
) -> Page[TelemetryEvent]:
    """Return a filtered, paginated page of telemetry events only.

    Evaluation labels are never selected or joined by this query.
    """
    active_filters = filters if filters is not None else TelemetryFilters()
    active_pagination = pagination if pagination is not None else Pagination()
    events, total = database.query_events(
        event_id_contains=active_filters.event_id_contains,
        start_timestamp=active_filters.start_timestamp,
        end_timestamp=active_filters.end_timestamp,
        has_errors=active_filters.has_errors,
        min_response_time_ms=active_filters.min_response_time_ms,
        max_response_time_ms=active_filters.max_response_time_ms,
        limit=active_pagination.page_size,
        offset=active_pagination.offset,
    )
    return Page(
        items=tuple(events),
        total=total,
        pagination=active_pagination,
    )


def query_evaluation_labels(
    database: TelemetryDatabase,
    pagination: Pagination | None = None,
    *,
    filters: LabelFilters | None = None,
) -> Page[GroundTruthLabel]:
    """Return a filtered, paginated page of evaluation-only labels.

    Labels are read only from ``evaluation_labels`` and are never joined to
    or mixed with telemetry event rows.
    """
    active_pagination = pagination if pagination is not None else Pagination()
    if filters is not None and not isinstance(filters, LabelFilters):
        raise TypeError("filters must be a LabelFilters or None")
    active_filters = filters if filters is not None else LabelFilters()
    labels, total = database.query_labels(
        event_id_contains=active_filters.event_id_contains,
        is_anomaly=active_filters.is_anomaly,
        anomaly_type=active_filters.anomaly_type,
        limit=active_pagination.page_size,
        offset=active_pagination.offset,
    )
    return Page(
        items=tuple(labels),
        total=total,
        pagination=active_pagination,
    )


def query_model_runs(
    database: TelemetryDatabase,
    pagination: Pagination | None = None,
) -> Page[StoredModelRun]:
    """Return a paginated page of stored model runs, newest first."""
    active_pagination = pagination if pagination is not None else Pagination()
    runs = database.fetch_model_runs(
        limit=active_pagination.page_size,
        offset=active_pagination.offset,
    )
    return Page(
        items=tuple(runs),
        total=database.count_model_runs(),
        pagination=active_pagination,
    )


def query_model_predictions(
    database: TelemetryDatabase,
    run_id: str,
    pagination: Pagination | None = None,
) -> Page[ModelPrediction]:
    """Return a paginated page of stored predictions for one model run."""
    active_pagination = pagination if pagination is not None else Pagination()
    predictions, total = database.query_model_predictions(
        run_id,
        limit=active_pagination.page_size,
        offset=active_pagination.offset,
    )
    return Page(
        items=tuple(predictions),
        total=total,
        pagination=active_pagination,
    )


def query_model_evaluation(
    database: TelemetryDatabase,
    run_id: str,
) -> EvaluationReport:
    """Evaluate one stored model run against separate ground-truth labels."""
    return evaluate_stored_model_run(database, run_id)


def query_test_runs(
    database: TelemetryDatabase,
    pagination: Pagination | None = None,
) -> Page[TestRun]:
    """Return a paginated page of stored QA test runs, newest first."""
    active_pagination = pagination if pagination is not None else Pagination()
    runs = database.fetch_test_runs(
        limit=active_pagination.page_size,
        offset=active_pagination.offset,
    )
    return Page(
        items=tuple(runs),
        total=database.count_test_runs(),
        pagination=active_pagination,
    )


def get_test_run_report(
    database: TelemetryDatabase,
    run_id: str,
    *,
    baseline_run_id: str | None = None,
) -> TestRunReport:
    """Build the deterministic QA report for one stored test run."""
    return build_test_run_report(
        database,
        run_id,
        baseline_run_id=baseline_run_id,
    )


def get_performance_trends(
    database: TelemetryDatabase,
    *,
    limit: int = DEFAULT_TREND_LIMIT,
) -> PerformanceTrendReport:
    """Build chronological performance trends from stored QA test runs."""
    return build_performance_trends(database, limit=limit)


__all__ = [
    "DEFAULT_PAGE_SIZE",
    "DEFAULT_TELEMETRY_SERIES_INTERVAL",
    "MAX_PAGE_SIZE",
    "TELEMETRY_SERIES_INTERVALS",
    "LabelFilters",
    "Page",
    "Pagination",
    "TelemetryFilters",
    "TelemetrySeriesPoint",
    "build_label_filters",
    "build_telemetry_filters",
    "build_telemetry_timeseries",
    "get_overview",
    "get_performance_trends",
    "get_test_run_report",
    "query_evaluation_labels",
    "query_model_evaluation",
    "query_model_predictions",
    "query_model_runs",
    "query_telemetry_events",
    "query_test_runs",
]
