"""Tests for canonical CSV export and dashboard export downloads."""

from __future__ import annotations

import csv
import io
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.data.export import (
    LABELS_EXPORT_FILENAME,
    TELEMETRY_EXPORT_FILENAME,
    build_labels_csv_export,
    build_telemetry_csv_export,
    export_labels_csv,
    export_telemetry_csv,
    main,
    render_labels_csv,
    render_telemetry_csv,
)
from src.data.generate import (
    LABEL_COLUMNS,
    TELEMETRY_COLUMNS,
    generate_dataset,
)
from src.data.importer import import_csv_dataset
from src.data.ingestion import read_labels_csv, read_telemetry_csv
from src.data.storage import CollectedTelemetryEvent, TelemetryDatabase


def _run_ui(db_path: Path) -> AppTest:
    script = (
        "from src.dashboard.ui import render_dashboard\n"
        f"render_dashboard(db_path={str(db_path)!r})\n"
    )
    return AppTest.from_string(script, default_timeout=15).run()


def test_render_empty_exports_have_canonical_headers() -> None:
    assert list(csv.reader(io.StringIO(render_telemetry_csv([])))) == [
        list(TELEMETRY_COLUMNS)
    ]
    assert list(csv.reader(io.StringIO(render_labels_csv([])))) == [
        list(LABEL_COLUMNS)
    ]


def test_render_exports_reject_wrong_record_types() -> None:
    with pytest.raises(TypeError, match=r"events\[0\]"):
        render_telemetry_csv([object()])  # type: ignore[list-item]
    with pytest.raises(TypeError, match=r"labels\[0\]"):
        render_labels_csv([object()])  # type: ignore[list-item]


def test_exports_round_trip_through_ingestion_and_fresh_database(
    tmp_path: Path,
) -> None:
    events, labels = generate_dataset(n_events=40, anomaly_rate=0.25, seed=77)
    source_db_path = tmp_path / "source.db"
    source = TelemetryDatabase(source_db_path)
    source.insert_events(events)
    source.insert_labels(labels)

    export_dir = tmp_path / "nested" / "exports"
    telemetry_path = export_dir / "telemetry_export.csv"
    labels_path = export_dir / "labels_export.csv"

    assert export_telemetry_csv(source, telemetry_path) == 40
    assert export_labels_csv(source, labels_path) == 40

    telemetry_text = telemetry_path.read_bytes().decode("utf-8")
    labels_text = labels_path.read_bytes().decode("utf-8")
    assert tuple(next(csv.reader(io.StringIO(telemetry_text)))) == (
        TELEMETRY_COLUMNS
    )
    assert tuple(next(csv.reader(io.StringIO(labels_text)))) == LABEL_COLUMNS
    assert telemetry_text == build_telemetry_csv_export(source)
    assert labels_text == build_labels_csv_export(source)

    telemetry_result = read_telemetry_csv(telemetry_path)
    labels_result = read_labels_csv(labels_path)
    assert telemetry_result.issues == []
    assert labels_result.issues == []
    assert telemetry_result.records == source.fetch_events()
    assert labels_result.records == source.fetch_labels()

    fresh = TelemetryDatabase(tmp_path / "fresh.db")
    summary = import_csv_dataset(telemetry_path, labels_path, fresh.db_path)
    assert summary.events_inserted.inserted == 40
    assert summary.events_inserted.skipped == 0
    assert summary.labels_inserted.inserted == 40
    assert summary.labels_inserted.skipped == 0
    assert summary.label_issues == ()
    assert fresh.fetch_events() == source.fetch_events()
    assert fresh.fetch_labels() == source.fetch_labels()
    assert source.fetch_events() == events
    assert source.fetch_labels() == sorted(labels, key=lambda label: label.event_id)


def test_export_uses_canonical_columns_without_collected_metadata(
    tmp_path: Path,
) -> None:
    database = TelemetryDatabase(tmp_path / "collected.db")
    database.insert_collected_events(
        [
            CollectedTelemetryEvent(
                event_id="demo-export-1",
                timestamp="2026-01-01T00:00:01.123Z",
                endpoint="login",
                http_method="POST",
                response_status=303,
                response_time_ms=2.5,
                error_count=0,
                request_volume=1,
                cpu_utilization_pct=12.0,
                memory_utilization_pct=34.0,
                test_run_id="qa-export-run",
            )
        ]
    )

    text = build_telemetry_csv_export(database)
    rows = list(csv.DictReader(io.StringIO(text)))
    assert tuple(rows[0]) == TELEMETRY_COLUMNS
    assert rows[0]["event_id"] == "demo-export-1"
    assert rows[0]["timestamp"] == "2026-01-01T00:00:01.123Z"
    for column in ("endpoint", "http_method", "response_status", "test_run_id"):
        assert column not in text
    assert "login" not in text
    assert "qa-export-run" not in text


def test_export_rejects_directory_and_leaves_no_temporary_files(
    tmp_path: Path,
) -> None:
    events, _ = generate_dataset(n_events=5, anomaly_rate=0.2, seed=12)
    database = TelemetryDatabase(tmp_path / "export.db")
    database.insert_events(events)

    directory_target = tmp_path / "as_directory"
    directory_target.mkdir()
    with pytest.raises(IsADirectoryError, match="directory"):
        export_telemetry_csv(database, directory_target)
    assert directory_target.is_dir()

    output_path = tmp_path / "out" / "telemetry.csv"
    assert export_telemetry_csv(database, output_path) == 5
    assert output_path.is_file()
    temporary_files = list(output_path.parent.glob(".*.tmp"))
    assert temporary_files == []

    assert export_telemetry_csv(database, output_path) == 5
    assert list(output_path.parent.glob(".*.tmp")) == []


def test_export_functions_reject_non_databases(tmp_path: Path) -> None:
    with pytest.raises(TypeError, match="database"):
        export_telemetry_csv(object(), tmp_path / "events.csv")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="database"):
        export_labels_csv(object(), tmp_path / "labels.csv")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="database"):
        build_telemetry_csv_export(object())  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="database"):
        build_labels_csv_export(object())  # type: ignore[arg-type]


def test_export_cli_writes_files_and_reports_counts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    events, labels = generate_dataset(n_events=12, anomaly_rate=0.25, seed=8)
    db_path = tmp_path / "cli.db"
    database = TelemetryDatabase(db_path)
    database.insert_events(events)
    database.insert_labels(labels)

    telemetry_out = tmp_path / "out" / "telemetry.csv"
    labels_out = tmp_path / "out" / "labels.csv"
    assert (
        main(
            [
                "--db",
                str(db_path),
                "--telemetry-out",
                str(telemetry_out),
                "--labels-out",
                str(labels_out),
            ]
        )
        == 0
    )
    output = capsys.readouterr().out
    assert "Telemetry rows exported: 12" in output
    assert "Evaluation label rows exported: 12" in output
    assert telemetry_out.read_bytes().decode("utf-8") == (
        build_telemetry_csv_export(database)
    )
    assert labels_out.read_bytes().decode("utf-8") == (
        build_labels_csv_export(database)
    )


def test_export_cli_requires_output_and_existing_database(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "existing.db"
    TelemetryDatabase(db_path)

    with pytest.raises(SystemExit):
        main(["--db", str(db_path)])
    with pytest.raises(SystemExit):
        main(
            [
                "--db",
                str(tmp_path / "missing.db"),
                "--telemetry-out",
                str(tmp_path / "t.csv"),
            ]
        )
    assert not (tmp_path / "missing.db").exists()


def test_dashboard_export_controls_for_populated_and_empty_databases(
    tmp_path: Path,
) -> None:
    events, labels = generate_dataset(n_events=12, anomaly_rate=0.25, seed=21)
    db_path = tmp_path / "dashboard-export.db"
    database = TelemetryDatabase(db_path)
    database.insert_events(events)
    database.insert_labels(labels)

    at = _run_ui(db_path)
    assert not at.exception
    labels_shown = [button.label for button in at.download_button]
    assert "Download telemetry CSV" in labels_shown
    assert "Download evaluation-label CSV" in labels_shown
    assert any(
        "canonical import-compatible CSV headers" in caption.value
        for caption in at.caption
    )
    assert any(
        "not included in these canonical CSV files" in caption.value
        for caption in at.caption
    )
    assert TELEMETRY_EXPORT_FILENAME != LABELS_EXPORT_FILENAME

    empty_path = tmp_path / "empty-export.db"
    empty_at = _run_ui(empty_path)
    assert not empty_at.exception
    assert empty_at.download_button == []
    captions = [caption.value for caption in empty_at.caption]
    assert "No stored telemetry events to export." in captions
    assert "No stored evaluation labels to export." in captions
