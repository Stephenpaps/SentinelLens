"""Tests for the Streamlit dashboard UI and its helpers."""

from __future__ import annotations

import csv
import io
from datetime import date, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.dashboard.ui import (
    build_dashboard_filters,
    build_upload_error_presentation,
    build_upload_report,
    format_average_response_time,
    format_expected_columns,
    format_row_issue,
    telemetry_event_row,
)
from src.data.generate import (
    LABEL_COLUMNS,
    TELEMETRY_COLUMNS,
    generate_dataset,
    write_dataset,
)
from src.data.importer import ImportSummary
from src.data.ingestion import (
    CsvEncodingError,
    CsvSchemaError,
    IngestionResult,
    RowIssue,
)
from src.data.storage import (
    InsertSummary,
    TelemetryDatabase,
    TelemetryOverview,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _run_ui(db_path: Path) -> AppTest:
    script = (
        "from src.dashboard.ui import render_dashboard\n"
        f"render_dashboard(db_path={str(db_path)!r})\n"
    )
    return AppTest.from_string(script, default_timeout=15).run()


def _metrics(at: AppTest) -> dict[str, str]:
    return {metric.label: metric.value for metric in at.metric}


def _rows(at: AppTest) -> list[dict[str, object]]:
    return at.dataframe[0].value.to_dict("records")


def _make_csv_bytes(
    header: tuple[str, ...], rows: list[tuple[object, ...]]
) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(header)
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def test_build_dashboard_filters_maps_widget_values() -> None:
    filters = build_dashboard_filters(
        event_id_contains="  EVT-000001  ",
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 2),
        error_filter="With errors",
        min_response_time_ms=25,
        max_response_time_ms=500.5,
    )

    assert filters.event_id_contains == "EVT-000001"
    assert filters.start_timestamp == "2026-01-01T00:00:00Z"
    assert filters.end_timestamp == "2026-01-02T23:59:59Z"
    assert filters.has_errors is True
    assert filters.min_response_time_ms == 25.0
    assert filters.max_response_time_ms == 500.5

    assert build_dashboard_filters().has_errors is None
    assert build_dashboard_filters(error_filter="All events").has_errors is None
    assert (
        build_dashboard_filters(error_filter="Without errors").has_errors
        is False
    )


def test_build_dashboard_filters_rejects_invalid_inputs() -> None:
    with pytest.raises(ValueError, match="error_filter"):
        build_dashboard_filters(error_filter="Sometimes")
    with pytest.raises(ValueError, match="start_timestamp"):
        build_dashboard_filters(
            start_date=date(2026, 1, 2),
            end_date=date(2026, 1, 1),
        )
    with pytest.raises(ValueError, match="min_response_time_ms"):
        build_dashboard_filters(
            min_response_time_ms=100.0,
            max_response_time_ms=10.0,
        )


def test_telemetry_row_helper_contains_only_telemetry_columns() -> None:
    events, _ = generate_dataset(n_events=3, anomaly_rate=0.34, seed=3)

    event_row = telemetry_event_row(events[0])
    assert tuple(event_row) == TELEMETRY_COLUMNS
    assert "is_anomaly" not in event_row
    assert "anomaly_type" not in event_row


def test_format_helpers_handle_empty_database_and_issues() -> None:
    empty_overview = TelemetryOverview(
        total_events=0,
        average_response_time_ms=None,
        total_error_count=0,
        events_with_errors=0,
        evaluation_label_count=0,
        evaluation_anomaly_count=0,
    )
    assert format_average_response_time(empty_overview) == "N/A"

    overview = TelemetryOverview(
        total_events=5,
        average_response_time_ms=123.456,
        total_error_count=2,
        events_with_errors=1,
        evaluation_label_count=5,
        evaluation_anomaly_count=1,
    )
    assert format_average_response_time(overview) == "123.46"

    assert (
        format_row_issue(RowIssue(3, "EVT-2", "bad value"))
        == "row 3 (event EVT-2): bad value"
    )
    assert (
        format_row_issue(RowIssue(None, "EVT-ORPHAN", "label skipped"))
        == "unmatched (event EVT-ORPHAN): label skipped"
    )
    assert (
        format_row_issue(RowIssue(4, None, "row has missing fields"))
        == "row 4: row has missing fields"
    )


def test_build_upload_report_separates_telemetry_and_label_counts() -> None:
    summary = ImportSummary(
        telemetry=IngestionResult(
            records=[],
            issues=[RowIssue(3, "EVT-2", "response_time_ms must be a number")],
            total_rows=3,
        ),
        labels=IngestionResult(
            records=[],
            issues=[RowIssue(2, "EVT-X", "is_anomaly must be 0 or 1")],
            total_rows=2,
        ),
        events_inserted=InsertSummary(inserted=1, skipped=2),
        labels_inserted=InsertSummary(inserted=1, skipped=1),
        label_issues=(
            RowIssue(2, "EVT-X", "is_anomaly must be 0 or 1"),
            RowIssue(
                None,
                "EVT-ORPHAN",
                "label has no matching stored telemetry event and was skipped",
            ),
        ),
    )

    report = build_upload_report(summary)

    assert report.telemetry_rows_read == 3
    assert report.telemetry_imported == 1
    assert report.telemetry_skipped == 2
    assert report.telemetry_invalid_rows == 1
    assert report.telemetry_issues == (
        "row 3 (event EVT-2): response_time_ms must be a number",
    )
    assert report.label_rows_read == 2
    assert report.labels_imported == 1
    assert report.labels_skipped == 1
    assert report.label_invalid_rows == 1
    assert report.label_unmatched == 1
    assert report.label_issues == (
        "row 2 (event EVT-X): is_anomaly must be 0 or 1",
        "unmatched (event EVT-ORPHAN): "
        "label has no matching stored telemetry event and was skipped",
    )


def test_dashboard_handles_empty_database(tmp_path: Path) -> None:
    db_path = tmp_path / "empty.db"

    at = _run_ui(db_path)

    assert not at.exception
    assert at.title[0].value == "SentinelLens"
    metrics = _metrics(at)
    assert metrics["Total telemetry events"] == "0"
    assert metrics["Average response time (ms)"] == "N/A"
    assert metrics["Total error count"] == "0"
    assert metrics["Events with errors"] == "0"
    assert metrics["Evaluation label count"] == "0"
    assert metrics["Evaluation anomaly count"] == "0"
    assert at.info[0].value == "No telemetry events match the current filters."
    assert len(at.dataframe) == 0


def test_dashboard_shows_dataset_overview_table_and_pagination(
    tmp_path: Path,
) -> None:
    events, labels = generate_dataset(
        n_events=60, anomaly_rate=0.25, seed=101
    )
    db_path = tmp_path / "populated.db"
    database = TelemetryDatabase(db_path)
    database.insert_events(events)
    database.insert_labels(labels)

    at = _run_ui(db_path)

    assert not at.exception
    metrics = _metrics(at)
    assert metrics["Total telemetry events"] == "60"
    expected_average = sum(e.response_time_ms for e in events) / len(events)
    assert metrics["Average response time (ms)"] == f"{expected_average:.2f}"
    assert metrics["Total error count"] == str(
        sum(event.error_count for event in events)
    )
    assert metrics["Events with errors"] == str(
        sum(1 for event in events if event.error_count > 0)
    )
    assert metrics["Evaluation label count"] == "60"
    assert metrics["Evaluation anomaly count"] == str(
        sum(label.is_anomaly for label in labels)
    )

    first_page = at.dataframe[0].value
    assert list(first_page.columns) == list(TELEMETRY_COLUMNS)
    assert "is_anomaly" not in first_page.columns
    assert "anomaly_type" not in first_page.columns
    assert len(first_page) == 50
    assert any(
        "of 60 telemetry events (page 1 of 2)" in caption.value
        for caption in at.caption
    )

    page_select = next(
        selectbox for selectbox in at.selectbox if selectbox.label == "Page"
    )
    page_select.select(2).run()
    assert len(at.dataframe[0].value) == 10
    assert any(
        "of 60 telemetry events (page 2 of 2)" in caption.value
        for caption in at.caption
    )

    page_size_select = next(
        selectbox
        for selectbox in at.selectbox
        if selectbox.label == "Rows per page"
    )
    page_size_select.select(10).run()
    assert len(at.dataframe[0].value) == 10
    assert any(
        "of 60 telemetry events (page 2 of 6)" in caption.value
        for caption in at.caption
    )


def test_dashboard_filters_events_by_id_errors_and_response_time(
    tmp_path: Path,
) -> None:
    events, _ = generate_dataset(n_events=60, anomaly_rate=0.25, seed=202)
    db_path = tmp_path / "filters.db"
    TelemetryDatabase(db_path).insert_events(events)
    at = _run_ui(db_path)
    assert not at.exception

    target = events[17].event_id
    at.text_input[0].input(target).run()
    assert [row["event_id"] for row in _rows(at)] == [target]
    assert any(
        "of 1 telemetry events" in caption.value for caption in at.caption
    )
    at.text_input[0].input("").run()

    expected_with_errors = sum(1 for event in events if event.error_count > 0)
    error_status = next(
        selectbox
        for selectbox in at.selectbox
        if selectbox.label == "Error status"
    )
    error_status.select("With errors").run()
    assert all(row["error_count"] > 0 for row in _rows(at))
    assert any(
        f"of {expected_with_errors} telemetry events" in caption.value
        for caption in at.caption
    )

    expected_without_errors = sum(
        1 for event in events if event.error_count == 0
    )
    next(
        selectbox
        for selectbox in at.selectbox
        if selectbox.label == "Error status"
    ).select("Without errors").run()
    assert all(row["error_count"] == 0 for row in _rows(at))
    assert any(
        f"of {expected_without_errors} telemetry events" in caption.value
        for caption in at.caption
    )

    next(
        selectbox
        for selectbox in at.selectbox
        if selectbox.label == "Error status"
    ).select("All events").run()

    sorted_times = sorted(event.response_time_ms for event in events)
    minimum = sorted_times[19]
    maximum = sorted_times[39]
    expected_in_range = sum(
        1
        for event in events
        if minimum <= event.response_time_ms <= maximum
    )
    next(
        number_input
        for number_input in at.number_input
        if number_input.label == "Minimum response time (ms)"
    ).set_value(minimum).run()
    next(
        number_input
        for number_input in at.number_input
        if number_input.label == "Maximum response time (ms)"
    ).set_value(maximum).run()
    rows = _rows(at)
    assert rows
    assert all(
        minimum <= row["response_time_ms"] <= maximum for row in rows
    )
    assert any(
        f"of {expected_in_range} telemetry events" in caption.value
        for caption in at.caption
    )

    next(
        number_input
        for number_input in at.number_input
        if number_input.label == "Minimum response time (ms)"
    ).set_value(10_000.0).run()
    next(
        number_input
        for number_input in at.number_input
        if number_input.label == "Maximum response time (ms)"
    ).set_value(1.0).run()
    assert not at.exception
    assert any(
        "Invalid telemetry filters" in error.value for error in at.error
    )


def test_dashboard_filters_events_by_date_range(tmp_path: Path) -> None:
    events, _ = generate_dataset(
        n_events=48,
        anomaly_rate=0.2,
        seed=303,
        interval=timedelta(hours=1),
    )
    db_path = tmp_path / "dates.db"
    TelemetryDatabase(db_path).insert_events(events)
    at = _run_ui(db_path)
    assert not at.exception

    at.date_input[0].set_value(date(2026, 1, 1)).run()
    at.date_input[1].set_value(date(2026, 1, 1)).run()

    rows = _rows(at)
    assert len(rows) == 24
    assert all(row["timestamp"].startswith("2026-01-01") for row in rows)
    assert any(
        "of 24 telemetry events" in caption.value for caption in at.caption
    )


def test_dashboard_imports_telemetry_and_labels_separately(
    tmp_path: Path,
) -> None:
    events, labels = generate_dataset(
        n_events=12, anomaly_rate=0.25, seed=55
    )
    telemetry_path, labels_path = write_dataset(
        events, labels, tmp_path / "source"
    )
    db_path = tmp_path / "uploads.db"
    at = _run_ui(db_path)
    assert not at.exception

    at.file_uploader[0].set_value(
        ("telemetry.csv", telemetry_path.read_bytes(), "text/csv")
    ).run()
    at.button[0].click().run()

    assert not at.exception
    assert any(
        "CSV import completed" in message.value for message in at.success
    )
    metrics = _metrics(at)
    assert metrics["Total telemetry events"] == "12"
    assert metrics["Telemetry rows read"] == "12"
    assert metrics["Telemetry imported"] == "12"
    assert metrics["Telemetry skipped (duplicates)"] == "0"
    assert metrics["Telemetry invalid rows"] == "0"
    assert metrics["Evaluation label count"] == "0"
    assert metrics["Labels imported"] == "0"
    assert len(at.dataframe[0].value) == 12

    at.button[0].click().run()
    assert not at.exception
    metrics = _metrics(at)
    assert metrics["Telemetry imported"] == "0"
    assert metrics["Telemetry skipped (duplicates)"] == "12"
    assert metrics["Total telemetry events"] == "12"

    at.file_uploader[0].set_value(None).run()
    at.file_uploader[1].set_value(
        ("labels.csv", labels_path.read_bytes(), "text/csv")
    ).run()
    at.button[0].click().run()

    assert not at.exception
    metrics = _metrics(at)
    assert metrics["Telemetry imported"] == "0"
    assert metrics["Labels imported"] == "12"
    assert metrics["Labels skipped (duplicates)"] == "0"
    assert metrics["Label invalid rows"] == "0"
    assert metrics["Evaluation label count"] == "12"
    assert metrics["Evaluation anomaly count"] == str(
        sum(label.is_anomaly for label in labels)
    )
    database = TelemetryDatabase(db_path)
    assert database.count_events() == 12
    assert database.count_labels() == 12


def test_invalid_uploads_show_errors_without_partial_import(
    tmp_path: Path,
) -> None:
    events, labels = generate_dataset(
        n_events=5, anomaly_rate=0.2, seed=77
    )
    telemetry_path, _ = write_dataset(events, labels, tmp_path / "source")
    db_path = tmp_path / "invalid-uploads.db"
    at = _run_ui(db_path)
    assert not at.exception

    at.file_uploader[0].set_value(
        ("bad-header.csv", b"wrong,header\n1,2\n", "text/csv")
    ).run()
    at.button[0].click().run()
    assert not at.exception
    assert any(
        "CSV import failed" in error.value
        and "missing columns" in error.value
        for error in at.error
    )
    assert _metrics(at)["Total telemetry events"] == "0"

    at.file_uploader[0].set_value(
        ("bad-encoding.csv", b"\xff\xfe", "text/csv")
    ).run()
    at.button[0].click().run()
    assert not at.exception
    assert any(
        "CSV import failed" in error.value and "UTF-8" in error.value
        for error in at.error
    )
    assert _metrics(at)["Total telemetry events"] == "0"

    at.file_uploader[0].set_value(
        ("telemetry.csv", telemetry_path.read_bytes(), "text/csv")
    ).run()
    at.file_uploader[1].set_value(
        ("bad-labels.csv", b"wrong,header\n1,2\n", "text/csv")
    ).run()
    at.button[0].click().run()
    assert not at.exception
    assert any(
        "CSV import failed" in error.value
        and "missing columns" in error.value
        for error in at.error
    )
    database = TelemetryDatabase(db_path)
    assert database.count_events() == 0
    assert database.count_labels() == 0


def test_dashboard_warns_when_labels_have_no_matching_telemetry(
    tmp_path: Path,
) -> None:
    labels_bytes = _make_csv_bytes(
        LABEL_COLUMNS,
        [("EVT-ORPHAN", 1, "latency_spike")],
    )
    db_path = tmp_path / "orphan-labels.db"
    at = _run_ui(db_path)
    assert not at.exception

    at.file_uploader[1].set_value(
        ("labels.csv", labels_bytes, "text/csv")
    ).run()
    at.button[0].click().run()

    assert not at.exception
    assert any(
        "no matching stored telemetry event" in warning.value
        for warning in at.warning
    )
    metrics = _metrics(at)
    assert metrics["Labels imported"] == "0"
    assert metrics["Label invalid rows"] == "0"
    assert metrics["Evaluation label count"] == "0"
    assert TelemetryDatabase(db_path).count_events() == 0


def test_upload_error_presentation_detects_mismatch_and_keeps_details() -> None:
    header = ",".join(TELEMETRY_COLUMNS) + "\n"
    error = CsvSchemaError(
        "Invalid CSV header in labels.csv: missing columns: anomaly_type"
    )

    presentation = build_upload_error_presentation(
        error,
        labels_upload=io.BytesIO(header.encode("utf-8")),
    )

    assert presentation.is_mismatch is True
    assert "looks like a telemetry CSV" in presentation.message
    assert "Evaluation-label CSV uploader" in presentation.message
    assert format_expected_columns(TELEMETRY_COLUMNS) in presentation.message
    assert format_expected_columns(LABEL_COLUMNS) in presentation.message
    assert presentation.technical_details == (
        "CsvSchemaError: Invalid CSV header in labels.csv: "
        "missing columns: anomaly_type"
    )

    encoding_error = CsvEncodingError("bad.csv must be UTF-8 encoded")
    encoding_presentation = build_upload_error_presentation(
        encoding_error,
        telemetry_upload=io.BytesIO(b"\xff\xfe"),
    )
    assert encoding_presentation.is_mismatch is False
    assert "CSV import failed: bad.csv must be UTF-8 encoded" in (
        encoding_presentation.message
    )
    assert encoding_presentation.technical_details == (
        "CsvEncodingError: bad.csv must be UTF-8 encoded"
    )


def test_dashboard_flags_telemetry_csv_in_labels_uploader(
    tmp_path: Path,
) -> None:
    telemetry_bytes = _make_csv_bytes(
        TELEMETRY_COLUMNS,
        [
            (
                "EVT-1",
                "2026-01-01T00:00:00Z",
                150.0,
                0,
                500,
                45.0,
                55.0,
            )
        ],
    )
    db_path = tmp_path / "labels-slot-telemetry.db"
    at = _run_ui(db_path)
    assert not at.exception

    at.file_uploader[1].set_value(
        ("telemetry.csv", telemetry_bytes, "text/csv")
    ).run()
    at.button[0].click().run()

    assert not at.exception
    error_text = "\n".join(error.value for error in at.error)
    assert "looks like a telemetry CSV" in error_text
    assert "Evaluation-label CSV uploader" in error_text
    assert "Telemetry CSV uploader" in error_text
    assert (
        "Expected telemetry columns: "
        + format_expected_columns(TELEMETRY_COLUMNS)
        in error_text
    )
    assert (
        "Expected evaluation-label columns: "
        + format_expected_columns(LABEL_COLUMNS)
        in error_text
    )
    assert at.code[0].value.startswith("CsvSchemaError:")
    assert "Invalid CSV header in telemetry.csv" in at.code[0].value
    database = TelemetryDatabase(db_path)
    assert database.count_events() == 0
    assert database.count_labels() == 0


def test_dashboard_flags_labels_csv_in_telemetry_uploader(
    tmp_path: Path,
) -> None:
    labels_bytes = _make_csv_bytes(
        LABEL_COLUMNS,
        [("EVT-1", 0, "none")],
    )
    db_path = tmp_path / "telemetry-slot-labels.db"
    at = _run_ui(db_path)
    assert not at.exception

    at.file_uploader[0].set_value(
        ("labels.csv", labels_bytes, "text/csv")
    ).run()
    at.button[0].click().run()

    assert not at.exception
    error_text = "\n".join(error.value for error in at.error)
    assert "looks like an evaluation-label CSV" in error_text
    assert "Telemetry CSV uploader" in error_text
    assert "Evaluation-label CSV uploader" in error_text
    assert (
        "Expected telemetry columns: "
        + format_expected_columns(TELEMETRY_COLUMNS)
        in error_text
    )
    assert (
        "Expected evaluation-label columns: "
        + format_expected_columns(LABEL_COLUMNS)
        in error_text
    )
    assert at.code[0].value.startswith("CsvSchemaError:")
    assert "Invalid CSV header in labels.csv" in at.code[0].value
    database = TelemetryDatabase(db_path)
    assert database.count_events() == 0
    assert database.count_labels() == 0


def test_dashboard_handles_genuine_schema_errors_normally(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "schema-errors.db"
    at = _run_ui(db_path)
    assert not at.exception

    missing_columns = b"event_id,timestamp\nEVT-1,2026-01-01T00:00:00Z\n"
    at.file_uploader[0].set_value(
        ("missing.csv", missing_columns, "text/csv")
    ).run()
    at.button[0].click().run()
    error_text = "\n".join(error.value for error in at.error)
    assert "CSV import failed" in error_text
    assert "missing columns" in error_text
    assert "Expected telemetry columns: " + format_expected_columns(
        TELEMETRY_COLUMNS
    ) in error_text
    assert "looks like" not in error_text

    at.file_uploader[0].set_value(None).run()
    unexpected_columns = _make_csv_bytes(
        (*LABEL_COLUMNS, "extra"),
        [("EVT-1", 0, "none", "extra")],
    )
    at.file_uploader[1].set_value(
        ("unexpected.csv", unexpected_columns, "text/csv")
    ).run()
    at.button[0].click().run()
    error_text = "\n".join(error.value for error in at.error)
    assert "CSV import failed" in error_text
    assert "unexpected columns: extra" in error_text
    assert "Expected evaluation-label columns: " + format_expected_columns(
        LABEL_COLUMNS
    ) in error_text
    assert "looks like" not in error_text

    at.file_uploader[1].set_value(None).run()
    at.file_uploader[0].set_value(
        ("empty.csv", b"", "text/csv")
    ).run()
    at.button[0].click().run()
    error_text = "\n".join(error.value for error in at.error)
    assert "CSV import failed" in error_text
    assert "empty or has no header row" in error_text
    assert "Expected telemetry columns: " + format_expected_columns(
        TELEMETRY_COLUMNS
    ) in error_text
    assert "looks like" not in error_text

    database = TelemetryDatabase(db_path)
    assert database.count_events() == 0
    assert database.count_labels() == 0


def test_dashboard_handles_malformed_csv_errors(tmp_path: Path) -> None:
    db_path = tmp_path / "malformed-errors.db"
    at = _run_ui(db_path)
    assert not at.exception
    header = ",".join(TELEMETRY_COLUMNS)
    malformed_telemetry = (
        f"{header}\n"
        'EVT-1,"2026-01-01T00:00:00Z,150.0,0,500,45.0,55.0\n'
    ).encode("utf-8")

    at.file_uploader[0].set_value(
        ("malformed.csv", malformed_telemetry, "text/csv")
    ).run()
    at.button[0].click().run()

    assert not at.exception
    error_text = "\n".join(error.value for error in at.error)
    assert "CSV import failed" in error_text
    assert "Malformed CSV content" in error_text
    assert at.code[0].value.startswith("CsvImportError:")
    assert "Malformed CSV content" in at.code[0].value

    at.file_uploader[0].set_value(None).run()
    label_header = ",".join(LABEL_COLUMNS)
    malformed_labels = f'{label_header}\n"EVT-1,0,none\n'.encode("utf-8")
    at.file_uploader[1].set_value(
        ("malformed-labels.csv", malformed_labels, "text/csv")
    ).run()
    at.button[0].click().run()

    assert not at.exception
    error_text = "\n".join(error.value for error in at.error)
    assert "CSV import failed" in error_text
    assert "Malformed CSV content" in error_text
    assert at.code[0].value.startswith("CsvImportError:")
    database = TelemetryDatabase(db_path)
    assert database.count_events() == 0
    assert database.count_labels() == 0


def test_dashboard_handles_invalid_encoding_errors(tmp_path: Path) -> None:
    db_path = tmp_path / "encoding-errors.db"
    at = _run_ui(db_path)
    assert not at.exception

    at.file_uploader[0].set_value(
        ("bad-telemetry.csv", b"\xff\xfe", "text/csv")
    ).run()
    at.button[0].click().run()
    assert not at.exception
    error_text = "\n".join(error.value for error in at.error)
    assert "CSV import failed" in error_text
    assert "UTF-8" in error_text
    assert "looks like" not in error_text
    assert at.code[0].value.startswith("CsvEncodingError:")
    assert "UTF-8" in at.code[0].value

    at.file_uploader[0].set_value(None).run()
    at.file_uploader[1].set_value(
        ("bad-labels.csv", b"\xff\xfe", "text/csv")
    ).run()
    at.button[0].click().run()
    assert not at.exception
    error_text = "\n".join(error.value for error in at.error)
    assert "CSV import failed" in error_text
    assert "UTF-8" in error_text
    assert "looks like" not in error_text
    assert at.code[0].value.startswith("CsvEncodingError:")
    database = TelemetryDatabase(db_path)
    assert database.count_events() == 0
    assert database.count_labels() == 0


def test_app_entrypoint_starts() -> None:
    at = AppTest.from_file(
        str(PROJECT_ROOT / "app.py"), default_timeout=15
    ).run()

    assert not at.exception
    assert at.title[0].value == "SentinelLens"
    assert any(
        metric.label == "Total telemetry events" for metric in at.metric
    )
