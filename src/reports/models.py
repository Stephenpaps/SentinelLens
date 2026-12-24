"""Structured QA test-run report models and SQLite report builder."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from src.data.storage import TelemetryDatabase, TestResult, TestRun
from src.qa.analysis import (
    OperationalPatternFinding,
    TelemetrySummary,
    TestRunComparison,
    compare_test_runs,
    detect_operational_patterns,
    summarize_run_telemetry,
)


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


@dataclass(frozen=True, slots=True)
class TestRunReport:
    """Complete deterministic QA intelligence report for one test run."""

    __test__ = False

    run: TestRun
    results: tuple[TestResult, ...]
    telemetry: TelemetrySummary
    comparison: TestRunComparison
    patterns: tuple[OperationalPatternFinding, ...]
    generated_at: str

    def __post_init__(self) -> None:
        if not isinstance(self.run, TestRun):
            raise TypeError("run must be a TestRun")
        if not isinstance(self.results, tuple):
            raise TypeError("results must be a tuple of TestResult")
        for index, result in enumerate(self.results):
            if not isinstance(result, TestResult):
                raise TypeError(
                    f"results[{index}] must be a TestResult"
                )
        if not isinstance(self.telemetry, TelemetrySummary):
            raise TypeError("telemetry must be a TelemetrySummary")
        if not isinstance(self.comparison, TestRunComparison):
            raise TypeError("comparison must be a TestRunComparison")
        if not isinstance(self.patterns, tuple):
            raise TypeError(
                "patterns must be a tuple of OperationalPatternFinding"
            )
        for index, pattern in enumerate(self.patterns):
            if not isinstance(pattern, OperationalPatternFinding):
                raise TypeError(
                    f"patterns[{index}] must be an OperationalPatternFinding"
                )
        if not isinstance(self.generated_at, str) or not self.generated_at.strip():
            raise ValueError("generated_at must be a non-empty UTC timestamp")


def build_test_run_report(
    database: TelemetryDatabase,
    run_id: str,
    *,
    baseline_run_id: str | None = None,
) -> TestRunReport:
    """Build one read-only test-run report from stored QA and telemetry data."""
    if not isinstance(database, TelemetryDatabase):
        raise TypeError("database must be a TelemetryDatabase")
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("run_id must be a non-empty string")
    normalized_run_id = run_id.strip()
    run = database.get_test_run(normalized_run_id)
    if run is None:
        raise ValueError(f"test run {normalized_run_id!r} does not exist")
    results = tuple(database.fetch_test_results(normalized_run_id))
    telemetry = summarize_run_telemetry(database, normalized_run_id)
    comparison = compare_test_runs(
        database,
        normalized_run_id,
        baseline_run_id=baseline_run_id,
    )
    patterns = detect_operational_patterns(comparison)
    return TestRunReport(
        run=run,
        results=results,
        telemetry=telemetry,
        comparison=comparison,
        patterns=patterns,
        generated_at=_utc_now_iso(),
    )


__all__ = [
    "TestRunReport",
    "build_test_run_report",
]
