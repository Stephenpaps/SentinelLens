"""Tests for the synthetic telemetry generator."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from src.data.generate import (
    ANOMALY_TYPES,
    DEFAULT_N_EVENTS,
    FEATURE_COLUMNS,
    LABEL_COLUMNS,
    TELEMETRY_COLUMNS,
    generate_dataset,
    main,
    write_dataset,
)


def test_default_generation_produces_expected_counts() -> None:
    events, labels = generate_dataset()

    assert len(events) == DEFAULT_N_EVENTS
    assert len(labels) == DEFAULT_N_EVENTS
    assert [event.event_id for event in events] == [label.event_id for label in labels]


def test_same_seed_is_reproducible() -> None:
    first_events, first_labels = generate_dataset(seed=123)
    second_events, second_labels = generate_dataset(seed=123)

    assert first_events == second_events
    assert first_labels == second_labels


def test_different_seed_changes_data() -> None:
    first_events, _ = generate_dataset(seed=123)
    second_events, _ = generate_dataset(seed=456)

    assert first_events != second_events


def test_anomaly_count_matches_requested_rate() -> None:
    _, labels = generate_dataset(n_events=1_000, anomaly_rate=0.05, seed=7)

    anomaly_count = sum(label.is_anomaly for label in labels)
    assert anomaly_count == 50


def test_zero_anomaly_rate_marks_all_events_normal() -> None:
    _, labels = generate_dataset(n_events=100, anomaly_rate=0.0, seed=7)

    assert all(label.is_anomaly == 0 for label in labels)
    assert all(label.anomaly_type == "none" for label in labels)


def test_anomaly_labels_use_known_scenarios() -> None:
    _, labels = generate_dataset(n_events=200, anomaly_rate=0.25, seed=7)

    assert any(label.is_anomaly == 1 for label in labels)
    for label in labels:
        if label.is_anomaly == 1:
            assert label.anomaly_type in ANOMALY_TYPES
        else:
            assert label.anomaly_type == "none"


def test_generated_values_are_in_valid_ranges() -> None:
    events, _ = generate_dataset(n_events=500, anomaly_rate=0.1, seed=7)

    for event in events:
        assert event.response_time_ms > 0
        assert event.error_count >= 0
        assert event.request_volume >= 0
        assert 0.0 <= event.cpu_utilization_pct <= 100.0
        assert 0.0 <= event.memory_utilization_pct <= 100.0
        assert event.timestamp.endswith("Z")


def test_timestamps_are_strictly_increasing() -> None:
    events, _ = generate_dataset(n_events=20, anomaly_rate=0.0, seed=7)

    timestamps = [event.timestamp for event in events]
    assert timestamps == sorted(timestamps)
    assert len(set(timestamps)) == len(timestamps)


def test_feature_columns_do_not_contain_ground_truth_labels() -> None:
    assert set(FEATURE_COLUMNS).isdisjoint({"is_anomaly", "anomaly_type"})
    assert "is_anomaly" not in TELEMETRY_COLUMNS
    assert "anomaly_type" not in TELEMETRY_COLUMNS
    assert "is_anomaly" in LABEL_COLUMNS
    assert "anomaly_type" in LABEL_COLUMNS


def test_write_dataset_creates_matching_csv_files(tmp_path: Path) -> None:
    events, labels = generate_dataset(n_events=50, anomaly_rate=0.1, seed=7)

    telemetry_path, labels_path = write_dataset(events, labels, tmp_path)

    assert telemetry_path == tmp_path / "telemetry.csv"
    assert labels_path == tmp_path / "labels.csv"
    assert telemetry_path.exists()
    assert labels_path.exists()

    with telemetry_path.open(newline="", encoding="utf-8") as telemetry_file:
        telemetry_rows = list(csv.DictReader(telemetry_file))
    with labels_path.open(newline="", encoding="utf-8") as labels_file:
        label_rows = list(csv.DictReader(labels_file))

    assert len(telemetry_rows) == 50
    assert len(label_rows) == 50
    assert list(telemetry_rows[0]) == list(TELEMETRY_COLUMNS)
    assert list(label_rows[0]) == list(LABEL_COLUMNS)
    assert [row["event_id"] for row in telemetry_rows] == [
        row["event_id"] for row in label_rows
    ]


@pytest.mark.parametrize("n_events", [0, -1])
def test_invalid_event_count_raises_value_error(n_events: int) -> None:
    with pytest.raises(ValueError, match="n_events"):
        generate_dataset(n_events=n_events)


@pytest.mark.parametrize("anomaly_rate", [-0.01, 1.01, float("nan")])
def test_invalid_anomaly_rate_raises_value_error(anomaly_rate: float) -> None:
    with pytest.raises(ValueError, match="anomaly_rate"):
        generate_dataset(n_events=10, anomaly_rate=anomaly_rate)


def test_cli_writes_files_and_reports_counts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    output_dir = tmp_path / "generated"

    exit_code = main(
        [
            "--events",
            "20",
            "--anomaly-rate",
            "0.2",
            "--seed",
            "7",
            "--output-dir",
            str(output_dir),
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Generated 20 events (4 anomalies, 16 normal)." in captured.out
    assert (output_dir / "telemetry.csv").exists()
    assert (output_dir / "labels.csv").exists()
