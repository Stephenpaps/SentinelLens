"""Downloadable Markdown and JSON rendering for QA reports and trends."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from src.qa.analysis import (
    PerformanceTrendReport,
    TelemetrySummary,
)
from src.reports.models import TestRunReport


def _format_number(value: float | None, suffix: str = "") -> str:
    if value is None:
        return "N/A"
    return f"{value:.4f}{suffix}"


def _format_percent(value: float) -> str:
    return f"{value * 100:.2f}%"


def _markdown_cell(value: object, *, limit: int = 240) -> str:
    text = " ".join(str(value).split()).replace("|", "\\|")
    if len(text) > limit:
        text = text[: limit - 3] + "..."
    return text


def _status_counts_text(counts: tuple[tuple[int, int], ...]) -> str:
    if not counts:
        return "none"
    return ", ".join(f"{status}: {count}" for status, count in counts)


def _telemetry_lines(summary: TelemetrySummary) -> list[str]:
    return [
        f"- Collected requests: {summary.request_count}",
        "- Average response time: "
        + _format_number(summary.average_response_time_ms, " ms"),
        "- P95 response time: "
        + _format_number(summary.p95_response_time_ms, " ms"),
        "- Max response time: "
        + _format_number(summary.max_response_time_ms, " ms"),
        f"- Total errors: {summary.total_errors} "
        f"({_format_percent(summary.error_rate)})",
        f"- HTTP 4xx responses: {summary.client_error_count}",
        f"- HTTP 5xx responses: {summary.server_error_count}",
        f"- Status counts: {_status_counts_text(summary.status_counts)}",
        "- Methods: "
        + (
            ", ".join(
                f"{method}: {count}" for method, count in summary.method_counts
            )
            if summary.method_counts
            else "none"
        ),
    ]


def report_to_dict(report: TestRunReport) -> dict[str, object]:
    """Return a JSON-serializable deterministic dictionary for a report."""
    if not isinstance(report, TestRunReport):
        raise TypeError("report must be a TestRunReport")
    return asdict(report)


def render_report_json(report: TestRunReport) -> str:
    """Render one test-run report as deterministic pretty JSON."""
    return json.dumps(
        report_to_dict(report),
        indent=2,
        sort_keys=True,
        allow_nan=False,
    ) + "\n"


def render_report_markdown(report: TestRunReport) -> str:
    """Render one test-run report as a downloadable Markdown document."""
    if not isinstance(report, TestRunReport):
        raise TypeError("report must be a TestRunReport")
    run = report.run
    lines: list[str] = [
        "# SentinelLens QA Test Run Report",
        "",
        f"- Generated at: {report.generated_at}",
        f"- Run ID: `{run.run_id}`",
        f"- Suite: {_markdown_cell(run.suite_name)}",
        f"- Status: **{run.status}**",
        f"- Started at: {run.started_at}",
        f"- Finished at: {run.finished_at or 'not finished'}",
        f"- Base URL: {run.base_url or 'not recorded'}",
        f"- Tests: {run.passed_count} passed, {run.failed_count} failed, "
        f"{run.test_count} total",
        f"- Test duration sum: {run.total_duration_ms:.2f} ms",
    ]
    if run.notes:
        lines.append(f"- Notes: {_markdown_cell(run.notes)}")

    lines.extend(["", "## Test results", ""])
    if report.results:
        lines.extend(
            [
                "| Test | Status | Duration (ms) | Error |",
                "| --- | --- | ---: | --- |",
            ]
        )
        for result in report.results:
            lines.append(
                f"| {_markdown_cell(result.test_name)} "
                f"| {result.status} "
                f"| {result.duration_ms:.2f} "
                f"| {_markdown_cell(result.error_message or '')} |"
            )
    else:
        lines.append("No test-case results are stored for this run.")

    lines.extend(["", "## Collected telemetry summary", ""])
    lines.extend(_telemetry_lines(report.telemetry))
    lines.extend(["", "### Endpoint breakdown", ""])
    if report.telemetry.endpoints:
        lines.extend(
            [
                "| Endpoint | Requests | Avg ms | Max ms | Errors | Error rate | Statuses |",
                "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
            ]
        )
        for endpoint in report.telemetry.endpoints:
            lines.append(
                f"| {endpoint.endpoint} "
                f"| {endpoint.request_count} "
                f"| {_format_number(endpoint.average_response_time_ms)} "
                f"| {_format_number(endpoint.max_response_time_ms)} "
                f"| {endpoint.error_count} "
                f"| {_format_percent(endpoint.error_rate)} "
                f"| {_status_counts_text(endpoint.status_counts)} |"
            )
    else:
        lines.append("No collected request telemetry was associated with this run.")

    lines.extend(["", "## Baseline comparison", ""])
    comparison = report.comparison
    if comparison.baseline_run is None or comparison.baseline_telemetry is None:
        lines.append("No suitable baseline run was available for comparison.")
    else:
        baseline = comparison.baseline_run
        lines.extend(
            [
                f"- Baseline run: `{baseline.run_id}` ({baseline.status})",
                "- Average response-time delta: "
                + _format_number(comparison.response_time_delta_ms, " ms")
                + " ("
                + (
                    _format_number(comparison.response_time_pct_change, "%")
                    if comparison.response_time_pct_change is not None
                    else "N/A"
                )
                + ")",
                "- Error-rate delta: "
                + (
                    f"{comparison.error_rate_delta * 100:.2f} percentage points"
                    if comparison.error_rate_delta is not None
                    else "N/A"
                ),
                f"- Request-count delta: {comparison.request_count_delta}",
                f"- Passed-count delta: {comparison.passed_count_delta}",
                f"- Run status changed: {comparison.status_changed}",
            ]
        )

    lines.extend(["", "## Anomaly and operational findings", ""])
    if report.patterns:
        for finding in report.patterns:
            lines.append(
                f"- **[{finding.severity}] {finding.code}**: {finding.summary} "
                f"Evidence: {finding.evidence}"
            )
    else:
        lines.append(
            "No deterministic operational findings crossed configured thresholds."
        )
    lines.append("")
    return "\n".join(lines)


def render_trends_json(trends: PerformanceTrendReport) -> str:
    """Render chronological performance trends as deterministic pretty JSON."""
    if not isinstance(trends, PerformanceTrendReport):
        raise TypeError("trends must be a PerformanceTrendReport")
    return json.dumps(
        asdict(trends),
        indent=2,
        sort_keys=True,
        allow_nan=False,
    ) + "\n"


def render_trends_markdown(trends: PerformanceTrendReport) -> str:
    """Render chronological performance trends as a Markdown document."""
    if not isinstance(trends, PerformanceTrendReport):
        raise TypeError("trends must be a PerformanceTrendReport")
    lines = [
        "# SentinelLens QA Performance Trends",
        "",
        f"- Generated at: {trends.generated_at}",
        f"- Runs included: {len(trends.points)}",
        "",
    ]
    if not trends.points:
        lines.append("No QA test runs are stored yet.")
        lines.append("")
        return "\n".join(lines)
    lines.extend(
        [
            "| Run | Started | Suite | Status | Tests passed/total "
            "| Requests | Avg ms | P95 ms | Errors | Error rate |",
            "| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for point in trends.points:
        lines.append(
            f"| {_markdown_cell(point.run_id, limit=80)} "
            f"| {point.started_at} "
            f"| {_markdown_cell(point.suite_name, limit=80)} "
            f"| {point.status} "
            f"| {point.passed_count}/{point.test_count} "
            f"| {point.request_count} "
            f"| {_format_number(point.average_response_time_ms)} "
            f"| {_format_number(point.p95_response_time_ms)} "
            f"| {point.total_errors} "
            f"| {_format_percent(point.error_rate)} |"
        )
    lines.append("")
    return "\n".join(lines)


def write_report_file(text: str, output_path: str | Path) -> Path:
    """Write generated report text to ``output_path`` and return the path."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    path = Path(output_path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


__all__ = [
    "render_report_json",
    "render_report_markdown",
    "render_trends_json",
    "render_trends_markdown",
    "report_to_dict",
    "write_report_file",
]
