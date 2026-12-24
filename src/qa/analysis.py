"""Test-run telemetry summaries, comparisons, trends, and pattern findings.

All functions read only stored QA test runs/results and privacy-safe collected
request telemetry. Evaluation labels and model predictions are not queried.
Every threshold used for operational pattern findings is explicit and
deterministic so reports can show the exact evidence behind each finding.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone

from src.data.storage import (
    CollectedTelemetryEvent,
    TelemetryDatabase,
    TestResult,
    TestRun,
)

ELEVATED_ERROR_RATE_THRESHOLD = 0.20
ERROR_RATE_REGRESSION_THRESHOLD = 0.10
RESPONSE_TIME_REGRESSION_FACTOR = 1.50
RESPONSE_TIME_IMPROVEMENT_FACTOR = 0.67
MIN_RESPONSE_TIME_CHANGE_MS = 5.0
REQUEST_VOLUME_INCREASE_FACTOR = 2.0
MIN_BASELINE_REQUESTS_FOR_VOLUME = 5
DEFAULT_TREND_LIMIT = 50
MAX_TREND_LIMIT = 200


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _validate_non_empty_text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value.strip()


def _percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, math.ceil(percentile * len(ordered)) - 1)
    return round(ordered[index], 4)


@dataclass(frozen=True, slots=True)
class EndpointTelemetrySummary:
    """Aggregated collected request telemetry for one fixed route label."""

    endpoint: str
    request_count: int
    average_response_time_ms: float | None
    max_response_time_ms: float | None
    error_count: int
    error_rate: float
    status_counts: tuple[tuple[int, int], ...]

    def __post_init__(self) -> None:
        _validate_non_empty_text(self.endpoint, "endpoint")
        if self.request_count < 0:
            raise ValueError("request_count must be non-negative")
        if self.error_count < 0 or self.error_count > self.request_count:
            raise ValueError("error_count must be between 0 and request_count")
        if not 0.0 <= self.error_rate <= 1.0:
            raise ValueError("error_rate must be between 0 and 1")


@dataclass(frozen=True, slots=True)
class TelemetrySummary:
    """Aggregated collected telemetry for one QA test run."""

    request_count: int
    average_response_time_ms: float | None
    p95_response_time_ms: float | None
    max_response_time_ms: float | None
    total_errors: int
    error_rate: float
    client_error_count: int
    server_error_count: int
    status_counts: tuple[tuple[int, int], ...]
    method_counts: tuple[tuple[str, int], ...]
    endpoints: tuple[EndpointTelemetrySummary, ...]

    def __post_init__(self) -> None:
        if self.request_count < 0:
            raise ValueError("request_count must be non-negative")
        if self.total_errors < 0 or self.total_errors > self.request_count:
            raise ValueError("total_errors must be between 0 and request_count")
        if self.client_error_count < 0 or self.server_error_count < 0:
            raise ValueError("error counts must be non-negative")
        if self.client_error_count + self.server_error_count > self.request_count:
            raise ValueError("error counts cannot exceed request_count")
        if not 0.0 <= self.error_rate <= 1.0:
            raise ValueError("error_rate must be between 0 and 1")


def _summarize_events(events: tuple[CollectedTelemetryEvent, ...]) -> TelemetrySummary:
    count = len(events)
    if count == 0:
        return TelemetrySummary(
            request_count=0,
            average_response_time_ms=None,
            p95_response_time_ms=None,
            max_response_time_ms=None,
            total_errors=0,
            error_rate=0.0,
            client_error_count=0,
            server_error_count=0,
            status_counts=(),
            method_counts=(),
            endpoints=(),
        )
    durations = [event.response_time_ms for event in events]
    total_errors = sum(event.error_count for event in events)
    client_errors = sum(1 for event in events if 400 <= event.response_status < 500)
    server_errors = sum(1 for event in events if 500 <= event.response_status < 600)
    status_counts = Counter(event.response_status for event in events)
    method_counts = Counter(event.http_method for event in events)
    by_endpoint: dict[str, list[CollectedTelemetryEvent]] = defaultdict(list)
    for event in events:
        by_endpoint[event.endpoint].append(event)
    endpoint_summaries: list[EndpointTelemetrySummary] = []
    for endpoint in sorted(by_endpoint):
        group = by_endpoint[endpoint]
        group_durations = [event.response_time_ms for event in group]
        group_errors = sum(event.error_count for event in group)
        endpoint_status_counts = Counter(
            event.response_status for event in group
        )
        endpoint_summaries.append(
            EndpointTelemetrySummary(
                endpoint=endpoint,
                request_count=len(group),
                average_response_time_ms=round(
                    sum(group_durations) / len(group), 4
                ),
                max_response_time_ms=round(max(group_durations), 4),
                error_count=group_errors,
                error_rate=round(group_errors / len(group), 6),
                status_counts=tuple(sorted(endpoint_status_counts.items())),
            )
        )
    return TelemetrySummary(
        request_count=count,
        average_response_time_ms=round(sum(durations) / count, 4),
        p95_response_time_ms=_percentile(durations, 0.95),
        max_response_time_ms=round(max(durations), 4),
        total_errors=total_errors,
        error_rate=round(total_errors / count, 6),
        client_error_count=client_errors,
        server_error_count=server_errors,
        status_counts=tuple(sorted(status_counts.items())),
        method_counts=tuple(sorted(method_counts.items())),
        endpoints=tuple(endpoint_summaries),
    )


def summarize_run_telemetry(
    database: TelemetryDatabase, run_id: str
) -> TelemetrySummary:
    """Summarize collected request telemetry exactly associated with a run."""
    if not isinstance(database, TelemetryDatabase):
        raise TypeError("database must be a TelemetryDatabase")
    validated_run_id = _validate_non_empty_text(run_id, "run_id")
    if database.get_test_run(validated_run_id) is None:
        raise ValueError(f"test run {validated_run_id!r} does not exist")
    events = tuple(
        database.fetch_collected_events(test_run_id=validated_run_id)
    )
    return _summarize_events(events)


@dataclass(frozen=True, slots=True)
class TestRunComparison:
    """Candidate run compared with an explicit or default passed baseline run."""

    __test__ = False

    candidate_run: TestRun
    baseline_run: TestRun | None
    candidate_telemetry: TelemetrySummary
    baseline_telemetry: TelemetrySummary | None
    response_time_delta_ms: float | None
    response_time_pct_change: float | None
    error_rate_delta: float | None
    request_count_delta: int | None
    passed_count_delta: int | None
    status_changed: bool | None


def compare_test_runs(
    database: TelemetryDatabase,
    candidate_run_id: str,
    baseline_run_id: str | None = None,
) -> TestRunComparison:
    """Compare candidate run telemetry to a baseline (default: prior passed).

    When ``baseline_run_id`` is omitted, the newest passed run other than the
    candidate and started no later than the candidate is used as the baseline.
    If no such run exists, baseline fields and deltas are ``None``.
    """
    if not isinstance(database, TelemetryDatabase):
        raise TypeError("database must be a TelemetryDatabase")
    candidate_id = _validate_non_empty_text(candidate_run_id, "candidate_run_id")
    candidate_run = database.get_test_run(candidate_id)
    if candidate_run is None:
        raise ValueError(f"test run {candidate_id!r} does not exist")
    candidate_summary = summarize_run_telemetry(database, candidate_id)

    baseline_run: TestRun | None
    if baseline_run_id is not None:
        baseline_id = _validate_non_empty_text(baseline_run_id, "baseline_run_id")
        if baseline_id == candidate_id:
            raise ValueError("baseline_run_id must differ from candidate_run_id")
        baseline_run = database.get_test_run(baseline_id)
        if baseline_run is None:
            raise ValueError(f"test run {baseline_id!r} does not exist")
    else:
        baseline_run = next(
            (
                run
                for run in database.fetch_test_runs(limit=MAX_TREND_LIMIT)
                if run.run_id != candidate_id
                and run.status == "passed"
                and run.started_at <= candidate_run.started_at
            ),
            None,
        )

    if baseline_run is None:
        return TestRunComparison(
            candidate_run=candidate_run,
            baseline_run=None,
            candidate_telemetry=candidate_summary,
            baseline_telemetry=None,
            response_time_delta_ms=None,
            response_time_pct_change=None,
            error_rate_delta=None,
            request_count_delta=None,
            passed_count_delta=None,
            status_changed=None,
        )

    baseline_summary = summarize_run_telemetry(database, baseline_run.run_id)
    response_delta: float | None = None
    response_pct: float | None = None
    if (
        candidate_summary.average_response_time_ms is not None
        and baseline_summary.average_response_time_ms is not None
    ):
        response_delta = round(
            candidate_summary.average_response_time_ms
            - baseline_summary.average_response_time_ms,
            4,
        )
        if baseline_summary.average_response_time_ms > 0.0:
            response_pct = round(
                (response_delta / baseline_summary.average_response_time_ms)
                * 100.0,
                4,
            )
    error_delta = round(
        candidate_summary.error_rate - baseline_summary.error_rate, 6
    )
    return TestRunComparison(
        candidate_run=candidate_run,
        baseline_run=baseline_run,
        candidate_telemetry=candidate_summary,
        baseline_telemetry=baseline_summary,
        response_time_delta_ms=response_delta,
        response_time_pct_change=response_pct,
        error_rate_delta=error_delta,
        request_count_delta=(
            candidate_summary.request_count - baseline_summary.request_count
        ),
        passed_count_delta=(
            candidate_run.passed_count - baseline_run.passed_count
        ),
        status_changed=candidate_run.status != baseline_run.status,
    )


@dataclass(frozen=True, slots=True)
class OperationalPatternFinding:
    """One evidence-backed operational or performance pattern finding."""

    code: str
    severity: str
    summary: str
    evidence: str

    def __post_init__(self) -> None:
        _validate_non_empty_text(self.code, "code")
        if self.severity not in {"info", "warning", "high"}:
            raise ValueError("severity must be info, warning, or high")
        _validate_non_empty_text(self.summary, "summary")
        _validate_non_empty_text(self.evidence, "evidence")


def detect_operational_patterns(
    comparison: TestRunComparison,
) -> tuple[OperationalPatternFinding, ...]:
    """Return deterministic unusual performance/operational patterns.

    Thresholds are module constants: error rates at or above 20%, a response
    time regression of at least 50% and 5 ms, a baseline error-rate increase
    of at least 10 percentage points, request volume at least double a baseline
    with at least 5 baseline requests, and HTTP 5xx/4xx or failed-test events.
    """
    if not isinstance(comparison, TestRunComparison):
        raise TypeError("comparison must be a TestRunComparison")
    run = comparison.candidate_run
    telemetry = comparison.candidate_telemetry
    baseline = comparison.baseline_telemetry
    findings: list[OperationalPatternFinding] = []

    if telemetry.request_count == 0:
        findings.append(
            OperationalPatternFinding(
                code="missing_telemetry",
                severity="warning",
                summary="No collected request telemetry was associated with this run.",
                evidence=(
                    f"test_run_id={run.run_id}; collected_request_count=0"
                ),
            )
        )
    if run.failed_count > 0:
        findings.append(
            OperationalPatternFinding(
                code="failed_tests",
                severity="high",
                summary=(
                    f"{run.failed_count} of {run.test_count} test case(s) "
                    "failed."
                ),
                evidence=(
                    f"suite={run.suite_name}; passed={run.passed_count}; "
                    f"failed={run.failed_count}; total={run.test_count}"
                ),
            )
        )
    if run.status == "error":
        findings.append(
            OperationalPatternFinding(
                code="run_error",
                severity="high",
                summary="QA test run ended in an infrastructure error state.",
                evidence=(
                    f"test_run_id={run.run_id}; status={run.status}; "
                    f"test_count={run.test_count}"
                ),
            )
        )
    if telemetry.server_error_count > 0:
        findings.append(
            OperationalPatternFinding(
                code="server_errors",
                severity="high",
                summary=(
                    f"{telemetry.server_error_count} collected request(s) "
                    "returned HTTP 5xx responses."
                ),
                evidence=(
                    f"server_error_count={telemetry.server_error_count}; "
                    f"request_count={telemetry.request_count}; "
                    f"status_counts={telemetry.status_counts}"
                ),
            )
        )
    if telemetry.client_error_count > 0:
        findings.append(
            OperationalPatternFinding(
                code="client_errors",
                severity="warning",
                summary=(
                    f"{telemetry.client_error_count} collected request(s) "
                    "returned HTTP 4xx responses."
                ),
                evidence=(
                    f"client_error_count={telemetry.client_error_count}; "
                    f"request_count={telemetry.request_count}; "
                    f"status_counts={telemetry.status_counts}"
                ),
            )
        )
    if telemetry.request_count > 0 and (
        telemetry.error_rate >= ELEVATED_ERROR_RATE_THRESHOLD
    ):
        findings.append(
            OperationalPatternFinding(
                code="elevated_error_rate",
                severity="high",
                summary=(
                    f"Request error rate is {telemetry.error_rate * 100:.1f}% "
                    f"(threshold {ELEVATED_ERROR_RATE_THRESHOLD * 100:.0f}%)."
                ),
                evidence=(
                    f"total_errors={telemetry.total_errors}; "
                    f"request_count={telemetry.request_count}; "
                    f"error_rate={telemetry.error_rate}"
                ),
            )
        )
    if baseline is not None and baseline.request_count > 0 and telemetry.request_count > 0:
        if (
            comparison.response_time_delta_ms is not None
            and baseline.average_response_time_ms is not None
            and telemetry.average_response_time_ms is not None
        ):
            if (
                telemetry.average_response_time_ms
                > baseline.average_response_time_ms
                * RESPONSE_TIME_REGRESSION_FACTOR
                and comparison.response_time_delta_ms
                >= MIN_RESPONSE_TIME_CHANGE_MS
            ):
                findings.append(
                    OperationalPatternFinding(
                        code="response_time_regression",
                        severity="warning",
                        summary=(
                            "Average response time regressed relative to the "
                            "baseline run."
                        ),
                        evidence=(
                            f"candidate_avg_ms="
                            f"{telemetry.average_response_time_ms}; "
                            f"baseline_avg_ms="
                            f"{baseline.average_response_time_ms}; "
                            f"delta_ms={comparison.response_time_delta_ms}; "
                            f"pct_change="
                            f"{comparison.response_time_pct_change}"
                        ),
                    )
                )
            elif (
                telemetry.average_response_time_ms
                < baseline.average_response_time_ms
                * RESPONSE_TIME_IMPROVEMENT_FACTOR
                and comparison.response_time_delta_ms
                <= -MIN_RESPONSE_TIME_CHANGE_MS
            ):
                findings.append(
                    OperationalPatternFinding(
                        code="response_time_improvement",
                        severity="info",
                        summary=(
                            "Average response time improved relative to the "
                            "baseline run."
                        ),
                        evidence=(
                            f"candidate_avg_ms="
                            f"{telemetry.average_response_time_ms}; "
                            f"baseline_avg_ms="
                            f"{baseline.average_response_time_ms}; "
                            f"delta_ms={comparison.response_time_delta_ms}; "
                            f"pct_change="
                            f"{comparison.response_time_pct_change}"
                        ),
                    )
                )
        if (
            comparison.error_rate_delta is not None
            and comparison.error_rate_delta
            >= ERROR_RATE_REGRESSION_THRESHOLD
        ):
            findings.append(
                OperationalPatternFinding(
                    code="error_rate_regression",
                    severity="warning",
                    summary=(
                        "Request error rate increased by at least "
                        f"{ERROR_RATE_REGRESSION_THRESHOLD * 100:.0f} "
                        "percentage points relative to the baseline run."
                    ),
                    evidence=(
                        f"candidate_error_rate={telemetry.error_rate}; "
                        f"baseline_error_rate={baseline.error_rate}; "
                        f"delta={comparison.error_rate_delta}"
                    ),
                )
            )
        if (
            baseline.request_count >= MIN_BASELINE_REQUESTS_FOR_VOLUME
            and telemetry.request_count
            >= baseline.request_count * REQUEST_VOLUME_INCREASE_FACTOR
        ):
            findings.append(
                OperationalPatternFinding(
                    code="request_volume_increase",
                    severity="info",
                    summary=(
                        "Collected request volume was at least double the "
                        "baseline run."
                    ),
                    evidence=(
                        f"candidate_request_count={telemetry.request_count}; "
                        f"baseline_request_count={baseline.request_count}; "
                        f"delta={comparison.request_count_delta}"
                    ),
                )
            )
    if comparison.status_changed:
        findings.append(
            OperationalPatternFinding(
                code="run_status_changed",
                severity="warning",
                summary=(
                    f"Run status changed from {comparison.baseline_run.status} "
                    f"to {run.status}."
                ),
                evidence=(
                    f"baseline_run_id={comparison.baseline_run.run_id}; "
                    f"candidate_run_id={run.run_id}"
                ),
            )
        )
    return tuple(findings)


@dataclass(frozen=True, slots=True)
class PerformanceTrendPoint:
    """One chronological test-run data point for performance trends."""

    run_id: str
    started_at: str
    suite_name: str
    status: str
    test_count: int
    passed_count: int
    failed_count: int
    request_count: int
    average_response_time_ms: float | None
    p95_response_time_ms: float | None
    error_rate: float
    total_errors: int


@dataclass(frozen=True, slots=True)
class PerformanceTrendReport:
    """Chronological test-run trend points and generation timestamp."""

    points: tuple[PerformanceTrendPoint, ...]
    generated_at: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.points, tuple):
            raise TypeError("points must be a tuple")
        for index, point in enumerate(self.points):
            if not isinstance(point, PerformanceTrendPoint):
                raise TypeError(
                    f"points[{index}] must be a PerformanceTrendPoint"
                )
        if not self.generated_at:
            object.__setattr__(self, "generated_at", _utc_now_iso())


def build_performance_trends(
    database: TelemetryDatabase,
    *,
    limit: int = DEFAULT_TREND_LIMIT,
) -> PerformanceTrendReport:
    """Build chronological trend points for up to ``limit`` recent runs."""
    if not isinstance(database, TelemetryDatabase):
        raise TypeError("database must be a TelemetryDatabase")
    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1 <= limit <= MAX_TREND_LIMIT
    ):
        raise ValueError(
            f"limit must be an integer between 1 and {MAX_TREND_LIMIT}"
        )
    runs = list(
        reversed(database.fetch_test_runs(limit=limit, offset=0))
    )
    points = []
    for run in runs:
        summary = summarize_run_telemetry(database, run.run_id)
        points.append(
            PerformanceTrendPoint(
                run_id=run.run_id,
                started_at=run.started_at,
                suite_name=run.suite_name,
                status=run.status,
                test_count=run.test_count,
                passed_count=run.passed_count,
                failed_count=run.failed_count,
                request_count=summary.request_count,
                average_response_time_ms=summary.average_response_time_ms,
                p95_response_time_ms=summary.p95_response_time_ms,
                error_rate=summary.error_rate,
                total_errors=summary.total_errors,
            )
        )
    return PerformanceTrendReport(points=tuple(points))


def run_test_results(
    database: TelemetryDatabase, run_id: str
) -> tuple[TestResult, ...]:
    """Return stored test-case results for one run."""
    if not isinstance(database, TelemetryDatabase):
        raise TypeError("database must be a TelemetryDatabase")
    validated_run_id = _validate_non_empty_text(run_id, "run_id")
    if database.get_test_run(validated_run_id) is None:
        raise ValueError(f"test run {validated_run_id!r} does not exist")
    return tuple(database.fetch_test_results(validated_run_id))


__all__ = [
    "DEFAULT_TREND_LIMIT",
    "ELEVATED_ERROR_RATE_THRESHOLD",
    "ERROR_RATE_REGRESSION_THRESHOLD",
    "EndpointTelemetrySummary",
    "MAX_TREND_LIMIT",
    "MIN_BASELINE_REQUESTS_FOR_VOLUME",
    "MIN_RESPONSE_TIME_CHANGE_MS",
    "OperationalPatternFinding",
    "PerformanceTrendPoint",
    "PerformanceTrendReport",
    "REQUEST_VOLUME_INCREASE_FACTOR",
    "RESPONSE_TIME_IMPROVEMENT_FACTOR",
    "RESPONSE_TIME_REGRESSION_FACTOR",
    "TelemetrySummary",
    "TestRunComparison",
    "build_performance_trends",
    "compare_test_runs",
    "detect_operational_patterns",
    "summarize_run_telemetry",
    "run_test_results",
]
