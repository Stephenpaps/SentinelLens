"""Tests for the Streamlit-free dashboard query helpers."""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from src.dashboard.queries import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    LabelFilters,
    Page,
    Pagination,
    TelemetryFilters,
    build_label_filters,
    build_telemetry_filters,
    get_overview,
    query_evaluation_labels,
    query_model_evaluation,
    query_model_predictions,
    query_model_runs,
    query_telemetry_events,
)
from src.data.generate import GroundTruthLabel, TelemetryEvent
from src.data.storage import TelemetryDatabase
from src.evaluation import evaluate_model_predictions
from src.models import (
    IsolationForestConfig,
    run_isolation_forest_pipeline,
)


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


def test_model_output_query_helpers_paginate_and_stay_separate(
    tmp_path: Path,
) -> None:
    database = _make_database(tmp_path)

    assert query_model_runs(database).total == 0
    assert query_model_predictions(database, "missing").total == 0

    first = run_isolation_forest_pipeline(
        database,
        run_id="run-old",
        config=IsolationForestConfig(n_estimators=5, random_state=7),
        created_at="2026-01-01T00:00:00Z",
    )
    second = run_isolation_forest_pipeline(
        database,
        run_id="run-new",
        config=IsolationForestConfig(n_estimators=5, random_state=7),
        created_at="2026-01-02T00:00:00Z",
    )

    runs_page = query_model_runs(
        database, pagination=Pagination(page=1, page_size=1)
    )
    assert [run.run_id for run in runs_page.items] == ["run-new"]
    assert runs_page.total == 2
    assert runs_page.total_pages == 2
    assert runs_page.has_next is True

    second_runs_page = query_model_runs(
        database, pagination=Pagination(page=2, page_size=1)
    )
    assert [run.run_id for run in second_runs_page.items] == ["run-old"]
    assert second_runs_page.has_previous is True

    predictions_page = query_model_predictions(
        database,
        "run-new",
        pagination=Pagination(page=1, page_size=1),
    )
    assert predictions_page.total == second.stored_run.prediction_count
    assert len(predictions_page.items) == 1
    assert predictions_page.items[0].event_id == sorted(
        second.predictions.event_ids
    )[0]
    assert predictions_page.total_pages == second.stored_run.prediction_count

    overview = get_overview(database)
    assert overview.model_run_count == 2
    assert overview.model_prediction_count == (
        first.stored_run.prediction_count + second.stored_run.prediction_count
    )
    assert overview.evaluation_label_count == 7

    telemetry_page = query_telemetry_events(database)
    assert telemetry_page.total == 7
    assert all(
        not hasattr(event, "predicted_anomaly") for event in telemetry_page.items
    )


def test_query_model_evaluation_compares_stored_run_with_separate_labels(
    tmp_path: Path,
) -> None:
    database = _make_database(tmp_path)
    run_isolation_forest_pipeline(
        database,
        run_id="eval-run",
        config=IsolationForestConfig(n_estimators=5, random_state=7),
        created_at="2026-01-01T00:00:00Z",
    )
    predictions = database.fetch_model_predictions("eval-run")
    labels = database.fetch_labels()

    report = query_model_evaluation(database, "eval-run")

    assert report == evaluate_model_predictions(
        predictions, labels, run_id="eval-run"
    )
    assert report.run_id == "eval-run"
    assert report.prediction_count == len(predictions)
    assert report.evaluated_count == len(predictions)
    assert report.missing_label_count == 0
    assert report.ignored_label_count == len(labels) - len(predictions)
    assert database.fetch_model_predictions("eval-run") == predictions
    assert database.fetch_labels() == labels

    with pytest.raises(ValueError, match="does not exist"):
        query_model_evaluation(database, "missing-run")


def test_build_label_filters_normalizes_and_validates_inputs() -> None:
    filters = build_label_filters(
        event_id_contains="  EVT-000  ",
        is_anomaly=True,
        anomaly_type="  error_burst  ",
    )
    assert filters == LabelFilters(
        event_id_contains="EVT-000",
        is_anomaly=True,
        anomaly_type="error_burst",
    )
    assert build_label_filters(
        event_id_contains="  ", anomaly_type=" "
    ) == LabelFilters()

    with pytest.raises(ValueError, match="event_id_contains"):
        build_label_filters(event_id_contains=123)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="anomaly_type"):
        build_label_filters(anomaly_type=123)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="is_anomaly"):
        build_label_filters(is_anomaly="yes")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="event_id_contains"):
        LabelFilters(event_id_contains="   ")
    with pytest.raises(ValueError, match="anomaly_type"):
        LabelFilters(anomaly_type="")
    with pytest.raises(ValueError, match="is_anomaly"):
        LabelFilters(is_anomaly=1)  # type: ignore[arg-type]


def test_query_evaluation_labels_filters_without_mixing_telemetry(
    tmp_path: Path,
) -> None:
    database = _make_database(tmp_path)

    anomalies = query_evaluation_labels(
        database,
        Pagination(page=1, page_size=2),
        filters=build_label_filters(is_anomaly=True),
    )
    assert [label.event_id for label in anomalies.items] == [
        "EVT-000002",
        "EVT-000004",
    ]
    assert anomalies.total == 3
    assert anomalies.total_pages == 2
    assert anomalies.has_next is True
    assert all(label.is_anomaly == 1 for label in anomalies.items)

    latency = query_evaluation_labels(
        database,
        filters=build_label_filters(
            event_id_contains="00000",
            anomaly_type="latency_spike",
        ),
    )
    assert [label.event_id for label in latency.items] == [
        "EVT-000002",
        "EVT-000004",
        "EVT-000006",
    ]
    assert latency.total == 3

    none = query_evaluation_labels(
        database,
        filters=build_label_filters(event_id_contains="missing"),
    )
    assert none.items == ()
    assert none.total == 0
    assert none.total_pages == 0

    telemetry_page = query_telemetry_events(database)
    assert telemetry_page.total == 7
    assert all(
        not hasattr(event, "is_anomaly") for event in telemetry_page.items
    )
    with pytest.raises(TypeError, match="filters"):
        query_evaluation_labels(database, filters=object())  # type: ignore[arg-type]
