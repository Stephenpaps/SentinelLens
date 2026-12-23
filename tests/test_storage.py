"""Tests for SQLite telemetry and label storage."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from src.data.generate import (
    FEATURE_COLUMNS,
    GroundTruthLabel,
    TelemetryEvent,
    generate_dataset,
)
from src.data.storage import TelemetryDatabase, TelemetryOverview


def test_insert_and_fetch_round_trip(tmp_path: Path) -> None:
    events, labels = generate_dataset(n_events=20, anomaly_rate=0.2, seed=3)
    database = TelemetryDatabase(tmp_path / "test.db")

    assert database.count_events() == 0
    assert database.count_labels() == 0

    event_summary = database.insert_events(events)
    label_summary = database.insert_labels(labels)

    assert event_summary.inserted == 20
    assert event_summary.skipped == 0
    assert label_summary.inserted == 20
    assert label_summary.skipped == 0
    assert database.count_events() == 20
    assert database.count_labels() == 20
    assert database.fetch_events() == events
    assert database.get_event(events[5].event_id) == events[5]
    assert database.fetch_labels() == sorted(
        labels, key=lambda label: label.event_id
    )
    assert database.get_label(labels[5].event_id) == labels[5]
    assert database.get_event("missing") is None
    assert database.get_label("missing") is None


def test_duplicate_inserts_are_skipped_and_data_persists(tmp_path: Path) -> None:
    events, labels = generate_dataset(n_events=10, anomaly_rate=0.1, seed=4)
    db_path = tmp_path / "test.db"
    database = TelemetryDatabase(db_path)

    first_events = database.insert_events(events)
    second_events = database.insert_events(events)
    first_labels = database.insert_labels(labels)
    second_labels = database.insert_labels(labels)

    assert first_events.inserted == 10
    assert second_events.inserted == 0
    assert second_events.skipped == 10
    assert first_labels.inserted == 10
    assert second_labels.inserted == 0
    assert second_labels.skipped == 10
    assert database.count_events() == 10

    reopened = TelemetryDatabase(db_path)
    assert reopened.count_events() == 10
    assert reopened.count_labels() == 10
    assert reopened.fetch_events() == events


def test_label_requires_existing_telemetry_event(tmp_path: Path) -> None:
    database = TelemetryDatabase(tmp_path / "test.db")
    orphan = GroundTruthLabel(
        event_id="EVT-MISSING",
        is_anomaly=1,
        anomaly_type="latency_spike",
    )

    with pytest.raises(sqlite3.IntegrityError):
        database.insert_labels([orphan])

    assert database.count_labels() == 0


def test_pagination_and_validation(tmp_path: Path) -> None:
    events, _ = generate_dataset(n_events=6, anomaly_rate=0.0, seed=5)
    database = TelemetryDatabase(tmp_path / "test.db")
    database.insert_events(events)

    assert database.fetch_events(limit=2) == events[:2]
    assert database.fetch_events(limit=2, offset=2) == events[2:4]
    with pytest.raises(ValueError, match="limit"):
        database.fetch_events(limit=-1)
    with pytest.raises(ValueError, match="offset"):
        database.fetch_events(offset=-1)


def test_labels_are_stored_in_a_separate_table(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    TelemetryDatabase(db_path)

    with sqlite3.connect(db_path) as connection:
        telemetry_columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(telemetry_events)"
            ).fetchall()
        }
        label_columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(evaluation_labels)"
            ).fetchall()
        }

    assert set(FEATURE_COLUMNS).issubset(telemetry_columns)
    assert "is_anomaly" not in telemetry_columns
    assert "anomaly_type" not in telemetry_columns
    assert label_columns == {"event_id", "is_anomaly", "anomaly_type"}


def test_empty_batches_are_noops(tmp_path: Path) -> None:
    database = TelemetryDatabase(tmp_path / "test.db")

    assert database.insert_events([]).inserted == 0
    assert database.insert_labels([]).inserted == 0
    assert database.fetch_events() == []
    assert database.fetch_labels() == []
    assert database.event_ids() == set()


def _sample_events_and_labels() -> tuple[list[TelemetryEvent], list[GroundTruthLabel]]:
    events = [
        TelemetryEvent(
            "EVT-000001", "2026-01-01T00:00:00Z", 100.0, 0, 400, 20.0, 30.0
        ),
        TelemetryEvent(
            "EVT-000002", "2026-01-01T00:05:00Z", 300.0, 4, 500, 50.0, 60.0
        ),
        TelemetryEvent(
            "EVT-000003", "2026-01-01T00:10:00Z", 200.0, 1, 600, 70.0, 80.0
        ),
        TelemetryEvent(
            "EVT-000004", "2026-01-02T00:00:00Z", 500.0, 0, 550, 40.0, 45.0
        ),
    ]
    labels = [
        GroundTruthLabel("EVT-000001", 0, "none"),
        GroundTruthLabel("EVT-000002", 1, "error_burst"),
        GroundTruthLabel("EVT-000003", 0, "none"),
        GroundTruthLabel("EVT-000004", 0, "none"),
    ]
    return events, labels


def test_fetch_overview_empty_database(tmp_path: Path) -> None:
    database = TelemetryDatabase(tmp_path / "test.db")

    assert database.fetch_overview() == TelemetryOverview(
        total_events=0,
        average_response_time_ms=None,
        total_error_count=0,
        events_with_errors=0,
        evaluation_label_count=0,
        evaluation_anomaly_count=0,
    )


def test_fetch_overview_aggregates_telemetry_and_evaluation_counts(
    tmp_path: Path,
) -> None:
    events, labels = _sample_events_and_labels()
    database = TelemetryDatabase(tmp_path / "test.db")
    database.insert_events(events)
    database.insert_labels(labels)

    overview = database.fetch_overview()

    assert overview == TelemetryOverview(
        total_events=4,
        average_response_time_ms=275.0,
        total_error_count=5,
        events_with_errors=2,
        evaluation_label_count=4,
        evaluation_anomaly_count=1,
    )


def test_query_events_filters_and_pagination(tmp_path: Path) -> None:
    events, labels = _sample_events_and_labels()
    database = TelemetryDatabase(tmp_path / "test.db")
    database.insert_events(events)
    database.insert_labels(labels)

    page, total = database.query_events(limit=2, offset=1)
    assert page == events[1:3]
    assert total == 4

    page, total = database.query_events(event_id_contains="000003")
    assert page == [events[2]]
    assert total == 1

    # LIKE wildcards in user input are treated as literal characters.
    page, total = database.query_events(event_id_contains="%")
    assert page == []
    assert total == 0

    page, total = database.query_events(has_errors=True)
    assert page == [events[1], events[2]]
    assert total == 2

    page, total = database.query_events(has_errors=False)
    assert page == [events[0], events[3]]
    assert total == 2

    page, total = database.query_events(
        min_response_time_ms=200, max_response_time_ms=400
    )
    assert page == [events[1], events[2]]
    assert total == 2

    page, total = database.query_events(
        start_timestamp="2026-01-01T00:05:00Z",
        end_timestamp="2026-01-01T00:10:00Z",
    )
    assert page == [events[1], events[2]]
    assert total == 2

    page, total = database.query_events(
        event_id_contains="evt-000",
        start_timestamp="2026-01-01T00:00:00Z",
        end_timestamp="2026-01-01T23:59:59Z",
        has_errors=True,
        min_response_time_ms=250,
        max_response_time_ms=350,
    )
    assert page == [events[1]]
    assert total == 1

    page, total = database.query_events(limit=2, offset=10)
    assert page == []
    assert total == 4


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"limit": -1}, "limit"),
        ({"offset": -1}, "offset"),
        ({"limit": True}, "limit"),
        (
            {
                "start_timestamp": "2026-01-02T00:00:00Z",
                "end_timestamp": "2026-01-01T00:00:00Z",
            },
            "start_timestamp",
        ),
        ({"has_errors": "yes"}, "has_errors"),
        ({"min_response_time_ms": -1}, "min_response_time_ms"),
        ({"max_response_time_ms": float("nan")}, "max_response_time_ms"),
        (
            {
                "min_response_time_ms": 10,
                "max_response_time_ms": 5,
            },
            "min_response_time_ms",
        ),
    ],
)
def test_query_events_rejects_invalid_arguments(
    tmp_path: Path, kwargs: dict[str, object], match: str
) -> None:
    database = TelemetryDatabase(tmp_path / "test.db")

    with pytest.raises(ValueError, match=match):
        database.query_events(**kwargs)


def test_query_labels_pagination_and_empty_database(tmp_path: Path) -> None:
    database = TelemetryDatabase(tmp_path / "test.db")

    assert database.query_labels() == ([], 0)
    with pytest.raises(ValueError, match="limit"):
        database.query_labels(limit=-1)
    with pytest.raises(ValueError, match="offset"):
        database.query_labels(offset=-1)

    events, labels = _sample_events_and_labels()
    database.insert_events(events)
    database.insert_labels(labels)

    page, total = database.query_labels(limit=2, offset=1)
    assert page == labels[1:3]
    assert total == 4

    all_labels, total = database.query_labels()
    assert all_labels == labels
    assert total == 4

    page, total = database.query_labels(limit=2, offset=10)
    assert page == []
    assert total == 4
