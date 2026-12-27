"""Streamlit dashboard UI for SentinelLens.

This module is the only dashboard layer that imports Streamlit. Database reads
go through the typed query helpers in :mod:`src.dashboard.queries`, and CSV
uploads go through the existing in-memory stream import adapter.

Evaluation labels are shown only in separate evaluation metrics and reports;
they are never mixed into telemetry rows or used as model features or model
inputs.
"""

from __future__ import annotations

import csv
import io
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

import streamlit as st

from src.dashboard.queries import (
    MAX_PAGE_SIZE,
    Pagination,
    TelemetryFilters,
    TelemetrySeriesPoint,
    build_label_filters,
    build_telemetry_filters,
    build_telemetry_timeseries,
    get_overview,
    get_performance_trends,
    get_test_run_report,
    query_evaluation_labels,
    query_model_evaluation,
    query_model_predictions,
    query_model_runs,
    query_telemetry_events,
)
from src.data.generate import (
    LABEL_COLUMNS,
    TELEMETRY_COLUMNS,
    GroundTruthLabel,
    TelemetryEvent,
)
from src.data.export import (
    LABELS_EXPORT_FILENAME,
    TELEMETRY_EXPORT_FILENAME,
    build_labels_csv_export,
    build_telemetry_csv_export,
)
from src.data.importer import ImportSummary, import_csv_streams
from src.data.ingestion import CsvImportError, CsvSchemaError, RowIssue
from src.data.storage import (
    ModelPrediction,
    StoredModelRun,
    TelemetryDatabase,
    TelemetryOverview,
)
from src.evaluation import EvaluationMismatch, EvaluationReport
from src.llm import (
    DEFAULT_EXPLANATION_ANOMALY_LIMIT,
    DEFAULT_OLLAMA_BASE_URL,
    DEFAULT_OLLAMA_MODEL,
    AnomalyEvidence,
    GroundedExplanation,
    OllamaClient,
    OllamaError,
    OllamaResponseError,
    OllamaTimeoutError,
    OllamaUnavailableError,
    explain_stored_run,
)
from src.reports import (
    generate_report_explanation,
    render_report_json,
    render_report_markdown,
)
from src.models import IsolationForestConfig, run_isolation_forest_pipeline

ERROR_FILTER_OPTIONS = ("All events", "With errors", "Without errors")
_ERROR_FILTER_VALUES: dict[str, bool | None] = {
    "All events": None,
    "With errors": True,
    "Without errors": False,
}
TELEMETRY_SERIES_INTERVAL_OPTIONS = ("Day", "Hour")
_TELEMETRY_SERIES_INTERVAL_VALUES = {"Day": "day", "Hour": "hour"}
LABEL_STATUS_OPTIONS = ("All labels", "Anomalies only", "Normal only")
_LABEL_STATUS_VALUES: dict[str, bool | None] = {
    "All labels": None,
    "Anomalies only": True,
    "Normal only": False,
}
PAGE_SIZE_OPTIONS = (10, 25, 50, 100)
DEFAULT_PAGE_SIZE_INDEX = 2
ISSUES_PREVIEW_LIMIT = 20
MODEL_PREDICTIONS_PREVIEW_SIZE = 50
EVALUATION_CASES_PREVIEW_SIZE = 50


@dataclass(frozen=True, slots=True)
class UploadReport:
    """User-facing counts and issue messages from one stream import."""

    telemetry_rows_read: int
    telemetry_imported: int
    telemetry_skipped: int
    telemetry_invalid_rows: int
    telemetry_issues: tuple[str, ...]
    label_rows_read: int
    labels_imported: int
    labels_skipped: int
    label_invalid_rows: int
    label_unmatched: int
    label_issues: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class UploadErrorPresentation:
    """Friendly import error text plus preserved technical details."""

    message: str
    technical_details: str
    is_mismatch: bool


def build_dashboard_filters(
    *,
    event_id_contains: str | None = None,
    start_date: str | date | datetime | None = None,
    end_date: str | date | datetime | None = None,
    error_filter: str = ERROR_FILTER_OPTIONS[0],
    min_response_time_ms: float | None = None,
    max_response_time_ms: float | None = None,
) -> TelemetryFilters:
    """Translate dashboard widget values into validated query filters."""
    if error_filter not in _ERROR_FILTER_VALUES:
        raise ValueError(
            "error_filter must be one of: " + ", ".join(ERROR_FILTER_OPTIONS)
        )

    return build_telemetry_filters(
        event_id_contains=event_id_contains,
        start_timestamp=start_date,
        end_timestamp=end_date,
        has_errors=_ERROR_FILTER_VALUES[error_filter],
        min_response_time_ms=min_response_time_ms,
        max_response_time_ms=max_response_time_ms,
    )


def telemetry_event_row(event: TelemetryEvent) -> dict[str, object]:
    """Return a table row containing telemetry columns only."""
    return {
        "event_id": event.event_id,
        "timestamp": event.timestamp,
        "response_time_ms": event.response_time_ms,
        "error_count": event.error_count,
        "request_volume": event.request_volume,
        "cpu_utilization_pct": event.cpu_utilization_pct,
        "memory_utilization_pct": event.memory_utilization_pct,
    }


def evaluation_label_row(label: GroundTruthLabel) -> dict[str, object]:
    """Return a table row containing evaluation-label fields only."""
    return {
        "event_id": label.event_id,
        "is_anomaly": label.is_anomaly,
        "anomaly_type": label.anomaly_type,
    }


def telemetry_series_chart_rows(
    points: Sequence[TelemetrySeriesPoint],
) -> list[dict[str, object]]:
    """Return chart-ready rows for deterministic telemetry time-series points."""
    rows: list[dict[str, object]] = []
    for index, point in enumerate(points):
        if not isinstance(point, TelemetrySeriesPoint):
            raise TypeError(
                f"points[{index}] must be a TelemetrySeriesPoint"
            )
        rows.append(
            {
                "bucket_start": point.bucket_start,
                "event_count": point.event_count,
                "average_response_time_ms": point.average_response_time_ms,
                "total_error_count": point.total_error_count,
                "events_with_errors": point.events_with_errors,
                "total_request_volume": point.total_request_volume,
            }
        )
    return rows


def model_run_row(run: StoredModelRun) -> dict[str, object]:
    """Return a table row describing one stored model run."""
    return {
        "run_id": run.run_id,
        "created_at": run.created_at,
        "model_type": run.model_type,
        "n_estimators": run.n_estimators,
        "max_samples": run.max_samples,
        "contamination": run.contamination,
        "random_state": run.random_state,
        "training_row_count": run.training_row_count,
        "prediction_count": run.prediction_count,
        "predicted_anomaly_count": run.predicted_anomaly_count,
    }


def model_prediction_row(prediction: ModelPrediction) -> dict[str, object]:
    """Return a table row containing only stored model output fields."""
    return {
        "event_id": prediction.event_id,
        "predicted_anomaly": prediction.predicted_anomaly,
        "anomaly_score": prediction.anomaly_score,
    }


def format_evaluation_metric(value: float | None) -> str:
    """Format a precision/recall/F1 value, using N/A when undefined."""
    if value is None:
        return "N/A"
    return f"{value:.4f}"


def confusion_matrix_rows(report: EvaluationReport) -> list[dict[str, object]]:
    """Return a readable two-row confusion matrix for evaluation display."""
    return [
        {
            "prediction": "Predicted anomaly",
            "actual_anomaly": report.true_positive_count,
            "actual_normal": report.false_positive_count,
        },
        {
            "prediction": "Predicted normal",
            "actual_anomaly": report.false_negative_count,
            "actual_normal": report.true_negative_count,
        },
    ]


def evaluation_mismatch_row(
    mismatch: EvaluationMismatch,
) -> dict[str, object]:
    """Return evaluation-only details for one false positive or negative."""
    return {
        "event_id": mismatch.event_id,
        "anomaly_score": mismatch.anomaly_score,
        "actual_anomaly": mismatch.actual_anomaly,
        "anomaly_type": mismatch.anomaly_type,
    }


def explanation_evidence_row(
    rank: int, anomaly: AnomalyEvidence
) -> dict[str, object]:
    """Return exact observed telemetry and ML evidence for one anomaly."""
    if isinstance(rank, bool) or not isinstance(rank, int) or rank < 1:
        raise ValueError("rank must be a positive integer")
    if not isinstance(anomaly, AnomalyEvidence):
        raise TypeError("anomaly must be an AnomalyEvidence")
    return {
        "evidence_rank": rank,
        "event_id": anomaly.event_id,
        "timestamp": anomaly.timestamp,
        "anomaly_score": anomaly.anomaly_score,
        "response_time_ms": anomaly.response_time_ms,
        "error_count": anomaly.error_count,
        "request_volume": anomaly.request_volume,
        "cpu_utilization_pct": anomaly.cpu_utilization_pct,
        "memory_utilization_pct": anomaly.memory_utilization_pct,
    }


def format_average_response_time(overview: TelemetryOverview) -> str:
    """Format the overview average response time for display."""
    if overview.average_response_time_ms is None:
        return "N/A"
    return f"{overview.average_response_time_ms:.2f}"


def format_row_issue(issue: RowIssue) -> str:
    """Format a row-level import issue for display to the user."""
    location = (
        f"row {issue.row_number}"
        if issue.row_number is not None
        else "unmatched"
    )
    if issue.event_id is not None:
        return f"{location} (event {issue.event_id}): {issue.message}"
    return f"{location}: {issue.message}"


def format_expected_columns(columns: tuple[str, ...]) -> str:
    """Format expected CSV column names for concise display."""
    return ", ".join(columns)


def _read_upload_header(stream: object | None) -> tuple[str, ...] | None:
    """Read only the CSV header from an uploaded stream for error guidance."""
    if stream is None:
        return None
    read = getattr(stream, "read", None)
    if not callable(read):
        return None

    seek = getattr(stream, "seek", None)
    if callable(seek):
        try:
            seek(0)
        except (OSError, ValueError):
            return None

    try:
        content = read()
    except (OSError, ValueError):
        return None
    finally:
        if callable(seek):
            try:
                seek(0)
            except (OSError, ValueError):
                pass

    if isinstance(content, str):
        text = content[1:] if content.startswith("\ufeff") else content
    elif isinstance(content, (bytes, bytearray, memoryview)):
        try:
            text = bytes(content).decode("utf-8-sig")
        except UnicodeDecodeError:
            return None
    else:
        return None

    if not text:
        return None
    try:
        header = next(csv.reader(io.StringIO(text, newline=""), strict=True))
    except (csv.Error, StopIteration):
        return None
    return tuple(header)


def _matches_columns(
    header: tuple[str, ...] | None, columns: tuple[str, ...]
) -> bool:
    """Return True when a header matches the expected column set."""
    return (
        header is not None
        and len(header) == len(columns)
        and set(header) == set(columns)
    )


def build_upload_error_presentation(
    error: Exception,
    *,
    telemetry_upload: object | None = None,
    labels_upload: object | None = None,
) -> UploadErrorPresentation:
    """Create a friendly upload error while preserving the original details.

    Validation still happens in the importer/ingestion layer; this helper only
    classifies an already-raised error for display. Header inspection is used
    solely to notice when a telemetry CSV and an evaluation-label CSV have been
    selected in each other's uploader.
    """
    technical_details = f"{type(error).__name__}: {error}"
    if not isinstance(error, CsvSchemaError):
        return UploadErrorPresentation(
            message=f"CSV import failed: {error}",
            technical_details=technical_details,
            is_mismatch=False,
        )

    telemetry_header = _read_upload_header(telemetry_upload)
    labels_header = _read_upload_header(labels_upload)
    telemetry_has_labels_schema = _matches_columns(
        telemetry_header, LABEL_COLUMNS
    )
    labels_has_telemetry_schema = _matches_columns(
        labels_header, TELEMETRY_COLUMNS
    )

    # The importer validates telemetry before labels, so inspect uploaders in
    # the same order when identifying which schema error was raised.
    if telemetry_upload is not None and not _matches_columns(
        telemetry_header, TELEMETRY_COLUMNS
    ):
        if telemetry_has_labels_schema:
            message = (
                "This looks like an evaluation-label CSV, but it was selected "
                "in the Telemetry CSV uploader.\n\n"
                "Upload the telemetry file in the Telemetry CSV uploader and "
                "the evaluation-label file in the Evaluation-label CSV "
                "uploader.\n\n"
                "Expected telemetry columns: "
                f"{format_expected_columns(TELEMETRY_COLUMNS)}\n"
                "Expected evaluation-label columns: "
                f"{format_expected_columns(LABEL_COLUMNS)}"
            )
            return UploadErrorPresentation(
                message=message,
                technical_details=technical_details,
                is_mismatch=True,
            )
        message = (
            f"CSV import failed: {error}\n\n"
            "Expected telemetry columns: "
            f"{format_expected_columns(TELEMETRY_COLUMNS)}"
        )
        return UploadErrorPresentation(
            message=message,
            technical_details=technical_details,
            is_mismatch=False,
        )

    if labels_upload is not None and not _matches_columns(
        labels_header, LABEL_COLUMNS
    ):
        if labels_has_telemetry_schema:
            message = (
                "This looks like a telemetry CSV, but it was selected in the "
                "Evaluation-label CSV uploader.\n\n"
                "Upload the telemetry file in the Telemetry CSV uploader and "
                "the evaluation-label file in the Evaluation-label CSV "
                "uploader.\n\n"
                "Expected telemetry columns: "
                f"{format_expected_columns(TELEMETRY_COLUMNS)}\n"
                "Expected evaluation-label columns: "
                f"{format_expected_columns(LABEL_COLUMNS)}"
            )
            return UploadErrorPresentation(
                message=message,
                technical_details=technical_details,
                is_mismatch=True,
            )
        message = (
            f"CSV import failed: {error}\n\n"
            "Expected evaluation-label columns: "
            f"{format_expected_columns(LABEL_COLUMNS)}"
        )
        return UploadErrorPresentation(
            message=message,
            technical_details=technical_details,
            is_mismatch=False,
        )

    return UploadErrorPresentation(
        message=f"CSV import failed: {error}",
        technical_details=technical_details,
        is_mismatch=False,
    )


def build_upload_report(summary: ImportSummary) -> UploadReport:
    """Build user-facing counts and issue messages from an import summary."""
    label_issue_total = len(summary.label_issues)
    label_invalid_rows = summary.labels.issue_count
    label_unmatched = max(0, label_issue_total - label_invalid_rows)
    return UploadReport(
        telemetry_rows_read=summary.telemetry.total_rows,
        telemetry_imported=summary.events_inserted.inserted,
        telemetry_skipped=summary.events_inserted.skipped,
        telemetry_invalid_rows=summary.telemetry.issue_count,
        telemetry_issues=tuple(
            format_row_issue(issue) for issue in summary.telemetry.issues
        ),
        label_rows_read=summary.labels.total_rows,
        labels_imported=summary.labels_inserted.inserted,
        labels_skipped=summary.labels_inserted.skipped,
        label_invalid_rows=label_invalid_rows,
        label_unmatched=label_unmatched,
        label_issues=tuple(
            format_row_issue(issue) for issue in summary.label_issues
        ),
    )


def _render_issue_list(title: str, issues: tuple[str, ...]) -> None:
    """Render a bounded list of import issue messages."""
    st.markdown(f"**{title}**")
    for message in issues[:ISSUES_PREVIEW_LIMIT]:
        st.write(f"- {message}")
    if len(issues) > ISSUES_PREVIEW_LIMIT:
        st.caption(
            f"Showing the first {ISSUES_PREVIEW_LIMIT} of {len(issues)} issues."
        )


def render_overview(database: TelemetryDatabase) -> None:
    """Render telemetry statistics separately from evaluation-label counts."""
    overview = get_overview(database)
    st.subheader("Overview")

    st.markdown("**Telemetry metrics**")
    telemetry_columns = st.columns(4)
    telemetry_columns[0].metric(
        "Total telemetry events", f"{overview.total_events:,}"
    )
    telemetry_columns[1].metric(
        "Average response time (ms)",
        format_average_response_time(overview),
    )
    telemetry_columns[2].metric(
        "Total error count", f"{overview.total_error_count:,}"
    )
    telemetry_columns[3].metric(
        "Events with errors", f"{overview.events_with_errors:,}"
    )

    st.markdown("**Evaluation-label metrics (separate from telemetry)**")
    label_columns = st.columns(2)
    label_columns[0].metric(
        "Evaluation label count", f"{overview.evaluation_label_count:,}"
    )
    label_columns[1].metric(
        "Evaluation anomaly count", f"{overview.evaluation_anomaly_count:,}"
    )
    st.caption(
        "Evaluation labels are ground truth for later evaluation only. They "
        "are stored separately and are never telemetry features or model "
        "inputs."
    )

    st.markdown(
        "**Model output metrics (separate from telemetry and evaluation labels)**"
    )
    model_columns = st.columns(3)
    model_columns[0].metric(
        "Stored model runs", f"{overview.model_run_count:,}"
    )
    model_columns[1].metric(
        "Stored model predictions", f"{overview.model_prediction_count:,}"
    )
    model_columns[2].metric(
        "Predicted anomalies (model)", f"{overview.predicted_anomaly_count:,}"
    )
    st.caption(
        "Model outputs are stored separately from telemetry events and "
        "evaluation labels. Evaluation metrics are calculated only in the "
        "Model outputs section against stored ground-truth labels."
    )


def render_telemetry_timeseries(
    database: TelemetryDatabase,
    filters: TelemetryFilters,
) -> None:
    """Render filtered telemetry aggregates as simple line charts."""
    st.markdown("**Telemetry time series (current filters)**")
    interval_label = st.selectbox(
        "Time-series interval",
        TELEMETRY_SERIES_INTERVAL_OPTIONS,
        index=0,
        key="telemetry_series_interval",
    )
    interval = _TELEMETRY_SERIES_INTERVAL_VALUES.get(interval_label, "day")
    try:
        points = build_telemetry_timeseries(
            database, filters, interval=interval
        )
    except (TypeError, ValueError) as exc:
        st.error(f"Telemetry time series unavailable: {exc}")
        return
    if not points:
        st.info(
            "No telemetry events match the current filters for time-series "
            "display."
        )
        return

    rows = telemetry_series_chart_rows(points)
    st.caption(
        f"{len(points):,} {interval} bucket(s) built from stored telemetry "
        "events only; evaluation labels are not included."
    )
    st.caption("Average response time (ms) per bucket")
    st.line_chart(rows, x="bucket_start", y="average_response_time_ms")
    st.caption("Total error count per bucket")
    st.line_chart(rows, x="bucket_start", y="total_error_count")
    st.caption("Total request volume per bucket")
    st.line_chart(rows, x="bucket_start", y="total_request_volume")


def render_telemetry_explorer(database: TelemetryDatabase) -> None:
    """Render filters, charts, pagination, and the telemetry-only table."""
    st.subheader("Telemetry explorer")

    event_id = st.text_input(
        "Event ID contains",
        key="filter_event_id",
        placeholder="e.g. EVT-000042",
    )
    date_columns = st.columns(2)
    start_date = date_columns[0].date_input(
        "Start date (UTC)",
        value=None,
        key="filter_start_date",
    )
    end_date = date_columns[1].date_input(
        "End date (UTC)",
        value=None,
        key="filter_end_date",
    )

    error_filter = st.selectbox(
        "Error status",
        ERROR_FILTER_OPTIONS,
        index=0,
        key="filter_error_status",
    )

    response_columns = st.columns(2)
    min_response = response_columns[0].number_input(
        "Minimum response time (ms)",
        min_value=0.0,
        value=None,
        step=10.0,
        format="%.2f",
        placeholder="No minimum",
        key="filter_min_response_time",
    )
    max_response = response_columns[1].number_input(
        "Maximum response time (ms)",
        min_value=0.0,
        value=None,
        step=10.0,
        format="%.2f",
        placeholder="No maximum",
        key="filter_max_response_time",
    )
    page_size = st.selectbox(
        "Rows per page",
        PAGE_SIZE_OPTIONS,
        index=DEFAULT_PAGE_SIZE_INDEX,
        key="telemetry_page_size",
    )

    try:
        filters = build_dashboard_filters(
            event_id_contains=event_id,
            start_date=start_date,
            end_date=end_date,
            error_filter=error_filter,
            min_response_time_ms=min_response,
            max_response_time_ms=max_response,
        )
    except ValueError as exc:
        st.error(f"Invalid telemetry filters: {exc}")
        return

    first_page = query_telemetry_events(
        database,
        filters,
        Pagination(page=1, page_size=page_size),
    )
    if first_page.total == 0:
        st.info("No telemetry events match the current filters.")
        return

    render_telemetry_timeseries(database, filters)

    total_pages = first_page.total_pages
    page_key = "telemetry_page"
    requested_page = st.session_state.get(page_key, 1)
    if isinstance(requested_page, bool) or not isinstance(requested_page, int):
        requested_page = 1
    requested_page = max(1, min(requested_page, total_pages))
    if st.session_state.get(page_key) != requested_page:
        st.session_state[page_key] = requested_page

    selected_page = st.selectbox(
        "Page",
        options=tuple(range(1, total_pages + 1)),
        index=requested_page - 1,
        format_func=lambda page: f"Page {page} of {total_pages}",
        key=page_key,
    )
    page = (
        first_page
        if selected_page == 1
        else query_telemetry_events(
            database,
            filters,
            Pagination(page=selected_page, page_size=page_size),
        )
    )

    first_index = (page.page - 1) * page.page_size + 1
    last_index = first_index + len(page.items) - 1
    st.caption(
        f"Showing {first_index:,}-{last_index:,} of {page.total:,} telemetry "
        f"events (page {page.page:,} of {page.total_pages:,})."
    )

    rows = [telemetry_event_row(event) for event in page.items]
    st.dataframe(rows, width="stretch", hide_index=True)


def render_label_explorer(database: TelemetryDatabase) -> None:
    """Render filters, pagination, and evaluation-label-only table."""
    st.subheader("Evaluation labels (ground truth, evaluation only)")
    st.caption(
        "Evaluation labels are stored separately from telemetry and are never "
        "joined to telemetry rows or used as model inputs."
    )
    filter_columns = st.columns(2)
    event_id = filter_columns[0].text_input(
        "Label event ID contains",
        key="label_filter_event_id",
        placeholder="e.g. EVT-000042",
    )
    anomaly_type = filter_columns[1].text_input(
        "Anomaly type equals",
        key="label_filter_anomaly_type",
        placeholder="e.g. latency_spike (blank for all)",
    )
    control_columns = st.columns(2)
    status_filter = control_columns[0].selectbox(
        "Label status",
        LABEL_STATUS_OPTIONS,
        index=0,
        key="label_filter_status",
    )
    page_size = control_columns[1].selectbox(
        "Labels per page",
        PAGE_SIZE_OPTIONS,
        index=DEFAULT_PAGE_SIZE_INDEX,
        key="label_page_size",
    )

    try:
        filters = build_label_filters(
            event_id_contains=event_id,
            is_anomaly=_LABEL_STATUS_VALUES[status_filter],
            anomaly_type=anomaly_type,
        )
    except ValueError as exc:
        st.error(f"Invalid evaluation-label filters: {exc}")
        return

    first_page = query_evaluation_labels(
        database,
        Pagination(page=1, page_size=page_size),
        filters=filters,
    )
    if first_page.total == 0:
        st.info("No evaluation labels match the current filters.")
        return

    total_pages = first_page.total_pages
    page_key = "label_page"
    requested_page = st.session_state.get(page_key, 1)
    if isinstance(requested_page, bool) or not isinstance(requested_page, int):
        requested_page = 1
    requested_page = max(1, min(requested_page, total_pages))
    if st.session_state.get(page_key) != requested_page:
        st.session_state[page_key] = requested_page

    selected_page = st.selectbox(
        "Label page",
        options=tuple(range(1, total_pages + 1)),
        index=requested_page - 1,
        format_func=lambda page: f"Page {page} of {total_pages}",
        key=page_key,
    )
    page = (
        first_page
        if selected_page == 1
        else query_evaluation_labels(
            database,
            Pagination(page=selected_page, page_size=page_size),
            filters=filters,
        )
    )
    first_index = (page.page - 1) * page.page_size + 1
    last_index = first_index + len(page.items) - 1
    st.caption(
        f"Showing {first_index:,}-{last_index:,} of {page.total:,} evaluation "
        f"labels (page {page.page:,} of {page.total_pages:,})."
    )
    st.dataframe(
        [evaluation_label_row(label) for label in page.items],
        width="stretch",
        hide_index=True,
    )


def render_data_export(database: TelemetryDatabase) -> None:
    """Render canonical CSV download controls for stored telemetry and labels."""
    st.subheader("Data export")
    st.caption(
        "Downloads use canonical import-compatible CSV headers. Telemetry and "
        "evaluation labels are exported separately. Collected request metadata "
        "(endpoint, HTTP method, status, test-run link) is not included in "
        "these canonical CSV files."
    )
    overview = get_overview(database)
    export_columns = st.columns(2)
    with export_columns[0]:
        if overview.total_events == 0:
            st.caption("No stored telemetry events to export.")
        else:
            st.download_button(
                "Download telemetry CSV",
                data=build_telemetry_csv_export(database),
                file_name=TELEMETRY_EXPORT_FILENAME,
                mime="text/csv",
                key="export_telemetry_csv",
            )
    with export_columns[1]:
        if overview.evaluation_label_count == 0:
            st.caption("No stored evaluation labels to export.")
        else:
            st.download_button(
                "Download evaluation-label CSV",
                data=build_labels_csv_export(database),
                file_name=LABELS_EXPORT_FILENAME,
                mime="text/csv",
                key="export_labels_csv",
            )


def render_csv_upload(database: TelemetryDatabase) -> None:
    """Render independent telemetry and evaluation-label CSV upload controls."""
    st.subheader("CSV upload")
    st.caption(
        "Telemetry CSV belongs in the Telemetry CSV uploader. Evaluation-label "
        "CSV belongs in the Evaluation-label CSV uploader. Files are validated "
        "in memory using the stream importer; no temporary files are created."
    )

    upload_columns = st.columns(2)
    with upload_columns[0]:
        telemetry_upload = st.file_uploader(
            "Telemetry CSV",
            type=["csv"],
            key="telemetry_csv_upload",
            help=(
                "Telemetry data only. Expected columns: "
                + format_expected_columns(TELEMETRY_COLUMNS)
            ),
        )
    with upload_columns[1]:
        labels_upload = st.file_uploader(
            "Evaluation-label CSV",
            type=["csv"],
            key="labels_csv_upload",
            help=(
                "Evaluation labels only, stored separately for evaluation. "
                "Expected columns: "
                + format_expected_columns(LABEL_COLUMNS)
            ),
        )

    no_files = telemetry_upload is None and labels_upload is None
    if st.button(
        "Import uploaded CSV files",
        key="import_csv_button",
        disabled=no_files,
    ):
        try:
            summary = import_csv_streams(
                telemetry_stream=(
                    telemetry_upload if telemetry_upload is not None else None
                ),
                labels_stream=(
                    labels_upload if labels_upload is not None else None
                ),
                db_path=database.db_path,
                telemetry_source_name=(
                    telemetry_upload.name
                    if telemetry_upload is not None
                    else "<uploaded telemetry CSV>"
                ),
                labels_source_name=(
                    labels_upload.name
                    if labels_upload is not None
                    else "<uploaded labels CSV>"
                ),
            )
        except (CsvImportError, ValueError, OSError, sqlite3.Error) as exc:
            st.session_state.pop("last_import_summary", None)
            presentation = build_upload_error_presentation(
                exc,
                telemetry_upload=telemetry_upload,
                labels_upload=labels_upload,
            )
            st.error(presentation.message)
            with st.expander("Technical details"):
                st.code(presentation.technical_details, language="text")
        else:
            st.session_state["last_import_summary"] = summary
            st.rerun()

    stored_summary = st.session_state.get("last_import_summary")
    if isinstance(stored_summary, ImportSummary):
        report = build_upload_report(stored_summary)
        st.success("CSV import completed. Dashboard data refreshed.")

        st.markdown("**Telemetry CSV results**")
        telemetry_columns = st.columns(4)
        telemetry_columns[0].metric(
            "Telemetry rows read", f"{report.telemetry_rows_read:,}"
        )
        telemetry_columns[1].metric(
            "Telemetry imported", f"{report.telemetry_imported:,}"
        )
        telemetry_columns[2].metric(
            "Telemetry skipped (duplicates)",
            f"{report.telemetry_skipped:,}",
        )
        telemetry_columns[3].metric(
            "Telemetry invalid rows",
            f"{report.telemetry_invalid_rows:,}",
        )

        st.markdown("**Evaluation-label CSV results**")
        label_columns = st.columns(4)
        label_columns[0].metric(
            "Label rows read", f"{report.label_rows_read:,}"
        )
        label_columns[1].metric(
            "Labels imported", f"{report.labels_imported:,}"
        )
        label_columns[2].metric(
            "Labels skipped (duplicates)", f"{report.labels_skipped:,}"
        )
        label_columns[3].metric(
            "Label invalid rows", f"{report.label_invalid_rows:,}"
        )

        if report.label_unmatched:
            st.warning(
                f"{report.label_unmatched} evaluation label(s) had no matching "
                "stored telemetry event and were skipped."
            )
        if report.telemetry_issues or report.label_issues:
            with st.expander("Upload warnings and skipped rows"):
                if report.telemetry_issues:
                    _render_issue_list(
                        "Telemetry rows", report.telemetry_issues
                    )
                if report.label_issues:
                    _render_issue_list(
                        "Evaluation-label rows", report.label_issues
                    )


def _render_evaluation_mismatches(
    title: str,
    mismatches: tuple[EvaluationMismatch, ...],
    total_count: int,
) -> None:
    """Render a bounded evaluation table for false positives or negatives."""
    st.markdown(f"**{title} ({total_count:,})**")
    if not mismatches:
        st.caption(f"No {title.lower()}.")
        return
    if total_count > EVALUATION_CASES_PREVIEW_SIZE:
        st.caption(
            f"Showing the first {EVALUATION_CASES_PREVIEW_SIZE:,} of "
            f"{total_count:,} {title.lower()}."
        )
    st.dataframe(
        [
            evaluation_mismatch_row(mismatch)
            for mismatch in mismatches[:EVALUATION_CASES_PREVIEW_SIZE]
        ],
        width="stretch",
        hide_index=True,
    )


def render_model_evaluation(report: EvaluationReport) -> None:
    """Render evaluation metrics and errors against separate ground truth."""
    st.markdown("**Evaluation against stored ground-truth labels**")
    st.caption(
        "This section compares stored predictions with separate ground-truth "
        "labels only after prediction. Labels are never model inputs and do "
        "not alter stored predictions."
    )
    if report.evaluated_count == 0:
        st.info(
            "No stored ground-truth labels match this model run's predictions "
            "yet."
        )
    else:
        metric_columns = st.columns(4)
        metric_columns[0].metric(
            "Precision", format_evaluation_metric(report.precision)
        )
        metric_columns[1].metric(
            "Recall", format_evaluation_metric(report.recall)
        )
        metric_columns[2].metric(
            "F1-score", format_evaluation_metric(report.f1_score)
        )
        metric_columns[3].metric(
            "Evaluated predictions", f"{report.evaluated_count:,}"
        )
        st.caption(
            f"True positives: {report.true_positive_count:,} | True negatives: "
            f"{report.true_negative_count:,} | False positives: "
            f"{report.false_positive_count:,} | False negatives: "
            f"{report.false_negative_count:,}. Predictions missing labels: "
            f"{report.missing_label_count:,}. Stored labels for unpredicted "
            f"events ignored: {report.ignored_label_count:,}."
        )
        st.dataframe(
            confusion_matrix_rows(report),
            width="stretch",
            hide_index=True,
        )
    if report.evaluated_count == 0 and (
        report.missing_label_count or report.ignored_label_count
    ):
        st.caption(
            f"Predictions missing labels: {report.missing_label_count:,}. "
            f"Stored labels for unpredicted events ignored: "
            f"{report.ignored_label_count:,}."
        )
    if report.evaluated_count:
        _render_evaluation_mismatches(
            "False positives",
            report.false_positives,
            report.false_positive_count,
        )
        _render_evaluation_mismatches(
            "False negatives",
            report.false_negatives,
            report.false_negative_count,
        )


def render_model_explanation(
    database: TelemetryDatabase, selected_run: StoredModelRun
) -> None:
    """Render local Ollama explanation controls and generated output."""
    st.markdown("**Grounded AI explanation (local Ollama)**")
    st.caption(
        "Generates an unverified explanation from stored telemetry and model "
        f"outputs using local Ollama at {DEFAULT_OLLAMA_BASE_URL}. The model "
        "never generates, changes, or overrides anomaly predictions or scores."
    )
    if selected_run.predicted_anomaly_count == 0:
        st.info("This model run has no model-predicted anomalies to explain.")
        return

    model_name = st.text_input(
        "Ollama model",
        value=DEFAULT_OLLAMA_MODEL,
        key="ollama_model_name",
        help=(
            "Name of a model already installed locally in Ollama. The default "
            "model must be pulled locally before use."
        ),
    )
    normalized_model_name = (
        model_name.strip() if isinstance(model_name, str) else ""
    )
    if not normalized_model_name:
        st.caption("Enter a local Ollama model name to generate an explanation.")
    if st.button(
        "Generate grounded explanation",
        key="explain_model_run_button",
        disabled=not normalized_model_name,
    ):
        try:
            client = OllamaClient(model=normalized_model_name)
            with st.spinner(
                "Generating explanation with local Ollama..."
            ):
                explanation = explain_stored_run(
                    database,
                    selected_run.run_id,
                    client=client,
                    max_anomalies=DEFAULT_EXPLANATION_ANOMALY_LIMIT,
                )
        except OllamaTimeoutError as exc:
            st.session_state.pop("last_model_explanation", None)
            st.warning(f"AI explanation timed out: {exc}")
        except OllamaUnavailableError as exc:
            st.session_state.pop("last_model_explanation", None)
            st.warning(f"AI explanation unavailable: {exc}")
        except OllamaResponseError as exc:
            st.session_state.pop("last_model_explanation", None)
            st.error(f"AI explanation failed: {exc}")
        except OllamaError as exc:
            st.session_state.pop("last_model_explanation", None)
            st.error(f"AI explanation failed: {exc}")
        except (TypeError, ValueError, sqlite3.Error, OSError) as exc:
            st.session_state.pop("last_model_explanation", None)
            st.error(f"AI explanation failed: {exc}")
        else:
            st.session_state["last_model_explanation"] = explanation

    stored = st.session_state.get("last_model_explanation")
    if not (
        isinstance(stored, GroundedExplanation)
        and stored.run_id == selected_run.run_id
    ):
        return
    evidence = stored.evidence
    st.caption(
        f"Generated locally by Ollama model {stored.model}. This explanation "
        "is unverified, may be incomplete or incorrect, and does not change "
        "stored predictions or anomaly scores."
    )
    st.markdown("**Observed evidence supplied to Ollama**")
    st.caption(
        f"Top {evidence.selected_anomaly_count:,} model-detected anomalies "
        f"(out of {evidence.model_run.predicted_anomaly_count:,} predicted "
        "anomalies), ordered by descending stored anomaly score. Stored "
        f"telemetry averages across {evidence.telemetry_summary.event_count:,} "
        f"events: response time "
        f"{evidence.telemetry_summary.average_response_time_ms:.2f} ms, "
        f"errors {evidence.telemetry_summary.average_error_count:.2f}, "
        f"requests {evidence.telemetry_summary.average_request_volume:.2f}, "
        f"CPU {evidence.telemetry_summary.average_cpu_utilization_pct:.2f}%, "
        f"memory "
        f"{evidence.telemetry_summary.average_memory_utilization_pct:.2f}%."
    )
    st.dataframe(
        [
            explanation_evidence_row(rank, anomaly)
            for rank, anomaly in enumerate(evidence.anomalies, start=1)
        ],
        width="stretch",
        hide_index=True,
    )
    st.markdown("**Generated summary and hypotheses (unverified)**")
    st.markdown(stored.summary)
    st.markdown("**Possible hypotheses (not confirmed causes)**")
    if stored.hypotheses:
        for hypothesis in stored.hypotheses:
            st.markdown(f"- {hypothesis}")
    else:
        st.caption("No hypotheses were returned.")
    st.markdown(
        "**Suggested follow-up checks (unverified recommendations)**"
    )
    if stored.recommendations:
        for recommendation in stored.recommendations:
            st.markdown(f"- {recommendation}")
    else:
        st.caption("No recommendations were returned.")


def render_model_outputs(database: TelemetryDatabase) -> None:
    """Render stored model runs, predictions, and separate evaluation reports."""
    st.subheader("Model outputs")
    st.caption(
        "Model runs and event-aligned predictions are stored in separate "
        "tables from telemetry events and evaluation labels. This section "
        "trains an Isolation Forest on stored telemetry, displays model "
        "outputs, and evaluates stored predictions against separate "
        "ground-truth labels; labels are never used for training or "
        "prediction."
    )

    st.markdown("**Model run configuration**")
    st.caption(
        "Configuration applies only to the next new run; stored runs remain "
        "immutable. max_samples and contamination stay fixed at 'auto' so "
        "they are not tuned using evaluation labels."
    )
    configuration_columns = st.columns(3)
    with configuration_columns[0]:
        n_estimators = st.number_input(
            "Isolation Forest trees",
            min_value=1,
            max_value=500,
            value=100,
            step=1,
            key="model_n_estimators",
        )
    with configuration_columns[1]:
        random_state = st.number_input(
            "Random state",
            min_value=0,
            max_value=2**32 - 1,
            value=42,
            step=1,
            key="model_random_state",
        )
    with configuration_columns[2]:
        train_fraction = st.number_input(
            "Training split fraction",
            min_value=0.5,
            max_value=0.95,
            value=0.8,
            step=0.05,
            format="%.2f",
            key="model_train_fraction",
        )

    event_count = database.count_events()
    can_run_model = event_count >= 3
    if st.button(
        "Train Isolation Forest and store predictions",
        key="run_model_button",
        disabled=not can_run_model,
    ):
        now = datetime.now(timezone.utc)
        run_id = "dashboard-" + now.strftime("%Y%m%dT%H%M%S%fZ")
        try:
            config = IsolationForestConfig(
                n_estimators=int(n_estimators),
                random_state=int(random_state),
            )
            result = run_isolation_forest_pipeline(
                database,
                run_id=run_id,
                config=config,
                train_fraction=float(train_fraction),
                created_at=now,
            )
        except (TypeError, ValueError, sqlite3.Error, OSError) as exc:
            st.session_state.pop("last_model_run", None)
            st.error(f"Model run failed: {exc}")
        else:
            st.session_state["last_model_run"] = result.stored_run
            st.rerun()

    if not can_run_model:
        st.caption(
            "At least 3 stored telemetry events are required to train and "
            "evaluate an Isolation Forest split."
        )

    last_run = st.session_state.get("last_model_run")
    if isinstance(last_run, StoredModelRun):
        st.success(
            f"Model run {last_run.run_id} stored with "
            f"{last_run.prediction_count:,} predictions "
            f"({last_run.predicted_anomaly_count:,} predicted anomalies)."
        )

    runs_page = query_model_runs(
        database, Pagination(page=1, page_size=MAX_PAGE_SIZE)
    )
    if runs_page.total == 0:
        st.info("No stored model runs yet.")
        return

    if runs_page.total > len(runs_page.items):
        st.caption(
            f"Showing the latest {len(runs_page.items):,} of "
            f"{runs_page.total:,} stored model runs."
        )
    st.dataframe(
        [model_run_row(run) for run in runs_page.items],
        width="stretch",
        hide_index=True,
    )

    run_ids = [run.run_id for run in runs_page.items]
    selected_run_id = st.selectbox(
        "Model run",
        options=run_ids,
        index=0,
        key="model_run_selector",
    )
    selected_run = next(
        run for run in runs_page.items if run.run_id == selected_run_id
    )
    run_columns = st.columns(3)
    run_columns[0].metric(
        "Model training rows", f"{selected_run.training_row_count:,}"
    )
    run_columns[1].metric(
        "Model stored predictions", f"{selected_run.prediction_count:,}"
    )
    run_columns[2].metric(
        "Model predicted anomalies",
        f"{selected_run.predicted_anomaly_count:,}",
    )
    st.caption(
        f"Run {selected_run.run_id} | created {selected_run.created_at} | "
        f"{selected_run.model_type} n_estimators={selected_run.n_estimators}, "
        f"max_samples={selected_run.max_samples}, "
        f"contamination={selected_run.contamination}, "
        f"random_state={selected_run.random_state}"
    )

    predictions_page = query_model_predictions(
        database,
        selected_run.run_id,
        Pagination(page=1, page_size=MODEL_PREDICTIONS_PREVIEW_SIZE),
    )
    if predictions_page.total == 0:
        st.caption("This model run has no stored predictions.")
        return
    st.caption(
        f"Showing {len(predictions_page.items):,} of "
        f"{predictions_page.total:,} stored predictions for this run "
        "(higher anomaly scores mean more anomalous)."
    )
    st.dataframe(
        [
            model_prediction_row(prediction)
            for prediction in predictions_page.items
        ],
        width="stretch",
        hide_index=True,
    )

    try:
        evaluation = query_model_evaluation(database, selected_run.run_id)
    except (TypeError, ValueError, sqlite3.Error, OSError) as exc:
        st.error(f"Evaluation failed: {exc}")
    else:
        render_model_evaluation(evaluation)

    render_model_explanation(database, selected_run)


def _safe_filename_fragment(value: str) -> str:
    cleaned = "".join(
        character if character.isalnum() or character in "-_." else "_"
        for character in value
    )
    return cleaned[:80] or "qa_run"


def render_qa_reports(database: TelemetryDatabase) -> None:
    """Render stored Playwright QA runs, findings, trends, and downloads."""
    st.header("QA test runs and reports")
    total_runs = database.count_test_runs()
    if total_runs == 0:
        st.info(
            "No Playwright QA test runs are stored yet. Run "
            "`python -m src.qa` locally to create a correlated run."
        )
        return

    runs = database.fetch_test_runs(limit=50)
    run_labels = {
        run.run_id: f"{run.run_id} ({run.status}, {run.started_at})"
        for run in runs
    }
    selected_run_id = st.selectbox(
        "Select QA test run",
        options=[run.run_id for run in runs],
        format_func=lambda run_id: run_labels.get(run_id, run_id),
        key="qa_report_run_select",
    )
    try:
        report = get_test_run_report(database, selected_run_id)
    except (TypeError, ValueError, sqlite3.Error, OSError) as exc:
        st.error(f"QA report unavailable: {exc}")
        return

    columns = st.columns(5)
    columns[0].metric("QA run status", report.run.status.title())
    columns[1].metric(
        "QA tests passed",
        f"{report.run.passed_count}/{report.run.test_count}",
    )
    columns[2].metric(
        "Collected requests", f"{report.telemetry.request_count:,}"
    )
    columns[3].metric(
        "QA avg response time",
        (
            "N/A"
            if report.telemetry.average_response_time_ms is None
            else f"{report.telemetry.average_response_time_ms:.2f} ms"
        ),
    )
    columns[4].metric(
        "QA request error rate",
        f"{report.telemetry.error_rate * 100:.1f}%",
    )

    st.subheader("QA test-case results")
    if report.results:
        st.dataframe(
            [
                {
                    "Test": result.test_name,
                    "Status": result.status,
                    "Duration (ms)": round(result.duration_ms, 2),
                    "Error": result.error_message or "",
                }
                for result in report.results
            ],
            width="stretch",
            hide_index=True,
        )
    else:
        st.info("No test-case results are stored for this run.")

    st.subheader("Anomaly and operational findings")
    if report.patterns:
        for finding in report.patterns:
            message = (
                f"[{finding.severity}] {finding.code}: {finding.summary} "
                f"Evidence: {finding.evidence}"
            )
            if finding.severity == "high":
                st.error(message)
            elif finding.severity == "warning":
                st.warning(message)
            else:
                st.info(message)
    else:
        st.success(
            "No deterministic operational findings crossed configured "
            "thresholds."
        )

    safe_run_id = _safe_filename_fragment(report.run.run_id)
    download_columns = st.columns(2)
    download_columns[0].download_button(
        "Download Markdown report",
        data=render_report_markdown(report),
        file_name=f"sentinel_lens_report_{safe_run_id}.md",
        mime="text/markdown",
        key="qa_report_download_markdown",
    )
    download_columns[1].download_button(
        "Download JSON report",
        data=render_report_json(report),
        file_name=f"sentinel_lens_report_{safe_run_id}.json",
        mime="application/json",
        key="qa_report_download_json",
    )

    with st.expander("Performance trends across recent runs"):
        trends = get_performance_trends(database, limit=20)
        if trends.points:
            st.dataframe(
                [
                    {
                        "Run": point.run_id,
                        "Started": point.started_at,
                        "Status": point.status,
                        "Tests passed": f"{point.passed_count}/{point.test_count}",
                        "Requests": point.request_count,
                        "Avg ms": point.average_response_time_ms,
                        "P95 ms": point.p95_response_time_ms,
                        "Error rate": point.error_rate,
                    }
                    for point in trends.points
                ],
                width="stretch",
                hide_index=True,
            )
        else:
            st.info("No QA runs are available for trends.")

    if st.button(
        "Generate grounded report explanation (local Ollama)",
        key="qa_report_generate_explanation",
    ):
        try:
            explanation = generate_report_explanation(
                database, selected_run_id
            )
        except OllamaError as exc:
            st.error(f"Report explanation unavailable: {exc}")
        else:
            st.warning(
                "Unverified local LLM-generated explanation. Observed report "
                "metrics and findings above are computed deterministically and "
                "are not changed by this text."
            )
            st.write(f"**Model:** `{explanation.model}`")
            st.write(f"**Summary:** {explanation.summary}")
            st.write("**Hypotheses to verify:**")
            if explanation.hypotheses:
                for item in explanation.hypotheses:
                    st.write(f"- {item}")
            else:
                st.write("- None generated.")
            st.write("**Recommendations:**")
            if explanation.recommendations:
                for item in explanation.recommendations:
                    st.write(f"- {item}")
            else:
                st.write("- None generated.")


def render_dashboard(db_path: str | Path | None = None) -> None:
    """Render the complete SentinelLens Streamlit dashboard."""
    st.set_page_config(page_title="SentinelLens", layout="wide")
    st.title("SentinelLens")
    st.caption(
        "Local, privacy-conscious synthetic telemetry monitoring. All data is "
        "synthetic."
    )

    database = (
        TelemetryDatabase(db_path)
        if db_path is not None
        else TelemetryDatabase()
    )

    render_overview(database)
    st.divider()
    render_telemetry_explorer(database)
    st.divider()
    render_label_explorer(database)
    st.divider()
    render_csv_upload(database)
    st.divider()
    render_data_export(database)
    st.divider()
    render_model_outputs(database)
    st.divider()
    render_qa_reports(database)


__all__ = [
    "DEFAULT_PAGE_SIZE_INDEX",
    "ERROR_FILTER_OPTIONS",
    "EVALUATION_CASES_PREVIEW_SIZE",
    "ISSUES_PREVIEW_LIMIT",
    "LABEL_STATUS_OPTIONS",
    "MODEL_PREDICTIONS_PREVIEW_SIZE",
    "PAGE_SIZE_OPTIONS",
    "UploadErrorPresentation",
    "UploadReport",
    "build_dashboard_filters",
    "build_upload_error_presentation",
    "build_upload_report",
    "confusion_matrix_rows",
    "evaluation_label_row",
    "evaluation_mismatch_row",
    "explanation_evidence_row",
    "format_average_response_time",
    "format_evaluation_metric",
    "format_expected_columns",
    "format_row_issue",
    "model_prediction_row",
    "model_run_row",
    "render_csv_upload",
    "render_dashboard",
    "render_data_export",
    "render_label_explorer",
    "render_model_evaluation",
    "render_model_explanation",
    "render_model_outputs",
    "render_overview",
    "render_qa_reports",
    "render_telemetry_explorer",
    "render_telemetry_timeseries",
    "telemetry_event_row",
    "telemetry_series_chart_rows",
]
