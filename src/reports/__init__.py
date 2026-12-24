"""QA test-run intelligence, reporting, and downloadable report rendering."""

from src.qa.analysis import (
    DEFAULT_TREND_LIMIT,
    MAX_TREND_LIMIT,
    PerformanceTrendReport,
    build_performance_trends,
)
from src.reports.explanations import (
    REPORT_EXPLANATION_SYSTEM_PROMPT,
    ReportExplanation,
    build_report_evidence_lines,
    build_report_explanation_prompt,
    generate_report_explanation,
    parse_report_explanation_response,
    report_evidence_payload,
)
from src.reports.models import TestRunReport, build_test_run_report
from src.reports.rendering import (
    render_report_json,
    render_report_markdown,
    render_trends_json,
    render_trends_markdown,
    report_to_dict,
    write_report_file,
)

__all__ = [
    "DEFAULT_TREND_LIMIT",
    "MAX_TREND_LIMIT",
    "PerformanceTrendReport",
    "REPORT_EXPLANATION_SYSTEM_PROMPT",
    "ReportExplanation",
    "TestRunReport",
    "build_performance_trends",
    "build_report_evidence_lines",
    "build_report_explanation_prompt",
    "build_test_run_report",
    "generate_report_explanation",
    "parse_report_explanation_response",
    "render_report_json",
    "render_report_markdown",
    "render_trends_json",
    "render_trends_markdown",
    "report_evidence_payload",
    "report_to_dict",
    "write_report_file",
]
