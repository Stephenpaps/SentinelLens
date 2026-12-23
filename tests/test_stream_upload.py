"""Tests for in-memory CSV stream validation and import adapters."""

from __future__ import annotations

import csv
import io
from pathlib import Path

import pytest

from src.data.generate import (
    LABEL_COLUMNS,
    TELEMETRY_COLUMNS,
    generate_dataset,
    write_dataset,
)
from src.data.importer import (
    import_csv_streams,
    import_labels_stream,
    import_telemetry_stream,
)
from src.data.ingestion import (
    CsvEncodingError,
    CsvImportError,
    CsvSchemaError,
    read_labels_csv,
    read_labels_csv_stream,
    read_telemetry_csv,
    read_telemetry_csv_stream,
)
from src.data.storage import TelemetryDatabase


def _csv_bytes(
    header: tuple[str, ...], rows: list[tuple[object, ...]]
) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(header)
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def _valid_telemetry_row(
    event_id: str = "EVT-000001", **overrides: object
) -> tuple[object, ...]:
    values: dict[str, object] = {
        "event_id": event_id,
        "timestamp": "2026-01-01T00:00:00Z",
        "response_time_ms": 150.5,
        "error_count": 1,
        "request_volume": 500,
        "cpu_utilization_pct": 45.0,
        "memory_utilization_pct": 55.0,
    }
    values.update(overrides)
    return tuple(values[column] for column in TELEMETRY_COLUMNS)


def _valid_label_row(
    event_id: str = "EVT-000001",
    is_anomaly: int = 0,
    anomaly_type: str = "none",
) -> tuple[object, ...]:
    return (event_id, is_anomaly, anomaly_type)


class _NonSeekableStream:
    """Minimal readable stream whose seek() is unsupported."""

    def __init__(self, payload: bytes) -> None:
        self._buffer = io.BytesIO(payload)

    def read(self) -> bytes:
        return self._buffer.read()

    def seek(self, position: int) -> None:
        raise io.UnsupportedOperation("stream is not seekable")


def test_stream_readers_match_path_readers(tmp_path: Path) -> None:
    events, labels = generate_dataset(n_events=12, anomaly_rate=0.25, seed=21)
    telemetry_path, labels_path = write_dataset(
        events, labels, tmp_path / "source"
    )

    telemetry_result = read_telemetry_csv_stream(
        io.BytesIO(telemetry_path.read_bytes())
    )
    label_result = read_labels_csv_stream(io.BytesIO(labels_path.read_bytes()))

    assert telemetry_result.records == events
    assert telemetry_result.records == read_telemetry_csv(telemetry_path).records
    assert telemetry_result.issues == []
    assert telemetry_result.total_rows == 12
    assert label_result.records == labels
    assert label_result.records == read_labels_csv(labels_path).records
    assert label_result.issues == []
    assert label_result.total_rows == 12


def test_text_stream_with_bom_and_rewind_is_supported() -> None:
    labels_bytes = _csv_bytes(
        LABEL_COLUMNS, [_valid_label_row("EVT-1", 1, "latency_spike")]
    )
    stream = io.StringIO("\ufeff" + labels_bytes.decode("utf-8"))

    first = read_labels_csv_stream(stream)
    second = read_labels_csv_stream(stream)

    assert first.records == second.records
    assert first.records[0].event_id == "EVT-1"
    assert first.records[0].is_anomaly == 1
    assert first.records[0].anomaly_type == "latency_spike"
    assert first.issues == []


def test_non_seekable_binary_stream_is_supported() -> None:
    payload = _csv_bytes(TELEMETRY_COLUMNS, [_valid_telemetry_row("EVT-1")])

    result = read_telemetry_csv_stream(_NonSeekableStream(payload))

    assert result.valid_count == 1
    assert result.records[0].event_id == "EVT-1"
    assert result.issues == []


def test_stream_validation_rejects_empty_missing_columns_and_wrong_type() -> None:
    with pytest.raises(CsvSchemaError, match="upload.csv"):
        read_telemetry_csv_stream(
            io.BytesIO(b""), source_name="upload.csv"
        )

    short_header = b"event_id,timestamp\nEVT-1,2026-01-01T00:00:00Z\n"
    with pytest.raises(CsvSchemaError, match="missing columns"):
        read_telemetry_csv_stream(io.BytesIO(short_header))

    labels_bytes = _csv_bytes(LABEL_COLUMNS, [_valid_label_row()])
    with pytest.raises(CsvSchemaError, match="missing columns"):
        read_telemetry_csv_stream(io.BytesIO(labels_bytes))

    telemetry_bytes = _csv_bytes(
        TELEMETRY_COLUMNS, [_valid_telemetry_row()]
    )
    with pytest.raises(CsvSchemaError, match="missing columns"):
        read_labels_csv_stream(io.BytesIO(telemetry_bytes))


def test_stream_rejects_malformed_csv_syntax() -> None:
    header = ",".join(TELEMETRY_COLUMNS)
    malformed = (
        f'{header}\n'
        'EVT-000001,"2026-01-01T00:00:00Z,150.5,1,500,45.0,55.0\n'
    ).encode("utf-8")

    with pytest.raises(CsvImportError, match="Malformed CSV content"):
        read_telemetry_csv_stream(io.BytesIO(malformed))

    label_header = ",".join(LABEL_COLUMNS)
    malformed_labels = f'{label_header}\n"EVT-1,0,none\n'.encode("utf-8")
    with pytest.raises(CsvImportError, match="Malformed CSV content"):
        read_labels_csv_stream(io.BytesIO(malformed_labels))


def test_invalid_encoding_is_reported_for_stream_and_path(
    tmp_path: Path,
) -> None:
    with pytest.raises(CsvEncodingError, match="UTF-8"):
        read_telemetry_csv_stream(io.BytesIO(b"event_id,timestamp\n\xff\xfe"))

    bad_path = tmp_path / "bad.csv"
    bad_path.write_bytes(b"event_id,timestamp\n\xff\xfe")
    with pytest.raises(CsvEncodingError, match="UTF-8"):
        read_telemetry_csv(bad_path)
    with pytest.raises(CsvEncodingError, match="UTF-8"):
        read_labels_csv(bad_path)


def test_stream_reports_malformed_rows_and_duplicates() -> None:
    rows = [
        _valid_telemetry_row("EVT-1"),
        _valid_telemetry_row("EVT-2", response_time_ms="fast"),
        _valid_telemetry_row("EVT-1", response_time_ms=999.0),
        ("EVT-3", "2026-01-01T00:05:00Z", 100.0),
    ]

    result = read_telemetry_csv_stream(
        io.BytesIO(_csv_bytes(TELEMETRY_COLUMNS, rows))
    )

    assert result.total_rows == 4
    assert result.valid_count == 1
    assert result.records[0].event_id == "EVT-1"
    assert result.records[0].response_time_ms == 150.5
    assert result.issue_count == 3
    assert result.issues[0].row_number == 3
    assert "response_time_ms must be a number" in result.issues[0].message
    assert result.issues[1].row_number == 4
    assert "duplicate event_id" in result.issues[1].message
    assert result.issues[2].row_number == 5
    assert "missing or extra fields" in result.issues[2].message


def test_stream_reader_rejects_objects_without_read() -> None:
    with pytest.raises(TypeError, match="read"):
        read_telemetry_csv_stream(object())  # type: ignore[arg-type]


def test_import_csv_streams_is_idempotent_for_repeated_uploads(
    tmp_path: Path,
) -> None:
    events, labels = generate_dataset(n_events=15, anomaly_rate=0.2, seed=31)
    telemetry_path, labels_path = write_dataset(
        events, labels, tmp_path / "source"
    )
    db_path = tmp_path / "stream.db"
    telemetry_stream = io.BytesIO(telemetry_path.read_bytes())
    labels_stream = io.BytesIO(labels_path.read_bytes())

    first = import_csv_streams(telemetry_stream, labels_stream, db_path)

    assert first.telemetry.records == events
    assert first.telemetry.issues == []
    assert first.events_inserted.inserted == 15
    assert first.events_inserted.skipped == 0
    assert first.labels.records == labels
    assert first.labels.issues == []
    assert first.labels_inserted.inserted == 15
    assert first.labels_inserted.skipped == 0
    assert first.label_issues == ()

    second = import_csv_streams(telemetry_stream, labels_stream, db_path)

    assert second.events_inserted.inserted == 0
    assert second.events_inserted.skipped == 15
    assert second.labels_inserted.inserted == 0
    assert second.labels_inserted.skipped == 15
    assert second.label_issues == ()

    database = TelemetryDatabase(db_path)
    assert database.fetch_events() == events
    assert database.fetch_labels() == sorted(
        labels, key=lambda label: label.event_id
    )


def test_telemetry_and_labels_can_be_imported_independently(
    tmp_path: Path,
) -> None:
    events, labels = generate_dataset(n_events=8, anomaly_rate=0.25, seed=5)
    telemetry_path, labels_path = write_dataset(
        events, labels, tmp_path / "source"
    )
    db_path = tmp_path / "separate.db"

    telemetry_summary = import_telemetry_stream(
        io.BytesIO(telemetry_path.read_bytes()), db_path
    )

    assert telemetry_summary.events_inserted.inserted == 8
    assert telemetry_summary.labels.total_rows == 0
    assert telemetry_summary.labels.records == []
    assert telemetry_summary.labels_inserted.inserted == 0
    assert telemetry_summary.label_issues == ()

    database = TelemetryDatabase(db_path)
    assert database.count_events() == 8
    assert database.count_labels() == 0

    labels_summary = import_labels_stream(
        io.BytesIO(labels_path.read_bytes()), db_path
    )

    assert labels_summary.telemetry.total_rows == 0
    assert labels_summary.telemetry.records == []
    assert labels_summary.events_inserted.inserted == 0
    assert labels_summary.labels_inserted.inserted == 8
    assert labels_summary.labels_inserted.skipped == 0
    assert labels_summary.label_issues == ()

    assert database.count_events() == 8
    assert database.count_labels() == 8
    assert database.fetch_events() == events
    assert database.fetch_labels() == sorted(
        labels, key=lambda label: label.event_id
    )


def test_labels_stream_alone_does_not_create_telemetry_records(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "labels-only.db"
    labels_bytes = _csv_bytes(
        LABEL_COLUMNS,
        [_valid_label_row("EVT-ORPHAN", 1, "latency_spike")],
    )

    summary = import_labels_stream(io.BytesIO(labels_bytes), db_path)

    assert summary.telemetry.total_rows == 0
    assert summary.events_inserted.inserted == 0
    assert summary.labels.total_rows == 1
    assert summary.labels_inserted.inserted == 0
    assert len(summary.label_issues) == 1
    assert (
        "no matching stored telemetry event"
        in summary.label_issues[0].message
    )

    database = TelemetryDatabase(db_path)
    assert database.count_events() == 0
    assert database.count_labels() == 0


def test_import_streams_reports_invalid_rows_and_orphan_labels(
    tmp_path: Path,
) -> None:
    telemetry_rows = [
        _valid_telemetry_row("EVT-1"),
        _valid_telemetry_row("EVT-2", response_time_ms=-10.0),
        _valid_telemetry_row("EVT-1", response_time_ms=999.0),
    ]
    label_rows = [
        _valid_label_row("EVT-1", 0, "none"),
        _valid_label_row("EVT-ORPHAN", 1, "latency_spike"),
        ("EVT-3", 2, "latency_spike"),
    ]
    db_path = tmp_path / "issues.db"

    summary = import_csv_streams(
        io.BytesIO(_csv_bytes(TELEMETRY_COLUMNS, telemetry_rows)),
        io.BytesIO(_csv_bytes(LABEL_COLUMNS, label_rows)),
        db_path,
    )

    assert summary.telemetry.total_rows == 3
    assert summary.telemetry.valid_count == 1
    assert summary.telemetry.issue_count == 2
    assert summary.events_inserted.inserted == 1
    assert summary.events_inserted.skipped == 0

    assert summary.labels.total_rows == 3
    assert summary.labels.valid_count == 2
    assert summary.labels.issue_count == 1
    assert summary.labels_inserted.inserted == 1
    assert len(summary.label_issues) == 2
    assert any(
        "no matching stored telemetry event" in issue.message
        for issue in summary.label_issues
    )
    assert any(
        "is_anomaly must be 0 or 1" in issue.message
        for issue in summary.label_issues
    )

    database = TelemetryDatabase(db_path)
    assert database.event_ids() == {"EVT-1"}
    assert database.count_labels() == 1
    label = database.get_label("EVT-1")
    assert label is not None
    assert label.is_anomaly == 0
    assert label.anomaly_type == "none"


def test_invalid_streams_do_not_partially_import(tmp_path: Path) -> None:
    db_path = tmp_path / "no-partial.db"
    telemetry_bytes = _csv_bytes(
        TELEMETRY_COLUMNS, [_valid_telemetry_row("EVT-1")]
    )

    with pytest.raises(CsvEncodingError, match="UTF-8"):
        import_csv_streams(
            io.BytesIO(telemetry_bytes),
            io.BytesIO(b"\xff\xfe"),
            db_path,
        )

    database = TelemetryDatabase(db_path)
    assert database.count_events() == 0
    assert database.count_labels() == 0

    header = ",".join(TELEMETRY_COLUMNS)
    malformed = (
        f'{header}\n'
        'EVT-000001,"2026-01-01T00:00:00Z,150.5,1,500,45.0,55.0\n'
    ).encode("utf-8")
    with pytest.raises(CsvImportError, match="Malformed CSV content"):
        import_telemetry_stream(io.BytesIO(malformed), db_path)
    assert database.count_events() == 0


def test_importing_wrong_csv_type_is_rejected(tmp_path: Path) -> None:
    db_path = tmp_path / "wrong-type.db"
    telemetry_bytes = _csv_bytes(
        TELEMETRY_COLUMNS, [_valid_telemetry_row("EVT-1")]
    )
    labels_bytes = _csv_bytes(LABEL_COLUMNS, [_valid_label_row("EVT-1")])

    with pytest.raises(CsvSchemaError, match="missing columns"):
        import_telemetry_stream(io.BytesIO(labels_bytes), db_path)
    with pytest.raises(CsvSchemaError, match="missing columns"):
        import_labels_stream(io.BytesIO(telemetry_bytes), db_path)

    database = TelemetryDatabase(db_path)
    assert database.count_events() == 0
    assert database.count_labels() == 0


def test_import_csv_streams_requires_at_least_one_stream(
    tmp_path: Path,
) -> None:
    with pytest.raises(ValueError, match="at least one CSV stream"):
        import_csv_streams(db_path=tmp_path / "none.db")
