"""Tests for CSV ingestion and schema validation."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from src.data.generate import (
    FEATURE_COLUMNS,
    LABEL_COLUMNS,
    TELEMETRY_COLUMNS,
    generate_dataset,
    write_dataset,
)
from src.data.ingestion import (
    CsvSchemaError,
    read_labels_csv,
    read_telemetry_csv,
)


def _write_rows(
    path: Path, header: tuple[str, ...], rows: list[tuple[object, ...]]
) -> None:
    with path.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(header)
        writer.writerows(rows)


def _valid_row(event_id: str = "EVT-000001") -> tuple[object, ...]:
    return (
        event_id,
        "2026-01-01T00:00:00Z",
        150.5,
        1,
        500,
        45.0,
        55.0,
    )


def test_generated_telemetry_and_labels_round_trip(tmp_path: Path) -> None:
    events, labels = generate_dataset(n_events=25, anomaly_rate=0.2, seed=11)
    telemetry_path, labels_path = write_dataset(events, labels, tmp_path)

    telemetry_result = read_telemetry_csv(telemetry_path)
    label_result = read_labels_csv(labels_path)

    assert telemetry_result.records == events
    assert telemetry_result.issues == []
    assert telemetry_result.total_rows == 25
    assert label_result.records == labels
    assert label_result.issues == []
    assert label_result.total_rows == 25


def test_invalid_header_raises_schema_error(tmp_path: Path) -> None:
    path = tmp_path / "telemetry.csv"
    _write_rows(path, ("event_id", "timestamp"), [("EVT-1", "2026-01-01T00:00:00Z")])

    with pytest.raises(CsvSchemaError, match="missing columns"):
        read_telemetry_csv(path)


def test_empty_file_raises_schema_error(tmp_path: Path) -> None:
    path = tmp_path / "telemetry.csv"
    path.write_text("", encoding="utf-8")

    with pytest.raises(CsvSchemaError, match="no header row"):
        read_telemetry_csv(path)


def test_malformed_telemetry_rows_are_reported_and_skipped(tmp_path: Path) -> None:
    path = tmp_path / "telemetry.csv"
    rows = [
        _valid_row(),
        ("EVT-2", "2026-01-01T00:05:00Z", "fast", 0, 500, 45.0, 55.0),
        ("EVT-3", "2026-01-01T00:10:00Z", 150.0, -1, 500, 45.0, 55.0),
        ("EVT-4", "2026-01-01T00:15:00Z", 150.0, 0, 500, 101.0, 55.0),
        ("EVT-5", "not-a-date", 150.0, 0, 500, 45.0, 55.0),
        ("EVT-6", "2026-01-01T00:25:00Z", "nan", 0, 500, 45.0, 55.0),
        ("EVT-7", "2026-01-01T00:30:00Z", 150.0),
        ("EVT-8", "2026-01-01T00:35:00Z", 150.0, 0, 500, 45.0, 55.0, "extra"),
    ]
    _write_rows(path, TELEMETRY_COLUMNS, rows)

    result = read_telemetry_csv(path)

    assert result.total_rows == 8
    assert result.valid_count == 1
    assert result.records[0].event_id == "EVT-000001"
    assert result.issue_count == 7
    assert result.issues[0].row_number == 3
    assert "response_time_ms must be a number" in result.issues[0].message
    assert "error_count must be at least 0" in result.issues[1].message
    assert "cpu_utilization_pct must be between 0 and 100" in result.issues[2].message
    assert "timestamp must be ISO 8601" in result.issues[3].message
    assert "response_time_ms must be finite" in result.issues[4].message
    assert "missing or extra fields" in result.issues[5].message
    assert "missing or extra fields" in result.issues[6].message


def test_duplicate_telemetry_event_ids_keep_first_row(tmp_path: Path) -> None:
    path = tmp_path / "telemetry.csv"
    rows = [
        _valid_row("EVT-000001"),
        (*(_valid_row("EVT-000001")[:2]), 999.0, 5, 900, 80.0, 90.0),
    ]
    _write_rows(path, TELEMETRY_COLUMNS, rows)

    result = read_telemetry_csv(path)

    assert result.valid_count == 1
    assert result.records[0].response_time_ms == 150.5
    assert result.issue_count == 1
    assert result.issues[0].row_number == 3
    assert result.issues[0].event_id == "EVT-000001"
    assert "duplicate event_id" in result.issues[0].message
    assert "first seen on row 2" in result.issues[0].message


def test_timestamp_is_normalized_to_utc(tmp_path: Path) -> None:
    path = tmp_path / "telemetry.csv"
    row = (
        "EVT-000001",
        "2026-01-01T02:00:00+02:00",
        150.5,
        1,
        500,
        45.0,
        55.0,
    )
    _write_rows(path, TELEMETRY_COLUMNS, [row])

    result = read_telemetry_csv(path)

    assert result.records[0].timestamp == "2026-01-01T00:00:00Z"


def test_missing_timezone_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "telemetry.csv"
    row = ("EVT-000001", "2026-01-01T00:00:00", 150.5, 1, 500, 45.0, 55.0)
    _write_rows(path, TELEMETRY_COLUMNS, [row])

    result = read_telemetry_csv(path)

    assert result.valid_count == 0
    assert "timezone" in result.issues[0].message


def test_invalid_label_rows_are_reported(tmp_path: Path) -> None:
    path = tmp_path / "labels.csv"
    rows = [
        ("EVT-1", 0, "none"),
        ("EVT-2", 1, "latency_spike"),
        ("EVT-3", 2, "latency_spike"),
        ("EVT-4", 0, "latency_spike"),
        ("EVT-5", 1, "none"),
        ("EVT-6", "yes", "latency_spike"),
    ]
    _write_rows(path, LABEL_COLUMNS, rows)

    result = read_labels_csv(path)

    assert result.total_rows == 6
    assert result.valid_count == 2
    assert [issue.row_number for issue in result.issues] == [4, 5, 6, 7]
    assert "is_anomaly must be 0 or 1" in result.issues[0].message
    assert "anomaly_type must be 'none'" in result.issues[1].message
    assert "anomaly_type must not be 'none'" in result.issues[2].message
    assert "is_anomaly must be an integer" in result.issues[3].message


def test_duplicate_label_event_ids_keep_first_row(tmp_path: Path) -> None:
    path = tmp_path / "labels.csv"
    rows = [
        ("EVT-1", 0, "none"),
        ("EVT-1", 1, "latency_spike"),
    ]
    _write_rows(path, LABEL_COLUMNS, rows)

    result = read_labels_csv(path)

    assert result.valid_count == 1
    assert result.records[0].is_anomaly == 0
    assert result.issue_count == 1
    assert result.issues[0].row_number == 3
    assert "duplicate event_id" in result.issues[0].message


def test_labels_are_not_part_of_feature_columns() -> None:
    assert set(FEATURE_COLUMNS).isdisjoint({"is_anomaly", "anomaly_type"})
    assert "is_anomaly" not in TELEMETRY_COLUMNS
    assert "anomaly_type" not in TELEMETRY_COLUMNS
