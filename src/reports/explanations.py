"""Evidence-grounded local Ollama explanations for QA test-run reports.

The generated text is unverified and never changes test results, telemetry, or
model outputs. Prompts contain only deterministic report evidence: run/test
outcomes, aggregate and endpoint request metrics, baseline deltas, and
deterministic findings. Raw test error messages, credentials, cookies,
tokens, request paths, and evaluation labels are excluded.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from src.data.storage import TelemetryDatabase
from src.llm.client import OllamaClient, OllamaResponseError
from src.llm.prompts import EXPLANATION_RESPONSE_SCHEMA
from src.qa.analysis import TelemetrySummary
from src.reports.models import TestRunReport, build_test_run_report

REPORT_EXPLANATION_SYSTEM_PROMPT = """\
You are a local QA report explanation assistant for SentinelLens, a synthetic \
telemetry monitoring project. You explain only the supplied deterministic \
test-run report evidence. You do not perform anomaly detection or modify any \
results.

Rules:
- Use only the exact metrics, test outcomes, comparison deltas, and findings \
in the supplied evidence.
- Do not invent tests, events, measurements, scores, labels, or causes.
- Do not claim a hypothesis is a confirmed defect or root cause.
- Distinguish observed report facts from possible hypotheses.
- Phrase recommendations as checks for a human reviewer.
- The data is synthetic; state uncertainty where evidence is limited.
- Return JSON only with the keys: summary (string), hypotheses (array of \
strings), recommendations (array of strings).
"""


@dataclass(frozen=True, slots=True)
class ReportExplanation:
    """Unverified generated explanation for one deterministic QA report."""

    run_id: str
    model: str
    summary: str
    hypotheses: tuple[str, ...]
    recommendations: tuple[str, ...]
    evidence_lines: tuple[str, ...]

    def __post_init__(self) -> None:
        for name, value in (
            ("run_id", self.run_id),
            ("model", self.model),
            ("summary", self.summary),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")
        for name, items in (
            ("hypotheses", self.hypotheses),
            ("recommendations", self.recommendations),
            ("evidence_lines", self.evidence_lines),
        ):
            if not isinstance(items, tuple):
                raise TypeError(f"{name} must be a tuple of strings")
            for index, item in enumerate(items):
                if not isinstance(item, str) or not item.strip():
                    raise ValueError(
                        f"{name}[{index}] must be a non-empty string"
                    )


def _telemetry_payload(summary: TelemetrySummary) -> dict[str, object]:
    return {
        "request_count": summary.request_count,
        "average_response_time_ms": summary.average_response_time_ms,
        "p95_response_time_ms": summary.p95_response_time_ms,
        "max_response_time_ms": summary.max_response_time_ms,
        "total_errors": summary.total_errors,
        "error_rate": summary.error_rate,
        "client_error_count": summary.client_error_count,
        "server_error_count": summary.server_error_count,
        "status_counts": [
            {"status": status, "count": count}
            for status, count in summary.status_counts
        ],
        "method_counts": [
            {"method": method, "count": count}
            for method, count in summary.method_counts
        ],
        "endpoints": [
            {
                "endpoint": endpoint.endpoint,
                "request_count": endpoint.request_count,
                "average_response_time_ms": endpoint.average_response_time_ms,
                "max_response_time_ms": endpoint.max_response_time_ms,
                "error_count": endpoint.error_count,
                "error_rate": endpoint.error_rate,
            }
            for endpoint in summary.endpoints
        ],
    }


def report_evidence_payload(report: TestRunReport) -> dict[str, object]:
    """Return the exact deterministic evidence supplied to the local LLM."""
    if not isinstance(report, TestRunReport):
        raise TypeError("report must be a TestRunReport")
    run = report.run
    comparison = report.comparison
    baseline_payload: dict[str, object] | None = None
    if (
        comparison.baseline_run is not None
        and comparison.baseline_telemetry is not None
    ):
        baseline_payload = {
            "baseline_run_id": comparison.baseline_run.run_id,
            "baseline_status": comparison.baseline_run.status,
            "response_time_delta_ms": comparison.response_time_delta_ms,
            "response_time_pct_change": comparison.response_time_pct_change,
            "error_rate_delta": comparison.error_rate_delta,
            "request_count_delta": comparison.request_count_delta,
            "passed_count_delta": comparison.passed_count_delta,
            "status_changed": comparison.status_changed,
            "baseline_telemetry": _telemetry_payload(
                comparison.baseline_telemetry
            ),
        }
    return {
        "test_run": {
            "run_id": run.run_id,
            "suite_name": run.suite_name,
            "status": run.status,
            "started_at": run.started_at,
            "finished_at": run.finished_at,
            "test_count": run.test_count,
            "passed_count": run.passed_count,
            "failed_count": run.failed_count,
            "total_duration_ms": run.total_duration_ms,
        },
        "test_results": [
            {
                "test_name": result.test_name,
                "status": result.status,
                "duration_ms": result.duration_ms,
            }
            for result in report.results
        ],
        "collected_telemetry": _telemetry_payload(report.telemetry),
        "baseline_comparison": baseline_payload,
        "operational_findings": [
            {
                "code": finding.code,
                "severity": finding.severity,
                "summary": finding.summary,
                "evidence": finding.evidence,
            }
            for finding in report.patterns
        ],
        "evidence_boundaries": [
            "Deterministic report metrics and findings were computed locally by SentinelLens.",
            "No evaluation labels are included.",
            "No new anomaly detection is performed by this explanation step.",
            "Generated explanation text is unverified.",
        ],
    }


def build_report_evidence_lines(report: TestRunReport) -> tuple[str, ...]:
    """Return compact human-readable grounding lines for one report."""
    run = report.run
    telemetry = report.telemetry
    lines = [
        f"run_id={run.run_id}",
        f"suite_name={run.suite_name}",
        f"run_status={run.status}",
        f"tests_passed={run.passed_count}",
        f"tests_failed={run.failed_count}",
        f"tests_total={run.test_count}",
        f"collected_requests={telemetry.request_count}",
        f"average_response_time_ms={telemetry.average_response_time_ms}",
        f"p95_response_time_ms={telemetry.p95_response_time_ms}",
        f"max_response_time_ms={telemetry.max_response_time_ms}",
        f"total_errors={telemetry.total_errors}",
        f"error_rate={telemetry.error_rate}",
        f"client_error_count={telemetry.client_error_count}",
        f"server_error_count={telemetry.server_error_count}",
    ]
    baseline = report.comparison.baseline_run
    if baseline is not None:
        lines.append(f"baseline_run_id={baseline.run_id}")
        lines.append(
            f"baseline_response_time_delta_ms="
            f"{report.comparison.response_time_delta_ms}"
        )
        lines.append(
            f"baseline_error_rate_delta={report.comparison.error_rate_delta}"
        )
        lines.append(
            f"baseline_request_count_delta="
            f"{report.comparison.request_count_delta}"
        )
    else:
        lines.append("baseline_run_id=none")
    for finding in report.patterns:
        lines.append(
            f"finding={finding.severity}:{finding.code}:"
            f"{finding.summary} evidence={finding.evidence}"
        )
    return tuple(lines)


def build_report_explanation_prompt(report: TestRunReport) -> str:
    """Build a deterministic grounded prompt for the local Ollama model."""
    payload = report_evidence_payload(report)
    evidence_json = json.dumps(
        payload,
        indent=2,
        sort_keys=True,
        allow_nan=False,
    )
    return (
        "Explain the deterministic QA test-run report evidence below.\n\n"
        "Important boundaries:\n"
        "1. Treat every metric, outcome, comparison, and finding as fixed data.\n"
        "2. Do not invent anomalies, tests, measurements, or causes.\n"
        "3. Separate observed findings from possible hypotheses.\n"
        "4. State recommendations as checks for a human reviewer.\n"
        "5. The explanation is unverified and must not claim a confirmed root cause.\n"
        "6. Return only JSON with the keys summary, hypotheses, and "
        "recommendations.\n\n"
        "REPORT EVIDENCE (JSON):\n"
        f"{evidence_json}\n"
    )


def parse_report_explanation_response(
    content: str,
    *,
    run_id: str,
    model: str,
    evidence_lines: tuple[str, ...],
) -> ReportExplanation:
    """Strictly parse the local model's structured report explanation JSON."""
    if not isinstance(content, str) or not content.strip():
        raise OllamaResponseError(
            "Ollama returned an empty report explanation response"
        )
    try:
        decoded = json.loads(content)
    except json.JSONDecodeError as exc:
        raise OllamaResponseError(
            f"Ollama report explanation was not valid JSON: {exc.msg}"
        ) from exc
    if not isinstance(decoded, dict):
        raise OllamaResponseError(
            "Ollama report explanation JSON must be an object"
        )
    expected_keys = {"summary", "hypotheses", "recommendations"}
    actual_keys = set(decoded)
    if actual_keys != expected_keys:
        missing = sorted(expected_keys - actual_keys)
        unexpected = sorted(actual_keys - expected_keys)
        details: list[str] = []
        if missing:
            details.append("missing keys: " + ", ".join(missing))
        if unexpected:
            details.append("unexpected keys: " + ", ".join(unexpected))
        raise OllamaResponseError(
            "Ollama report explanation JSON has invalid keys ("
            + "; ".join(details)
            + ")"
        )
    summary = decoded["summary"]
    if not isinstance(summary, str) or not summary.strip():
        raise OllamaResponseError(
            "Ollama report explanation summary must be a non-empty string"
        )

    def _string_list(key: str) -> tuple[str, ...]:
        raw_items = decoded[key]
        if not isinstance(raw_items, list):
            raise OllamaResponseError(
                f"Ollama report explanation {key} must be a list of strings"
            )
        items: list[str] = []
        for index, item in enumerate(raw_items):
            if not isinstance(item, str) or not item.strip():
                raise OllamaResponseError(
                    f"Ollama report explanation {key}[{index}] must be a "
                    "non-empty string"
                )
            items.append(item.strip())
        return tuple(items)

    return ReportExplanation(
        run_id=run_id,
        model=model,
        summary=summary.strip(),
        hypotheses=_string_list("hypotheses"),
        recommendations=_string_list("recommendations"),
        evidence_lines=evidence_lines,
    )


def generate_report_explanation(
    database: TelemetryDatabase,
    run_id: str,
    *,
    baseline_run_id: str | None = None,
    client: OllamaClient | None = None,
) -> ReportExplanation:
    """Generate an unverified grounded explanation for one stored QA run.

    Read-only: stored test results, telemetry, and findings are not modified.
    Ollama unavailable/timeout/HTTP/response errors propagate as
    :class:`OllamaError` subclasses for graceful caller handling.
    """
    if client is not None and not isinstance(client, OllamaClient):
        raise TypeError("client must be an OllamaClient or None")
    active_client = client if client is not None else OllamaClient()
    report = build_test_run_report(
        database,
        run_id,
        baseline_run_id=baseline_run_id,
    )
    evidence_lines = build_report_evidence_lines(report)
    prompt = build_report_explanation_prompt(report)
    content = active_client.generate(
        prompt,
        system_prompt=REPORT_EXPLANATION_SYSTEM_PROMPT,
        response_format=EXPLANATION_RESPONSE_SCHEMA,
    )
    return parse_report_explanation_response(
        content,
        run_id=report.run.run_id,
        model=active_client.model,
        evidence_lines=evidence_lines,
    )


__all__ = [
    "REPORT_EXPLANATION_SYSTEM_PROMPT",
    "ReportExplanation",
    "build_report_evidence_lines",
    "build_report_explanation_prompt",
    "generate_report_explanation",
    "parse_report_explanation_response",
    "report_evidence_payload",
]
