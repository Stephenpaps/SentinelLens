"""Tests for deterministic telemetry time-series aggregation and UI charts."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.dashboard.queries import (
    TelemetryFilters,
    TelemetrySeriesPoint,
    build_telemetry_filters,
    build_telemetry_timeseries,
)
from src.dashboard.ui import telemetry_series_chart_rows
from src.data.generate import GroundTruthLabel, TelemetryEvent
from src.data.storage import TelemetryDatabase


def _sample_database(
    tmp_path: Path, filename: str = "series.db"
) -> TelemetryDatabase:
    database = TelemetryDatabase(tmp_path / filename)
    events = [
        TelemetryEvent(
            "EVT-000001",
            "2026-01-01T00:10:00Z",
            100.0,
            0,
            10,
            20.0,
            30.0,
        ),
        TelemetryEvent(
            "EVT-000002",
            "2026-01-01T00:50:00Z",
            200.0,
            2,
            20,
            25.0,
            35.0,
        ),
        TelemetryEvent(
            "EVT-000003",
            "2026-01-01T01:05:00Z",
            300.0,
            1,
            30,
            30.0,
            40.0,
        ),
        TelemetryEvent(
            "EVT-000004",
            "2026-01-02T12:00:00.123Z",
            400.0,
            0,
            40,
            35.0,
            45.0,
        ),
        TelemetryEvent(
            "EVT-000005",
            "2026-01-03T00:00:00Z",
            500.0,
            3,
            50,
            40.0,
            50.0,
        ),
    ]
    labels = [
        GroundTruthLabel("EVT-000002", 1, "error_burst"),
        GroundTruthLabel("EVT-000003", 1, "latency_spike"),
        GroundTruthLabel("EVT-000005", 1, "error_burst"),
    ]
    database.insert_events(events)
    database.insert_labels(labels)
    return database


def _run_ui(db_path: Path) -> AppTest:
    script = (
        "from src.dashboard.ui import render_dashboard\n"
        f"render_dashboard(db_path={str(db_path)!r})\n"
    )
    return AppTest.from_string(script, default_timeout=15).run()


def _chart_proto_texts(at: AppTest) -> list[str]:
    def walk(node: object):
        yield node
        children = getattr(node, "children", None)
        if isinstance(children, dict):
            children = list(children.values())
        if isinstance(children, (list, tuple)):
            for child in children:
                yield from walk(child)

    return [
        str(getattr(node, "proto", ""))
        for node in walk(at.main)
        if type(node).__name__ == "UnknownElement"
    ]


def test_build_timeseries_aggregates_daily_buckets_sorted(
    tmp_path: Path,
) -> None:
    database = _sample_database(tmp_path)

    points = build_telemetry_timeseries(database)

    assert points == (
        TelemetrySeriesPoint(
            "2026-01-01T00:00:00Z", 3, 200.0, 3, 2, 60
        ),
        TelemetrySeriesPoint(
            "2026-01-02T00:00:00Z", 1, 400.0, 0, 0, 40
        ),
        TelemetrySeriesPoint(
            "2026-01-03T00:00:00Z", 1, 500.0, 3, 1, 50
        ),
    )


def test_build_timeseries_aggregates_hourly_buckets(tmp_path: Path) -> None:
    database = _sample_database(tmp_path)

    points = build_telemetry_timeseries(database, interval="hour")

    assert points == (
        TelemetrySeriesPoint(
            "2026-01-01T00:00:00Z", 2, 150.0, 2, 1, 30
        ),
        TelemetrySeriesPoint(
            "2026-01-01T01:00:00Z", 1, 300.0, 1, 1, 30
        ),
        TelemetrySeriesPoint(
            "2026-01-02T12:00:00Z", 1, 400.0, 0, 0, 40
        ),
        TelemetrySeriesPoint(
            "2026-01-03T00:00:00Z", 1, 500.0, 3, 1, 50
        ),
    )


def test_build_timeseries_applies_filters_and_escapes_ids(
    tmp_path: Path,
) -> None:
    database = _sample_database(tmp_path)

    error_points = build_telemetry_timeseries(
        database, build_telemetry_filters(has_errors=True)
    )
    assert error_points == (
        TelemetrySeriesPoint(
            "2026-01-01T00:00:00Z", 2, 250.0, 3, 2, 50
        ),
        TelemetrySeriesPoint(
            "2026-01-03T00:00:00Z", 1, 500.0, 3, 1, 50
        ),
    )

    date_points = build_telemetry_timeseries(
        database,
        build_telemetry_filters(
            start_timestamp=date(2026, 1, 2),
            end_timestamp=date(2026, 1, 2),
        ),
    )
    assert date_points == (
        TelemetrySeriesPoint(
            "2026-01-02T00:00:00Z", 1, 400.0, 0, 0, 40
        ),
    )

    wildcard_points = build_telemetry_timeseries(
        database, build_telemetry_filters(event_id_contains="%")
    )
    assert wildcard_points == ()

    response_points = build_telemetry_timeseries(
        database,
        build_telemetry_filters(
            min_response_time_ms=300, max_response_time_ms=500
        ),
    )
    assert [point.event_count for point in response_points] == [1, 1, 1]


def test_build_timeseries_never_queries_labels(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = _sample_database(tmp_path)

    def fail_query(*args: object, **kwargs: object) -> object:
        raise AssertionError("evaluation labels must not be queried")

    monkeypatch.setattr(database, "query_labels", fail_query)
    monkeypatch.setattr(database, "fetch_labels", fail_query)

    points = build_telemetry_timeseries(database)

    assert len(points) == 3
    assert database.count_labels() == 3


def test_build_timeseries_empty_and_validation_errors(tmp_path: Path) -> None:
    empty = TelemetryDatabase(tmp_path / "empty.db")
    assert build_telemetry_timeseries(empty) == ()
    assert build_telemetry_timeseries(empty, interval="hour") == ()

    database = _sample_database(tmp_path, "other.db")
    with pytest.raises(ValueError, match="interval"):
        build_telemetry_timeseries(database, interval="minute")
    with pytest.raises(TypeError, match="filters"):
        build_telemetry_timeseries(
            database, filters=object()  # type: ignore[arg-type]
        )
    with pytest.raises(TypeError, match="database"):
        build_telemetry_timeseries(object())  # type: ignore[arg-type]

    invalid_database = TelemetryDatabase(tmp_path / "bad-time.db")
    invalid_database.insert_events(
        [
            TelemetryEvent(
                "EVT-BAD",
                "not-a-timestamp",
                100.0,
                0,
                10,
                20.0,
                30.0,
            )
        ]
    )
    with pytest.raises(ValueError, match="stored telemetry timestamp"):
        build_telemetry_timeseries(invalid_database)


def test_build_timeseries_does_not_mutate_database(tmp_path: Path) -> None:
    database = _sample_database(tmp_path)
    events_before = database.fetch_events()
    labels_before = database.fetch_labels()

    build_telemetry_timeseries(database, interval="hour")

    assert database.fetch_events() == events_before
    assert database.fetch_labels() == labels_before
    assert database.count_events() == 5
    assert database.count_labels() == 3


def test_series_point_validation() -> None:
    valid = TelemetrySeriesPoint(
        "2026-01-01T00:00:00Z", 2, 123.4567, 1, 1, 20
    )
    assert valid.event_count == 2

    invalid_values = [
        {"bucket_start": "2026-01-01T00:30:00Z"},
        {"bucket_start": "2026-01-01T00:00:00+00:00"},
        {"bucket_start": "2026-01-01T00:00:00Z".replace("Z", "")},
        {"bucket_start": " "},
        {"event_count": 0},
        {"event_count": True},
        {"total_error_count": -1},
        {"events_with_errors": 3},
        {"total_error_count": 0},
        {"total_request_volume": -5},
        {"average_response_time_ms": 0.0},
        {"average_response_time_ms": float("inf")},
        {"average_response_time_ms": True},
    ]
    base: dict[str, object] = {
        "bucket_start": "2026-01-01T00:00:00Z",
        "event_count": 2,
        "average_response_time_ms": 123.4,
        "total_error_count": 2,
        "events_with_errors": 2,
        "total_request_volume": 20,
    }
    for override in invalid_values:
        values = {**base, **override}
        with pytest.raises(ValueError):
            TelemetrySeriesPoint(**values)  # type: ignore[arg-type]


def test_chart_rows_helper_and_type_validation(tmp_path: Path) -> None:
    database = _sample_database(tmp_path)
    points = build_telemetry_timeseries(database)
    rows = telemetry_series_chart_rows(points)

    assert rows[0] == {
        "bucket_start": "2026-01-01T00:00:00Z",
        "event_count": 3,
        "average_response_time_ms": 200.0,
        "total_error_count": 3,
        "events_with_errors": 2,
        "total_request_volume": 60,
    }
    assert len(rows) == 3

    with pytest.raises(TypeError, match=r"points\[0\]"):
        telemetry_series_chart_rows([object()])  # type: ignore[list-item]


def test_dashboard_renders_time_series_and_interval_switch(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "series-ui.db"
    _sample_database(tmp_path, "series-ui.db")

    at = _run_ui(db_path)
    assert not at.exception
    interval_select = next(
        selectbox
        for selectbox in at.selectbox
        if selectbox.label == "Time-series interval"
    )
    assert interval_select.value == "Day"
    captions = [caption.value for caption in at.caption]
    assert any(
        "3 day bucket(s) built from stored telemetry events only" in caption
        for caption in captions
    )
    assert "Average response time (ms) per bucket" in captions
    assert "Total error count per bucket" in captions
    assert "Total request volume per bucket" in captions
    chart_texts = _chart_proto_texts(at)
    assert len(chart_texts) == 3
    assert any("average_response_time_ms" in text for text in chart_texts)
    assert any("total_error_count" in text for text in chart_texts)
    assert any("total_request_volume" in text for text in chart_texts)

    at = interval_select.select("Hour").run()
    assert not at.exception
    assert any(
        "4 hour bucket(s) built from stored telemetry events only" in caption.value
        for caption in at.caption
    )

    # Existing telemetry explorer table remains the first table.
    assert list(at.dataframe[0].value.columns) == [
        "event_id",
        "timestamp",
        "response_time_ms",
        "error_count",
        "request_volume",
        "cpu_utilization_pct",
        "memory_utilization_pct",
    ]


def test_dashboard_timeseries_respects_telemetry_filters(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "series-filters.db"
    _sample_database(tmp_path, "series-filters.db")

    at = _run_ui(db_path)
    assert not at.exception
    error_status = next(
        selectbox
        for selectbox in at.selectbox
        if selectbox.label == "Error status"
    )
    at = error_status.select("With errors").run()
    assert not at.exception
    assert any(
        "2 day bucket(s) built from stored telemetry events only" in caption.value
        for caption in at.caption
    )

    at.text_input[0].input("NO-SUCH-EVENT").run()
    assert not at.exception
    assert any(
        info.value == "No telemetry events match the current filters."
        for info in at.info
    )
    assert not any(
        "bucket(s) built from stored telemetry events only" in caption.value
        for caption in at.caption
    )
