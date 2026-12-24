"""Tests for Milestone 8 Playwright QA integration and run analysis."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import FrozenInstanceError
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.dashboard.queries import (
    Pagination,
    get_performance_trends,
    get_test_run_report,
    query_test_runs,
)
from src.data.storage import (
    CollectedTelemetryEvent,
    TelemetryDatabase,
    TestResult,
)
from src.demo_app.instrumentation import ALLOWED_METHODS, ALLOWED_ROUTE_LABELS
from src.qa import (
    BROWSER_PATH_ENV,
    ELEVATED_ERROR_RATE_THRESHOLD,
    REQUEST_VOLUME_INCREASE_FACTOR,
    RESPONSE_TIME_IMPROVEMENT_FACTOR,
    RESPONSE_TIME_REGRESSION_FACTOR,
    PlaywrightBrowserUnavailableError,
    PlaywrightCase,
    PlaywrightIntegrationError,
    build_performance_trends,
    compare_test_runs,
    default_demo_test_cases,
    detect_operational_patterns,
    resolve_browser_executable,
    run_playwright_suite,
    summarize_run_telemetry,
    run_test_results,
)
from src.qa import __main__ as qa_cli
from src.qa import playwright_runner
from src.reports import build_test_run_report


def _collected(
    event_id: str,
    *,
    run_id: str | None,
    endpoint: str = "login",
    method: str = "GET",
    status: int = 200,
    duration_ms: float = 20.0,
    timestamp: str = "2026-12-24T00:00:01.000Z",
    error_count: int | None = None,
) -> CollectedTelemetryEvent:
    return CollectedTelemetryEvent(
        event_id=event_id,
        timestamp=timestamp,
        endpoint=endpoint,
        http_method=method,
        response_status=status,
        response_time_ms=duration_ms,
        error_count=(1 if status >= 400 else 0)
        if error_count is None
        else error_count,
        request_volume=1,
        cpu_utilization_pct=1.0,
        memory_utilization_pct=2.0,
        test_run_id=run_id,
    )


def _seed_two_runs(tmp_path: Path) -> TelemetryDatabase:
    database = TelemetryDatabase(tmp_path / "qa.db")
    database.start_test_run(
        "run-baseline",
        "demo-suite",
        started_at="2026-12-24T00:00:00Z",
        base_url="http://127.0.0.1:8001",
    )
    database.record_test_result(
        TestResult(
            run_id="run-baseline",
            test_name="baseline_a",
            status="passed",
            started_at="2026-12-24T00:00:01Z",
            duration_ms=10.0,
        )
    )
    database.record_test_result(
        TestResult(
            run_id="run-baseline",
            test_name="baseline_b",
            status="passed",
            started_at="2026-12-24T00:00:02Z",
            duration_ms=12.0,
        )
    )
    database.finish_test_run(
        "run-baseline", finished_at="2026-12-24T00:00:03Z"
    )
    baseline_events = [
        _collected(
            f"base-{index}",
            run_id="run-baseline",
            endpoint=("login", "dashboard")[index % 2],
            method=("POST", "GET")[index % 2],
            duration_ms=20.0,
            timestamp=f"2026-12-24T00:00:0{index}.000Z",
        )
        for index in range(6)
    ]
    database.insert_collected_events(baseline_events)

    database.start_test_run(
        "run-candidate",
        "demo-suite",
        started_at="2026-12-24T00:05:00Z",
        base_url="http://127.0.0.1:8001",
    )
    database.record_test_result(
        TestResult(
            run_id="run-candidate",
            test_name="candidate_pass",
            status="passed",
            started_at="2026-12-24T00:05:01Z",
            duration_ms=11.0,
        )
    )
    database.record_test_result(
        TestResult(
            run_id="run-candidate",
            test_name="candidate_fail",
            status="failed",
            started_at="2026-12-24T00:05:02Z",
            duration_ms=15.0,
            error_message="AssertionError: synthetic failure",
        )
    )
    database.finish_test_run(
        "run-candidate", finished_at="2026-12-24T00:05:03Z"
    )
    candidate_events = [
        _collected(
            f"cand-{index}",
            run_id="run-candidate",
            endpoint="search",
            method="GET",
            status=(500 if index in (0, 1) else 404 if index in (2, 3) else 200),
            duration_ms=100.0,
            timestamp=f"2026-12-24T00:05:{index:02d}.000Z",
        )
        for index in range(12)
    ]
    database.insert_collected_events(candidate_events)
    return database


def test_summarize_run_telemetry_aggregates_endpoint_and_status_metrics(
    tmp_path: Path,
) -> None:
    database = _seed_two_runs(tmp_path)
    summary = summarize_run_telemetry(database, "run-candidate")

    assert summary.request_count == 12
    assert summary.average_response_time_ms == 100.0
    assert summary.p95_response_time_ms == 100.0
    assert summary.max_response_time_ms == 100.0
    assert summary.total_errors == 4
    assert summary.error_rate == round(4 / 12, 6)
    assert summary.client_error_count == 2
    assert summary.server_error_count == 2
    assert summary.status_counts == ((200, 8), (404, 2), (500, 2))
    assert summary.method_counts == (("GET", 12),)
    assert len(summary.endpoints) == 1
    endpoint = summary.endpoints[0]
    assert endpoint.endpoint == "search"
    assert endpoint.request_count == 12
    assert endpoint.average_response_time_ms == 100.0
    assert endpoint.max_response_time_ms == 100.0
    assert endpoint.error_count == 4
    assert endpoint.error_rate == round(4 / 12, 6)
    assert endpoint.status_counts == ((200, 8), (404, 2), (500, 2))

    # A run with no telemetry returns a safe empty summary.
    empty_db = TelemetryDatabase(tmp_path / "empty-run.db")
    empty_db.start_test_run("empty", "suite")
    empty_db.finish_test_run("empty", status="passed")
    empty = summarize_run_telemetry(empty_db, "empty")
    assert empty.request_count == 0
    assert empty.average_response_time_ms is None
    assert empty.p95_response_time_ms is None
    assert empty.max_response_time_ms is None
    assert empty.error_rate == 0.0
    assert empty.endpoints == ()
    assert empty.status_counts == ()
    assert empty.method_counts == ()


def test_compare_runs_default_baseline_and_pattern_detection(
    tmp_path: Path,
) -> None:
    database = _seed_two_runs(tmp_path)
    comparison = compare_test_runs(database, "run-candidate")

    assert comparison.candidate_run.run_id == "run-candidate"
    assert comparison.baseline_run is not None
    assert comparison.baseline_run.run_id == "run-baseline"
    assert comparison.baseline_telemetry is not None
    assert comparison.baseline_telemetry.request_count == 6
    assert comparison.response_time_delta_ms == 80.0
    assert comparison.response_time_pct_change == 400.0
    assert comparison.error_rate_delta == round(4 / 12, 6)
    assert comparison.request_count_delta == 6
    assert comparison.passed_count_delta == -1
    assert comparison.status_changed is True

    patterns = detect_operational_patterns(comparison)
    codes = [finding.code for finding in patterns]
    assert codes == [
        "failed_tests",
        "server_errors",
        "client_errors",
        "elevated_error_rate",
        "response_time_regression",
        "error_rate_regression",
        "request_volume_increase",
        "run_status_changed",
    ]
    by_code = {finding.code: finding for finding in patterns}
    assert by_code["failed_tests"].severity == "high"
    assert "failed=1" in by_code["failed_tests"].evidence
    assert by_code["server_errors"].severity == "high"
    assert by_code["client_errors"].severity == "warning"
    assert by_code["response_time_regression"].severity == "warning"
    assert "delta_ms=80.0" in by_code["response_time_regression"].evidence
    assert by_code["error_rate_regression"].severity == "warning"
    assert by_code["request_volume_increase"].severity == "info"
    assert by_code["run_status_changed"].severity == "warning"
    # Threshold constants are exposed for transparent deterministic reports.
    assert ELEVATED_ERROR_RATE_THRESHOLD == 0.20
    assert RESPONSE_TIME_REGRESSION_FACTOR == 1.50
    assert RESPONSE_TIME_IMPROVEMENT_FACTOR == 0.67
    assert REQUEST_VOLUME_INCREASE_FACTOR == 2.0
    assert len({finding.code for finding in patterns}) == len(patterns)

    # Explicit baseline comparison is identical and validates bad inputs.
    explicit = compare_test_runs(
        database,
        "run-candidate",
        baseline_run_id="run-baseline",
    )
    assert explicit == comparison
    with pytest.raises(ValueError, match="differ"):
        compare_test_runs(
            database,
            "run-candidate",
            baseline_run_id="run-candidate",
        )
    with pytest.raises(ValueError, match="does not exist"):
        compare_test_runs(database, "run-candidate", baseline_run_id="missing")
    with pytest.raises(ValueError, match="does not exist"):
        compare_test_runs(database, "missing")
    with pytest.raises(ValueError, match="non-empty"):
        compare_test_runs(database, "  ")
    with pytest.raises(TypeError):
        compare_test_runs("not-a-db", "run-candidate")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        detect_operational_patterns("not-comparison")  # type: ignore[arg-type]


def test_compare_without_prior_passed_baseline_and_improved_run(
    tmp_path: Path,
) -> None:
    database = TelemetryDatabase(tmp_path / "comparison.db")
    database.start_test_run(
        "only-run", "suite", started_at="2026-12-24T01:00:00Z"
    )
    database.record_test_result(
        TestResult(
            run_id="only-run",
            test_name="case",
            status="passed",
            started_at="2026-12-24T01:00:01Z",
            duration_ms=1.0,
        )
    )
    database.finish_test_run("only-run")
    comparison = compare_test_runs(database, "only-run")
    assert comparison.baseline_run is None
    assert comparison.baseline_telemetry is None
    assert comparison.response_time_delta_ms is None
    assert comparison.response_time_pct_change is None
    assert comparison.error_rate_delta is None
    assert comparison.request_count_delta is None
    assert comparison.passed_count_delta is None
    assert comparison.status_changed is None
    missing_patterns = detect_operational_patterns(comparison)
    assert [finding.code for finding in missing_patterns] == [
        "missing_telemetry"
    ]
    assert missing_patterns[0].severity == "warning"

    # Create a passed baseline followed by a faster passed run.
    database.insert_collected_events(
        [
            _collected(
                f"improve-base-{index}",
                run_id="only-run",
                duration_ms=20.0,
                timestamp=f"2026-12-24T01:00:0{index}.000Z",
            )
            for index in range(4)
        ]
    )
    database.start_test_run(
        "faster", "suite", started_at="2026-12-24T02:00:00Z"
    )
    database.record_test_result(
        TestResult(
            run_id="faster",
            test_name="case",
            status="passed",
            started_at="2026-12-24T02:00:01Z",
            duration_ms=1.0,
        )
    )
    database.finish_test_run("faster")
    database.insert_collected_events(
        [
            _collected(
                f"improve-cand-{index}",
                run_id="faster",
                duration_ms=5.0,
                timestamp=f"2026-12-24T02:00:0{index}.000Z",
            )
            for index in range(4)
        ]
    )
    improved = compare_test_runs(database, "faster")
    assert improved.baseline_run is not None
    assert improved.baseline_run.run_id == "only-run"
    assert improved.response_time_delta_ms == -15.0
    assert improved.response_time_pct_change == -75.0
    improved_patterns = detect_operational_patterns(improved)
    assert [finding.code for finding in improved_patterns] == [
        "response_time_improvement"
    ]
    assert improved_patterns[0].severity == "info"
    assert "delta_ms=-15.0" in improved_patterns[0].evidence


def test_analysis_validation_trends_and_dashboard_query_helpers(
    tmp_path: Path,
) -> None:
    database = _seed_two_runs(tmp_path)
    with pytest.raises(TypeError):
        summarize_run_telemetry("bad", "run-baseline")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="non-empty"):
        summarize_run_telemetry(database, "")
    with pytest.raises(ValueError, match="does not exist"):
        summarize_run_telemetry(database, "missing")
    with pytest.raises(ValueError, match="does not exist"):
        run_test_results(database, "missing")
    with pytest.raises(TypeError):
        run_test_results("bad", "run-baseline")  # type: ignore[arg-type]
    results = run_test_results(database, "run-candidate")
    assert [result.test_name for result in results] == [
        "candidate_pass",
        "candidate_fail",
    ]
    # Immutable result models reject assignment.
    with pytest.raises(FrozenInstanceError):
        database.get_test_run("run-baseline").run_id = "changed"  # type: ignore[union-attr,misc]

    trends = build_performance_trends(database)
    assert [point.run_id for point in trends.points] == [
        "run-baseline",
        "run-candidate",
    ]
    assert trends.points[0].average_response_time_ms == 20.0
    assert trends.points[1].average_response_time_ms == 100.0
    assert trends.points[1].error_rate == round(4 / 12, 6)
    assert trends.generated_at.endswith("Z")
    limited = build_performance_trends(database, limit=1)
    assert [point.run_id for point in limited.points] == ["run-candidate"]
    for bad_limit in (0, -1, 201, True, 1.5):
        with pytest.raises(ValueError, match="limit"):
            build_performance_trends(database, limit=bad_limit)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        build_performance_trends("bad")  # type: ignore[arg-type]

    page = query_test_runs(database)
    assert page.total == 2
    assert [run.run_id for run in page.items] == [
        "run-candidate",
        "run-baseline",
    ]
    small_page = query_test_runs(database, Pagination(page=1, page_size=1))
    assert small_page.total == 2
    assert [run.run_id for run in small_page.items] == ["run-candidate"]
    assert get_performance_trends(database, limit=1).points[0].run_id == (
        "run-candidate"
    )
    report = get_test_run_report(database, "run-candidate")
    assert report.run.run_id == "run-candidate"
    assert report.comparison.baseline_run is not None
    assert report.comparison.baseline_run.run_id == "run-baseline"
    with pytest.raises(ValueError, match="does not exist"):
        get_test_run_report(database, "missing")


# ---------------------------------------------------------------------------
# Playwright runner validation and browser resolution
# ---------------------------------------------------------------------------


def _case(name: str = "case") -> PlaywrightCase:
    return PlaywrightCase(
        name=name,
        description="Synthetic no-op case.",
        run=lambda page, base_url: None,
    )


def test_playwright_case_and_runner_argument_validation(tmp_path: Path) -> None:
    database = TelemetryDatabase(tmp_path / "validation.db")
    database.start_test_run("existing", "suite")
    for args in (
        ("", "desc", lambda page, url: None),
        ("name", "", lambda page, url: None),
        ("name", "desc", "not-callable"),
    ):
        with pytest.raises((TypeError, ValueError)):
            PlaywrightCase(*args)  # type: ignore[arg-type]

    with pytest.raises(TypeError, match="database"):
        run_playwright_suite("bad")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="suite_name"):
        run_playwright_suite(database, suite_name=" ")
    with pytest.raises(TypeError, match="headless"):
        run_playwright_suite(database, headless="yes")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="loopback"):
        run_playwright_suite(database, host="0.0.0.0")
    with pytest.raises(TypeError, match="application"):
        run_playwright_suite(database, application=object())  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="instrumentation"):
        run_playwright_suite(database, instrumentation=object())  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="at least one"):
        run_playwright_suite(database, test_cases=[])
    with pytest.raises(TypeError, match="test_cases"):
        run_playwright_suite(database, test_cases=["bad"])  # type: ignore[list-item]
    with pytest.raises(ValueError, match="unique"):
        run_playwright_suite(database, test_cases=[_case(), _case()])
    for bad_run_id in ("", "  ", 5):
        with pytest.raises(ValueError, match="run_id"):
            run_playwright_suite(database, run_id=bad_run_id)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="already exists"):
        run_playwright_suite(database, run_id="existing")
    assert database.count_test_runs() == 1


def test_resolve_browser_executable_precedence_and_fallbacks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(BROWSER_PATH_ENV, raising=False)
    missing = tmp_path / "missing-browser"
    with pytest.raises(PlaywrightBrowserUnavailableError, match="not found"):
        resolve_browser_executable(str(missing))
    with pytest.raises(PlaywrightBrowserUnavailableError, match="non-empty"):
        resolve_browser_executable(5)  # type: ignore[arg-type]
    with pytest.raises(PlaywrightBrowserUnavailableError, match="non-empty"):
        resolve_browser_executable("")

    env_browser = tmp_path / "env-browser"
    env_browser.write_text("#!/bin/sh\n", encoding="utf-8")
    monkeypatch.setenv(BROWSER_PATH_ENV, str(env_browser))
    assert resolve_browser_executable() == str(env_browser)
    explicit = tmp_path / "explicit-browser"
    explicit.write_text("#!/bin/sh\n", encoding="utf-8")
    assert resolve_browser_executable(str(explicit)) == str(explicit)

    monkeypatch.setenv(BROWSER_PATH_ENV, str(missing))
    with pytest.raises(PlaywrightBrowserUnavailableError, match=BROWSER_PATH_ENV):
        resolve_browser_executable(None)
    # Explicit path still takes precedence over a bad environment value.
    assert resolve_browser_executable(str(explicit)) == str(explicit)

    monkeypatch.delenv(BROWSER_PATH_ENV, raising=False)
    monkeypatch.setattr(playwright_runner.shutil, "which", lambda name: None)
    monkeypatch.setattr(playwright_runner, "_BROWSER_CANDIDATES", ())
    assert resolve_browser_executable() is None


def test_playwright_missing_browser_finalizes_run_as_error(tmp_path: Path) -> None:
    database = TelemetryDatabase(tmp_path / "browser-error.db")
    with pytest.raises(PlaywrightBrowserUnavailableError):
        run_playwright_suite(
            database,
            run_id="qa-browser-missing",
            browser_executable=str(tmp_path / "missing-browser"),
            test_cases=[_case("only_case")],
        )
    run = database.get_test_run("qa-browser-missing")
    assert run is not None
    assert run.status == "error"
    assert run.finished_at is not None
    assert run.test_count == 0
    assert run.notes is not None
    assert "PlaywrightBrowserUnavailableError" in run.notes
    assert run.base_url is not None
    assert run.base_url.startswith("http://127.0.0.1:")
    assert database.fetch_test_results("qa-browser-missing") == []
    assert database.count_test_runs() == 1
    report = build_test_run_report(database, "qa-browser-missing")
    assert [finding.code for finding in report.patterns] == [
        "missing_telemetry",
        "run_error",
    ]
    assert report.patterns[1].severity == "high"


# ---------------------------------------------------------------------------
# Live local Playwright smoke tests (system Chrome/Chromium required)
# ---------------------------------------------------------------------------


def _assert_database_free_of_secrets(db_path: Path) -> None:
    secrets = (
        "synthetic-analyst-pass",
        "wrong-synthetic-password",
        "demo_analyst",
        "Playwright Demo Analyst",
        "Synthetic profile edited by local Playwright QA.",
        "privacy",
    )
    with sqlite3.connect(db_path) as connection:
        table_names = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        ]
        stored_values: list[str] = []
        for table_name in table_names:
            for row in connection.execute(f"SELECT * FROM {table_name}").fetchall():
                stored_values.append(str(row))
    dump = "\n".join(stored_values)
    for secret in secrets:
        assert secret not in dump


def test_live_playwright_suite_correlates_telemetry_and_test_results(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "live-qa.db"
    database = TelemetryDatabase(db_path)
    result = run_playwright_suite(database, run_id="qa-live-pass")

    assert result.run.run_id == "qa-live-pass"
    assert result.run.status == "passed"
    assert result.run.suite_name == "sentinel-demo-playwright"
    assert result.run.test_count == 6
    assert result.run.passed_count == 6
    assert result.run.failed_count == 0
    assert result.run.finished_at is not None
    assert result.run.base_url == result.base_url
    assert result.base_url.startswith("http://127.0.0.1:")
    assert result.run.total_duration_ms >= 0.0

    expected_names = [case.name for case in default_demo_test_cases()]
    assert [item.test_name for item in result.results] == expected_names
    assert all(item.status == "passed" for item in result.results)
    assert all(item.error_message is None for item in result.results)
    assert all(item.duration_ms >= 0.0 for item in result.results)
    assert database.fetch_test_results("qa-live-pass") == list(result.results)

    assert result.telemetry_event_count > 0
    events = database.fetch_collected_events(test_run_id="qa-live-pass")
    assert len(events) == result.telemetry_event_count
    assert database.count_collected_events() == result.telemetry_event_count
    assert all(event.test_run_id == "qa-live-pass" for event in events)
    assert all(event.endpoint in ALLOWED_ROUTE_LABELS for event in events)
    assert all(event.http_method in ALLOWED_METHODS for event in events)
    assert all(100 <= event.response_status <= 599 for event in events)
    assert all(event.response_time_ms > 0.0 for event in events)
    assert all(event.request_volume == 1 for event in events)
    assert all(0.0 <= event.cpu_utilization_pct <= 100.0 for event in events)
    assert all(0.0 <= event.memory_utilization_pct <= 100.0 for event in events)

    summary = summarize_run_telemetry(database, "qa-live-pass")
    assert summary.request_count == result.telemetry_event_count
    assert summary.average_response_time_ms is not None
    assert summary.average_response_time_ms > 0.0
    assert summary.endpoints
    assert summary.total_errors <= summary.request_count
    _assert_database_free_of_secrets(db_path)


def test_live_playwright_failure_records_failed_case_and_unique_run_id(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "live-qa-fail.db"
    database = TelemetryDatabase(db_path)

    def passing_case(page, base_url: str) -> None:
        page.goto(base_url + "/")
        assert "Sign in" in page.title()

    def failing_case(page, base_url: str) -> None:
        raise AssertionError("synthetic browser assertion failure")

    result = run_playwright_suite(
        database,
        test_cases=(
            PlaywrightCase(
                name="passing_home_case",
                description="Home page shows synthetic sign-in form.",
                run=passing_case,
            ),
            PlaywrightCase(
                name="failing_case",
                description="Intentionally fails to exercise failure recording.",
                run=failing_case,
            ),
        ),
    )
    assert result.run.run_id.startswith("qa-")
    assert re.fullmatch(r"qa-\d{8}T\d{12}Z-[0-9a-f]{6}", result.run.run_id)
    assert result.run.status == "failed"
    assert result.run.test_count == 2
    assert result.run.passed_count == 1
    assert result.run.failed_count == 1
    assert [item.status for item in result.results] == ["passed", "failed"]
    failed = result.results[1]
    assert failed.error_message is not None
    assert "AssertionError" in failed.error_message
    assert "synthetic browser assertion failure" in failed.error_message
    assert result.telemetry_event_count >= 1
    events = database.fetch_collected_events(test_run_id=result.run.run_id)
    assert len(events) == result.telemetry_event_count
    assert all(event.test_run_id == result.run.run_id for event in events)
    assert database.count_test_runs() == 1


# ---------------------------------------------------------------------------
# QA CLI
# ---------------------------------------------------------------------------


def test_qa_cli_handles_success_failure_and_integration_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_path = tmp_path / "qa-cli.db"
    captured: dict[str, object] = {}

    def fake_success(db, **kwargs):
        captured["db"] = db
        captured.update(kwargs)
        return SimpleNamespace(
            run=SimpleNamespace(
                run_id="qa-cli-run",
                status="passed",
                passed_count=2,
                test_count=2,
            ),
            results=(
                SimpleNamespace(
                    status="passed", test_name="case_a", duration_ms=1.25
                ),
                SimpleNamespace(
                    status="passed", test_name="case_b", duration_ms=2.5
                ),
            ),
            telemetry_event_count=7,
            base_url="http://127.0.0.1:1234",
        )

    monkeypatch.setattr(qa_cli, "run_playwright_suite", fake_success)
    exit_code = qa_cli.main(
        [
            "--db",
            str(db_path),
            "--run-id",
            "qa-cli-run",
            "--suite-name",
            "custom-suite",
            "--browser-executable",
            "/tmp/fake-browser",
            "--headful",
        ]
    )
    output = capsys.readouterr().out
    assert exit_code == 0
    assert "QA run qa-cli-run: status=passed tests=2/2 passed" in output
    assert "telemetry_events=7" in output
    assert "PASSED  case_a (1.2 ms)" in output
    assert captured["run_id"] == "qa-cli-run"
    assert captured["suite_name"] == "custom-suite"
    assert captured["browser_executable"] == "/tmp/fake-browser"
    assert captured["headless"] is False
    assert captured["host"] == "127.0.0.1"
    assert isinstance(captured["db"], TelemetryDatabase)
    assert Path(captured["db"].db_path) == db_path

    def fake_failed(db, **kwargs):
        return SimpleNamespace(
            run=SimpleNamespace(
                run_id="qa-fail",
                status="failed",
                passed_count=0,
                test_count=1,
            ),
            results=(
                SimpleNamespace(
                    status="failed", test_name="case_bad", duration_ms=3.0
                ),
            ),
            telemetry_event_count=2,
            base_url="http://127.0.0.1:1234",
        )

    monkeypatch.setattr(qa_cli, "run_playwright_suite", fake_failed)
    assert qa_cli.main(["--db", str(db_path)]) == 1

    def fake_raises(db, **kwargs):
        raise PlaywrightIntegrationError("local browser unavailable")

    monkeypatch.setattr(qa_cli, "run_playwright_suite", fake_raises)
    assert qa_cli.main(["--db", str(db_path)]) == 1
    assert "Playwright QA run failed: local browser unavailable" in (
        capsys.readouterr().out
    )
