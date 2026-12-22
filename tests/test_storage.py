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
from src.data.storage import TelemetryDatabase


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
