"""Streamlit dashboard UI for SentinelLens.

This module is the only dashboard layer that imports Streamlit. Database reads
go through the typed query helpers in :mod:`src.dashboard.queries`, and CSV
uploads go through the existing in-memory stream import adapter.

Evaluation labels are shown only as separate evaluation metrics and upload
issues; they are never mixed into telemetry rows or treated as model features.
"""

from __future__ import annotations

import csv
import io
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import streamlit as st

from src.dashboard.queries import (
    Pagination,
    TelemetryFilters,
    build_telemetry_filters,
    get_overview,
    query_telemetry_events,
)
from src.data.generate import (
    LABEL_COLUMNS,
    TELEMETRY_COLUMNS,
    TelemetryEvent,
)
from src.data.importer import ImportSummary, import_csv_streams
from src.data.ingestion import CsvImportError, CsvSchemaError, RowIssue
from src.data.storage import TelemetryDatabase, TelemetryOverview

ERROR_FILTER_OPTIONS = ("All events", "With errors", "Without errors")
_ERROR_FILTER_VALUES: dict[str, bool | None] = {
    "All events": None,
    "With errors": True,
    "Without errors": False,
}
PAGE_SIZE_OPTIONS = (10, 25, 50, 100)
DEFAULT_PAGE_SIZE_INDEX = 2
ISSUES_PREVIEW_LIMIT = 20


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


def render_telemetry_explorer(database: TelemetryDatabase) -> None:
    """Render filters, pagination, and the telemetry-only event table."""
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
    render_csv_upload(database)


__all__ = [
    "DEFAULT_PAGE_SIZE_INDEX",
    "ERROR_FILTER_OPTIONS",
    "ISSUES_PREVIEW_LIMIT",
    "PAGE_SIZE_OPTIONS",
    "UploadErrorPresentation",
    "UploadReport",
    "build_dashboard_filters",
    "build_upload_error_presentation",
    "build_upload_report",
    "format_average_response_time",
    "format_expected_columns",
    "format_row_issue",
    "render_csv_upload",
    "render_dashboard",
    "render_overview",
    "render_telemetry_explorer",
    "telemetry_event_row",
]
