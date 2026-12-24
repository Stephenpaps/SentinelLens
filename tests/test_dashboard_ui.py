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
    confusion_matrix_rows,
    evaluation_mismatch_row,
    explanation_evidence_row,
    format_average_response_time,
    format_evaluation_metric,
    format_expected_columns,
    format_row_issue,
    model_prediction_row,
    model_run_row,
    telemetry_event_row,
)
from src.data.generate import (
    LABEL_COLUMNS,
    TELEMETRY_COLUMNS,
    GroundTruthLabel,
    TelemetryEvent,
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
    ModelPrediction,
    ModelRunMetadata,
    StoredModelRun,
    TelemetryDatabase,
    TelemetryOverview,
)
from src.evaluation import (
    EvaluationMismatch,
    evaluate_model_predictions,
)
from src.features.engineering import APPROVED_FEATURE_COLUMNS
from src.llm import (
    DEFAULT_EXPLANATION_ANOMALY_LIMIT,
    DEFAULT_OLLAMA_MODEL,
    AnomalyEvidence,
    GroundedExplanation,
    OllamaResponseError,
    OllamaTimeoutError,
    OllamaUnavailableError,
    build_explanation_evidence,
)
from src.models import (
    IsolationForestConfig,
    run_isolation_forest_pipeline,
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
    assert metrics["Stored model runs"] == "0"
    assert metrics["Stored model predictions"] == "0"
    assert metrics["Predicted anomalies (model)"] == "0"
    assert at.info[0].value == "No telemetry events match the current filters."
    assert any(info.value == "No stored model runs yet." for info in at.info)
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


def test_model_row_helpers_contain_only_model_output_fields() -> None:
    run = StoredModelRun(
        run_id="run-1",
        created_at="2026-01-01T00:00:00Z",
        model_type="IsolationForest",
        feature_names=APPROVED_FEATURE_COLUMNS,
        n_estimators=10,
        max_samples="auto",
        contamination="auto",
        random_state=7,
        training_row_count=8,
        prediction_count=2,
        predicted_anomaly_count=1,
    )
    prediction = ModelPrediction(
        event_id="EVT-1", predicted_anomaly=True, anomaly_score=0.75
    )

    assert model_run_row(run) == {
        "run_id": "run-1",
        "created_at": "2026-01-01T00:00:00Z",
        "model_type": "IsolationForest",
        "n_estimators": 10,
        "max_samples": "auto",
        "contamination": "auto",
        "random_state": 7,
        "training_row_count": 8,
        "prediction_count": 2,
        "predicted_anomaly_count": 1,
    }
    assert model_prediction_row(prediction) == {
        "event_id": "EVT-1",
        "predicted_anomaly": True,
        "anomaly_score": 0.75,
    }
    assert "is_anomaly" not in model_prediction_row(prediction)
    assert "anomaly_type" not in model_run_row(run)


def test_dashboard_displays_stored_model_outputs_separately(
    tmp_path: Path,
) -> None:
    events, labels = generate_dataset(
        n_events=12, anomaly_rate=0.25, seed=909
    )
    db_path = tmp_path / "model-outputs.db"
    database = TelemetryDatabase(db_path)
    database.insert_events(events)
    database.insert_labels(labels)
    result = run_isolation_forest_pipeline(
        database,
        run_id="display-run",
        config=IsolationForestConfig(n_estimators=5, random_state=7),
        created_at="2026-01-01T00:00:00Z",
    )

    at = _run_ui(db_path)

    assert not at.exception
    metrics = _metrics(at)
    assert metrics["Stored model runs"] == "1"
    assert metrics["Stored model predictions"] == str(
        result.stored_run.prediction_count
    )
    assert metrics["Predicted anomalies (model)"] == str(
        result.stored_run.predicted_anomaly_count
    )
    assert metrics["Evaluation label count"] == "12"
    assert metrics["Evaluation anomaly count"] == str(
        sum(label.is_anomaly for label in labels)
    )

    dataframes = [dataframe.value for dataframe in at.dataframe]
    runs_frame = next(
        frame for frame in dataframes if "run_id" in frame.columns
    )
    predictions_frame = next(
        frame for frame in dataframes if "predicted_anomaly" in frame.columns
    )
    assert runs_frame.to_dict("records") == [model_run_row(result.stored_run)]
    assert list(predictions_frame.columns) == [
        "event_id",
        "predicted_anomaly",
        "anomaly_score",
    ]
    assert "is_anomaly" not in predictions_frame.columns
    assert "anomaly_type" not in predictions_frame.columns
    assert len(predictions_frame) == result.stored_run.prediction_count
    assert any(
        selectbox.label == "Model run"
        and selectbox.value == "display-run"
        for selectbox in at.selectbox
    )


def test_dashboard_model_button_trains_and_stores_run(
    tmp_path: Path,
) -> None:
    events, labels = generate_dataset(
        n_events=12, anomaly_rate=0.25, seed=919
    )
    db_path = tmp_path / "model-button.db"
    database = TelemetryDatabase(db_path)
    database.insert_events(events)
    database.insert_labels(labels)
    at = _run_ui(db_path)
    assert not at.exception

    model_button = next(
        button
        for button in at.button
        if button.label == "Train Isolation Forest and store predictions"
    )
    at = model_button.click().run()

    assert not at.exception
    assert any(
        "Model run dashboard-" in message.value for message in at.success
    )
    stored_runs = TelemetryDatabase(db_path).fetch_model_runs()
    assert len(stored_runs) == 1
    assert stored_runs[0].run_id.startswith("dashboard-")
    assert stored_runs[0].prediction_count == 12 - int(12 * 0.8)
    metrics = _metrics(at)
    assert metrics["Stored model runs"] == "1"
    assert metrics["Stored model predictions"] == str(
        stored_runs[0].prediction_count
    )
    predictions_frame = next(
        dataframe.value
        for dataframe in at.dataframe
        if "predicted_anomaly" in dataframe.value.columns
    )
    assert len(predictions_frame) == stored_runs[0].prediction_count
    assert TelemetryDatabase(db_path).count_labels() == 12


def test_dashboard_disables_model_button_with_insufficient_events(
    tmp_path: Path,
) -> None:
    events, _ = generate_dataset(n_events=2, anomaly_rate=0.5, seed=929)
    db_path = tmp_path / "too-few-events.db"
    TelemetryDatabase(db_path).insert_events(events)

    at = _run_ui(db_path)

    assert not at.exception
    model_button = next(
        button
        for button in at.button
        if button.label == "Train Isolation Forest and store predictions"
    )
    assert model_button.disabled is True
    assert any(
        "At least 3 stored telemetry events" in caption.value
        for caption in at.caption
    )
    assert _metrics(at)["Stored model runs"] == "0"


def _make_controlled_evaluation_database(
    db_path: Path, *, include_labels: bool = True
) -> TelemetryDatabase:
    database = TelemetryDatabase(db_path)
    events = [
        TelemetryEvent(
            event_id=f"EVT-{index}",
            timestamp=f"2026-01-01T0{index}:00:00Z",
            response_time_ms=float(index * 100),
            error_count=index % 2,
            request_volume=500 + index,
            cpu_utilization_pct=40.0,
            memory_utilization_pct=50.0,
        )
        for index in range(1, 5)
    ]
    database.insert_events(events)
    if include_labels:
        database.insert_labels(
            [
                GroundTruthLabel("EVT-1", 1, "latency_spike"),
                GroundTruthLabel("EVT-2", 0, "none"),
                GroundTruthLabel("EVT-3", 0, "none"),
                GroundTruthLabel("EVT-4", 1, "error_burst"),
            ]
        )
    database.insert_model_run(
        ModelRunMetadata(
            run_id="eval-run",
            created_at="2026-01-01T00:00:00Z",
            model_type="IsolationForest",
            feature_names=APPROVED_FEATURE_COLUMNS,
            n_estimators=10,
            max_samples="auto",
            contamination="auto",
            random_state=7,
            training_row_count=4,
        ),
        [
            ModelPrediction("EVT-1", True, 0.9),
            ModelPrediction("EVT-2", False, 0.1),
            ModelPrediction("EVT-3", True, 0.8),
            ModelPrediction("EVT-4", False, 0.2),
        ],
    )
    return database


def test_evaluation_dashboard_helpers_format_metrics_and_tables() -> None:
    report = evaluate_model_predictions(
        [
            ModelPrediction("EVT-1", True, 0.9),
            ModelPrediction("EVT-2", False, 0.1),
            ModelPrediction("EVT-3", True, 0.8),
            ModelPrediction("EVT-4", False, 0.2),
        ],
        [
            GroundTruthLabel("EVT-1", 1, "latency_spike"),
            GroundTruthLabel("EVT-2", 0, "none"),
            GroundTruthLabel("EVT-3", 0, "none"),
            GroundTruthLabel("EVT-4", 1, "error_burst"),
        ],
        run_id="eval-run",
    )
    empty_report = evaluate_model_predictions([], [])

    assert format_evaluation_metric(0.5) == "0.5000"
    assert format_evaluation_metric(1.0) == "1.0000"
    assert format_evaluation_metric(None) == "N/A"
    assert confusion_matrix_rows(report) == [
        {
            "prediction": "Predicted anomaly",
            "actual_anomaly": 1,
            "actual_normal": 1,
        },
        {
            "prediction": "Predicted normal",
            "actual_anomaly": 1,
            "actual_normal": 1,
        },
    ]
    assert confusion_matrix_rows(empty_report) == [
        {
            "prediction": "Predicted anomaly",
            "actual_anomaly": 0,
            "actual_normal": 0,
        },
        {
            "prediction": "Predicted normal",
            "actual_anomaly": 0,
            "actual_normal": 0,
        },
    ]
    mismatch = EvaluationMismatch(
        "EVT-3", True, 0.8, False, "none"
    )
    assert evaluation_mismatch_row(mismatch) == {
        "event_id": "EVT-3",
        "anomaly_score": 0.8,
        "actual_anomaly": False,
        "anomaly_type": "none",
    }
    assert "predicted_anomaly" not in evaluation_mismatch_row(mismatch)


def test_dashboard_reports_evaluation_metrics_confusion_matrix_and_errors(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "evaluation.db"
    _make_controlled_evaluation_database(db_path)

    at = _run_ui(db_path)

    assert not at.exception
    metrics = _metrics(at)
    assert metrics["Precision"] == "0.5000"
    assert metrics["Recall"] == "0.5000"
    assert metrics["F1-score"] == "0.5000"
    assert metrics["Evaluated predictions"] == "4"
    assert any(
        "False positives: 1" in caption.value
        and "False negatives: 1" in caption.value
        and "Predictions missing labels: 0" in caption.value
        and "Stored labels for unpredicted events ignored: 0" in caption.value
        for caption in at.caption
    )

    dataframes = [dataframe.value for dataframe in at.dataframe]
    confusion_frame = next(
        frame
        for frame in dataframes
        if list(frame.columns) == [
            "prediction",
            "actual_anomaly",
            "actual_normal",
        ]
    )
    assert confusion_frame.to_dict("records") == [
        {
            "prediction": "Predicted anomaly",
            "actual_anomaly": 1,
            "actual_normal": 1,
        },
        {
            "prediction": "Predicted normal",
            "actual_anomaly": 1,
            "actual_normal": 1,
        },
    ]

    mismatch_frames = [
        frame
        for frame in dataframes
        if list(frame.columns)
        == ["event_id", "anomaly_score", "actual_anomaly", "anomaly_type"]
    ]
    assert len(mismatch_frames) == 2
    mismatch_rows = [
        row
        for frame in mismatch_frames
        for row in frame.to_dict("records")
    ]
    assert {
        "event_id": "EVT-3",
        "anomaly_score": 0.8,
        "actual_anomaly": False,
        "anomaly_type": "none",
    } in mismatch_rows
    assert {
        "event_id": "EVT-4",
        "anomaly_score": 0.2,
        "actual_anomaly": True,
        "anomaly_type": "error_burst",
    } in mismatch_rows
    assert not any(
        caption.value.startswith("No false positives.")
        or caption.value.startswith("No false negatives.")
        for caption in at.caption
    )


def test_dashboard_evaluation_without_labels_shows_undefined_state(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "evaluation-no-labels.db"
    _make_controlled_evaluation_database(db_path, include_labels=False)

    at = _run_ui(db_path)

    assert not at.exception
    metrics = _metrics(at)
    assert "Precision" not in metrics
    assert "Recall" not in metrics
    assert "F1-score" not in metrics
    assert any(
        info.value
        == "No stored ground-truth labels match this model run's predictions "
        "yet."
        for info in at.info
    )
    assert any(
        "Predictions missing labels: 4" in caption.value
        for caption in at.caption
    )


def test_explanation_evidence_row_contains_only_observed_evidence() -> None:
    anomaly = AnomalyEvidence(
        event_id="EVT-9",
        timestamp="2026-01-01T00:09:00Z",
        anomaly_score=0.91,
        response_time_ms=850.0,
        error_count=4,
        request_volume=700,
        cpu_utilization_pct=82.0,
        memory_utilization_pct=71.0,
    )

    row = explanation_evidence_row(1, anomaly)

    assert row == {
        "evidence_rank": 1,
        "event_id": "EVT-9",
        "timestamp": "2026-01-01T00:09:00Z",
        "anomaly_score": 0.91,
        "response_time_ms": 850.0,
        "error_count": 4,
        "request_volume": 700,
        "cpu_utilization_pct": 82.0,
        "memory_utilization_pct": 71.0,
    }
    assert "is_anomaly" not in row
    assert "anomaly_type" not in row
    with pytest.raises(ValueError, match="rank"):
        explanation_evidence_row(0, anomaly)
    with pytest.raises(ValueError, match="rank"):
        explanation_evidence_row(True, anomaly)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="AnomalyEvidence"):
        explanation_evidence_row(1, object())  # type: ignore[arg-type]


def test_dashboard_generates_grounded_explanation_with_stubbed_ollama(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "explain.db"
    database = _make_controlled_evaluation_database(db_path)
    captured: dict[str, object] = {}

    def fake_explain(
        db: TelemetryDatabase,
        run_id: str,
        *,
        client: object = None,
        max_anomalies: int = DEFAULT_EXPLANATION_ANOMALY_LIMIT,
    ) -> GroundedExplanation:
        captured["run_id"] = run_id
        captured["client_model"] = getattr(client, "model", None)
        captured["max_anomalies"] = max_anomalies
        evidence = build_explanation_evidence(
            db, run_id, max_anomalies=max_anomalies
        )
        return GroundedExplanation(
            run_id=run_id,
            model=getattr(client, "model", "local-model"),
            summary="EVT-1 has the highest stored anomaly score.",
            hypotheses=("Possible latency spike in synthetic EVT-1.",),
            recommendations=("Inspect EVT-1 stored telemetry values.",),
            evidence=evidence,
        )

    monkeypatch.setattr(
        "src.dashboard.ui.explain_stored_run", fake_explain
    )
    predictions_before = database.fetch_model_predictions("eval-run")

    at = _run_ui(db_path)

    assert not at.exception
    model_input = next(
        item
        for item in at.text_input
        if item.key == "ollama_model_name"
    )
    assert model_input.value == DEFAULT_OLLAMA_MODEL
    explain_button = next(
        button
        for button in at.button
        if button.label == "Generate grounded explanation"
    )
    assert explain_button.disabled is False
    assert any(
        caption.value
        == "Generates an unverified explanation from stored telemetry and "
        "model outputs using local Ollama at http://127.0.0.1:11434. The "
        "model never generates, changes, or overrides anomaly predictions "
        "or scores."
        for caption in at.caption
    )
    assert captured == {}

    at = explain_button.click().run()

    assert not at.exception
    assert captured == {
        "run_id": "eval-run",
        "client_model": DEFAULT_OLLAMA_MODEL,
        "max_anomalies": DEFAULT_EXPLANATION_ANOMALY_LIMIT,
    }
    evidence_frame = next(
        frame.value
        for frame in at.dataframe
        if list(frame.value.columns)
        == [
            "evidence_rank",
            "event_id",
            "timestamp",
            "anomaly_score",
            "response_time_ms",
            "error_count",
            "request_volume",
            "cpu_utilization_pct",
            "memory_utilization_pct",
        ]
    )
    assert evidence_frame.to_dict("records") == [
        explanation_evidence_row(rank, anomaly)
        for rank, anomaly in enumerate(
            build_explanation_evidence(
                database,
                "eval-run",
                max_anomalies=DEFAULT_EXPLANATION_ANOMALY_LIMIT,
            ).anomalies,
            start=1,
        )
    ]
    assert any(
        "unverified" in caption.value
        and "does not change stored predictions or anomaly scores" in caption.value
        for caption in at.caption
    )
    assert any(
        "EVT-1 has the highest stored anomaly score." in item.value
        for item in at.markdown
    )
    assert any(
        "Possible latency spike in synthetic EVT-1." in item.value
        for item in at.markdown
    )
    assert any(
        "Inspect EVT-1 stored telemetry values." in item.value
        for item in at.markdown
    )
    assert not any(
        "latency_spike" in item.value or "error_burst" in item.value
        for item in at.markdown
    )
    assert database.fetch_model_predictions("eval-run") == predictions_before
    assert database.count_model_runs() == 1
    assert database.count_labels() == 4


def test_dashboard_explanation_handles_no_anomalies_and_blank_model(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "no-anomaly-explain.db"
    database = TelemetryDatabase(db_path)
    database.insert_events(
        [
            TelemetryEvent(
                "EVT-1",
                "2026-01-01T00:01:00Z",
                100.0,
                0,
                400,
                20.0,
                30.0,
            ),
            TelemetryEvent(
                "EVT-2",
                "2026-01-01T00:02:00Z",
                200.0,
                1,
                500,
                30.0,
                40.0,
            ),
        ]
    )
    database.insert_model_run(
        ModelRunMetadata(
            run_id="calm-run",
            created_at="2026-01-01T00:00:00Z",
            model_type="IsolationForest",
            feature_names=APPROVED_FEATURE_COLUMNS,
            n_estimators=5,
            max_samples="auto",
            contamination="auto",
            random_state=7,
            training_row_count=1,
        ),
        [
            ModelPrediction("EVT-1", False, 0.2),
            ModelPrediction("EVT-2", False, 0.1),
        ],
    )

    at = _run_ui(db_path)

    assert not at.exception
    assert any(
        info.value
        == "This model run has no model-predicted anomalies to explain."
        for info in at.info
    )
    assert not any(
        button.label == "Generate grounded explanation"
        for button in at.button
    )
    assert not any(
        item.key == "ollama_model_name" for item in at.text_input
    )

    other_path = tmp_path / "blank-model-explain.db"
    _make_controlled_evaluation_database(other_path)
    at = _run_ui(other_path)
    assert not at.exception

    model_input = next(
        item
        for item in at.text_input
        if item.key == "ollama_model_name"
    )
    at = model_input.set_value("   ").run()

    assert not at.exception
    explain_button = next(
        button
        for button in at.button
        if button.label == "Generate grounded explanation"
    )
    assert explain_button.disabled is True
    assert any(
        caption.value
        == "Enter a local Ollama model name to generate an explanation."
        for caption in at.caption
    )


@pytest.mark.parametrize(
    ("error_factory", "expected_kind", "expected_message"),
    [
        (
            lambda: OllamaTimeoutError("timed out after 300 seconds"),
            "warning",
            "AI explanation timed out: timed out after 300 seconds",
        ),
        (
            lambda: OllamaUnavailableError("connection refused"),
            "warning",
            "AI explanation unavailable: connection refused",
        ),
        (
            lambda: OllamaResponseError("HTTP 404: model not found"),
            "error",
            "AI explanation failed: HTTP 404: model not found",
        ),
        (
            lambda: ValueError("unexpected failure"),
            "error",
            "AI explanation failed: unexpected failure",
        ),
    ],
)
def test_dashboard_explanation_surfaces_ollama_failures_gracefully(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    error_factory: object,
    expected_kind: str,
    expected_message: str,
) -> None:
    db_path = tmp_path / "explain-error.db"
    _make_controlled_evaluation_database(db_path)

    def failing_explain(*args: object, **kwargs: object) -> GroundedExplanation:
        raise error_factory()  # type: ignore[operator]

    monkeypatch.setattr(
        "src.dashboard.ui.explain_stored_run", failing_explain
    )
    at = _run_ui(db_path)
    assert not at.exception

    explain_button = next(
        button
        for button in at.button
        if button.label == "Generate grounded explanation"
    )
    at = explain_button.click().run()

    assert not at.exception
    messages = getattr(at, expected_kind)
    assert any(message.value == expected_message for message in messages)
    assert not any(
        item.value == "EVT-1 has the highest stored anomaly score."
        for item in at.markdown
    )
