"""Tests for the Streamlit-free dashboard query helpers."""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from src.dashboard.queries import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    Page,
    Pagination,
    TelemetryFilters,
    build_telemetry_filters,
    get_overview,
    query_evaluation_labels,
    query_telemetry_events,
)
from src.data.generate import GroundTruthLabel, TelemetryEvent
from src.data.storage import TelemetryDatabase


def _make_database(tmp_path: Path) -> TelemetryDatabase:
    database = TelemetryDatabase(tmp_path / "test.db")
    events = [
        TelemetryEvent(
            event_id=f"EVT-{index:06d}",
            timestamp=f"2026-01-{index:02d}T12:00:00Z",
            response_time_ms=float(index * 100),
            error_count=index % 3,
            request_volume=400 + index,
            cpu_utilization_pct=20.0 + index,
            memory_utilization_pct=30.0 + index,
        )
        for index in range(1, 8)
    ]
    labels = [
        GroundTruthLabel(
            event_id=event.event_id,
            is_anomaly=1 if index % 2 == 0 else 0,
            anomaly_type="latency_spike" if index % 2 == 0 else "none",
        )
        for index, event in enumerate(events, start=1)
    ]
    database.insert_events(events)
    database.insert_labels(labels)
    return database


def test_build_telemetry_filters_normalizes_inputs() -> None:
    filters = build_telemetry_filters(
        event_id_contains="  EVT-000001  ",
        start_timestamp=date(2026, 1, 1),
        end_timestamp=date(2026, 1, 2),
        has_errors=True,
        min_response_time_ms=0,
        max_response_time_ms=500,
    )

    assert filters == TelemetryFilters(
        event_id_contains="EVT-000001",
        start_timestamp="2026-01-01T00:00:00Z",
        end_timestamp="2026-01-02T23:59:59Z",
        has_errors=True,
        min_response_time_ms=0.0,
        max_response_time_ms=500.0,
    )

    timezone_filters = build_telemetry_filters(
        start_timestamp="2026-01-01T02:00:00+02:00",
        end_timestamp=datetime(2026, 1, 1, 12, 30, tzinfo=timezone.utc),
    )
    assert timezone_filters.start_timestamp == "2026-01-01T00:00:00Z"
    assert timezone_filters.end_timestamp == "2026-01-01T12:30:00Z"

    naive_filters = build_telemetry_filters(
        start_timestamp=datetime(2026, 1, 1, 8, 0),
        end_timestamp="2026-01-01",
    )
    assert naive_filters.start_timestamp == "2026-01-01T08:00:00Z"
    assert naive_filters.end_timestamp == "2026-01-01T23:59:59Z"

    blank_filters = build_telemetry_filters(
        event_id_contains="   ",
        start_timestamp=" ",
        end_timestamp="",
    )
    assert blank_filters == TelemetryFilters()


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"event_id_contains": 123}, "event_id_contains"),
        ({"start_timestamp": "not-a-date"}, "start_timestamp"),
        ({"end_timestamp": "2026-13-40"}, "end_timestamp"),
        (
            {"start_timestamp": date(2026, 1, 2), "end_timestamp": date(2026, 1, 1)},
            "start_timestamp",
        ),
        ({"has_errors": "yes"}, "has_errors"),
        ({"min_response_time_ms": -1}, "min_response_time_ms"),
        ({"max_response_time_ms": float("inf")}, "max_response_time_ms"),
        (
            {"min_response_time_ms": 10, "max_response_time_ms": 5},
            "min_response_time_ms",
        ),
    ],
)
def test_build_telemetry_filters_rejects_invalid_values(
    kwargs: dict[str, object], match: str
) -> None:
    with pytest.raises(ValueError, match=match):
        build_telemetry_filters(**kwargs)


def test_telemetry_filters_direct_construction_is_validated() -> None:
    with pytest.raises(ValueError, match="event_id_contains"):
        TelemetryFilters(event_id_contains="   ")
    with pytest.raises(ValueError, match="has_errors"):
        TelemetryFilters(has_errors=1)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="min_response_time_ms"):
        TelemetryFilters(min_response_time_ms=-5)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"page": 0},
        {"page": -1},
        {"page": True},
        {"page": 1.5},
        {"page_size": 0},
        {"page_size": MAX_PAGE_SIZE + 1},
        {"page_size": True},
        {"page_size": 10.0},
    ],
)
def test_pagination_rejects_invalid_values(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        Pagination(**kwargs)


def test_pagination_offset_and_total_pages() -> None:
    pagination = Pagination(page=2, page_size=10)

    assert Pagination().page == 1
    assert Pagination().page_size == DEFAULT_PAGE_SIZE
    assert pagination.offset == 10
    assert pagination.total_pages(0) == 0
    assert pagination.total_pages(1) == 1
    assert pagination.total_pages(10) == 1
    assert pagination.total_pages(11) == 2

    with pytest.raises(ValueError, match="total_items"):
        pagination.total_pages(-1)
    with pytest.raises(ValueError, match="total_items"):
        pagination.total_pages(True)


def test_query_helpers_handle_empty_database(tmp_path: Path) -> None:
    database = TelemetryDatabase(tmp_path / "test.db")

    page = query_telemetry_events(database)
    assert isinstance(page, Page)
    assert page.items == ()
    assert page.total == 0
    assert page.page == 1
    assert page.page_size == DEFAULT_PAGE_SIZE
    assert page.total_pages == 0
    assert page.has_previous is False
    assert page.has_next is False

    labels = query_evaluation_labels(database)
    assert labels.items == ()
    assert labels.total == 0
    assert labels.total_pages == 0
    assert labels.has_previous is False
    assert labels.has_next is False

    overview = get_overview(database)
    assert overview.total_events == 0
    assert overview.average_response_time_ms is None
    assert overview.total_error_count == 0
    assert overview.events_with_errors == 0
    assert overview.evaluation_label_count == 0
    assert overview.evaluation_anomaly_count == 0


def test_query_telemetry_events_pagination_boundaries(tmp_path: Path) -> None:
    database = _make_database(tmp_path)

    first = query_telemetry_events(database, pagination=Pagination(page=1, page_size=3))
    assert [event.event_id for event in first.items] == [
        "EVT-000001",
        "EVT-000002",
        "EVT-000003",
    ]
    assert first.total == 7
    assert first.total_pages == 3
    assert first.has_previous is False
    assert first.has_next is True

    second = query_telemetry_events(database, pagination=Pagination(page=2, page_size=3))
    assert [event.event_id for event in second.items] == [
        "EVT-000004",
        "EVT-000005",
        "EVT-000006",
    ]
    assert second.has_previous is True
    assert second.has_next is True

    last = query_telemetry_events(database, pagination=Pagination(page=3, page_size=3))
    assert [event.event_id for event in last.items] == ["EVT-000007"]
    assert last.has_previous is True
    assert last.has_next is False

    beyond = query_telemetry_events(database, pagination=Pagination(page=4, page_size=3))
    assert beyond.items == ()
    assert beyond.total == 7
    assert beyond.total_pages == 3
    assert beyond.has_previous is True
    assert beyond.has_next is False


def test_query_telemetry_events_combines_filters_without_labels(tmp_path: Path) -> None:
    database = _make_database(tmp_path)
    filters = build_telemetry_filters(
        event_id_contains="evt-000",
        start_timestamp=date(2026, 1, 2),
        end_timestamp=date(2026, 1, 5),
        has_errors=False,
        min_response_time_ms=200,
        max_response_time_ms=400,
    )

    page = query_telemetry_events(
        database, filters=filters, pagination=Pagination(page=1, page_size=10)
    )

    assert [event.event_id for event in page.items] == ["EVT-000003"]
    assert page.total == 1
    assert page.total_pages == 1
    assert all(isinstance(event, TelemetryEvent) for event in page.items)
    assert all(not hasattr(event, "is_anomaly") for event in page.items)
    assert all(not hasattr(event, "anomaly_type") for event in page.items)


def test_query_evaluation_labels_paginates_and_stays_separate(
    tmp_path: Path,
) -> None:
    database = _make_database(tmp_path)

    page = query_evaluation_labels(
        database, pagination=Pagination(page=2, page_size=2)
    )

    assert [label.event_id for label in page.items] == ["EVT-000003", "EVT-000004"]
    assert page.total == 7
    assert page.total_pages == 4
    assert page.has_previous is True
    assert page.has_next is True
    assert all(isinstance(label, GroundTruthLabel) for label in page.items)
    assert [label.is_anomaly for label in page.items] == [0, 1]

    overview = get_overview(database)
    assert overview.total_events == 7
    assert overview.evaluation_label_count == 7
    assert overview.evaluation_anomaly_count == 3
