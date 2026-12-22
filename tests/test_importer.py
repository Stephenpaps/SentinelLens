"""Integration tests for CSV-to-SQLite import."""

from __future__ import annotations

import csv
from pathlib import Path

from src.data.generate import (
    LABEL_COLUMNS,
    TELEMETRY_COLUMNS,
    generate_dataset,
    write_dataset,
)
from src.data.importer import import_csv_dataset
from src.data.storage import TelemetryDatabase


def test_import_generated_dataset_and_reimport_is_idempotent(
    tmp_path: Path,
) -> None:
    events, labels = generate_dataset(n_events=30, anomaly_rate=0.1, seed=9)
    telemetry_path, labels_path = write_dataset(events, labels, tmp_path)
    db_path = tmp_path / "test.db"

    summary = import_csv_dataset(telemetry_path, labels_path, db_path)

    assert summary.telemetry.total_rows == 30
    assert summary.telemetry.issue_count == 0
    assert summary.events_inserted.inserted == 30
    assert summary.events_inserted.skipped == 0
    assert summary.labels.total_rows == 30
    assert summary.labels_inserted.inserted == 30
    assert summary.labels_inserted.skipped == 0
    assert summary.label_issues == ()

    database = TelemetryDatabase(db_path)
    assert database.fetch_events() == events
    assert database.fetch_labels() == sorted(labels, key=lambda item: item.event_id)

    second = import_csv_dataset(telemetry_path, labels_path, db_path)
    assert second.events_inserted.inserted == 0
    assert second.events_inserted.skipped == 30
    assert second.labels_inserted.inserted == 0
    assert second.labels_inserted.skipped == 30
    assert database.count_events() == 30
    assert database.count_labels() == 30


def test_import_skips_invalid_rows_and_orphan_labels(tmp_path: Path) -> None:
    telemetry_path = tmp_path / "telemetry.csv"
    labels_path = tmp_path / "labels.csv"
    db_path = tmp_path / "test.db"

    with telemetry_path.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(TELEMETRY_COLUMNS)
        writer.writerow(
            ("EVT-1", "2026-01-01T00:00:00Z", 150.0, 1, 500, 45.0, 55.0)
        )
        writer.writerow(
            ("EVT-2", "2026-01-01T00:05:00Z", -10.0, 1, 500, 45.0, 55.0)
        )

    with labels_path.open("w", encoding="utf-8", newline="") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(LABEL_COLUMNS)
        writer.writerow(("EVT-1", 0, "none"))
        writer.writerow(("EVT-ORPHAN", 1, "latency_spike"))
        writer.writerow(("EVT-2", 2, "latency_spike"))

    summary = import_csv_dataset(telemetry_path, labels_path, db_path)

    assert summary.telemetry.total_rows == 2
    assert summary.telemetry.valid_count == 1
    assert summary.telemetry.issue_count == 1
    assert summary.events_inserted.inserted == 1
    assert summary.labels.total_rows == 3
    assert len(summary.label_issues) == 2
    assert any(
        "no matching stored telemetry event" in issue.message
        for issue in summary.label_issues
    )
    assert summary.labels_inserted.inserted == 1

    database = TelemetryDatabase(db_path)
    assert database.event_ids() == {"EVT-1"}
    assert database.count_labels() == 1
    assert database.get_label("EVT-1").anomaly_type == "none"
