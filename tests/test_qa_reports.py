"""Tests for Milestone 9 QA reports, downloadable outputs, and explanations."""

from __future__ import annotations

import json
import urllib.error
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.data.generate import GroundTruthLabel
from src.data.storage import (
    CollectedTelemetryEvent,
    TelemetryDatabase,
    TestResult,
)
from src.llm import (
    OllamaClient,
    OllamaResponseError,
    OllamaUnavailableError,
)
from src.llm.prompts import EXPLANATION_RESPONSE_SCHEMA
from src.qa import build_performance_trends
from src.reports import (
    REPORT_EXPLANATION_SYSTEM_PROMPT,
    ReportExplanation,
    TestRunReport,
    build_report_evidence_lines,
    build_report_explanation_prompt,
    build_test_run_report,
    generate_report_explanation,
    parse_report_explanation_response,
    render_report_json,
    render_report_markdown,
    render_trends_json,
    render_trends_markdown,
    report_evidence_payload,
    report_to_dict,
    write_report_file,
)
from src.reports import __main__ as reports_cli


def _event(
    event_id: str,
    run_id: str,
    *,
    status: int = 200,
    duration_ms: float = 20.0,
    timestamp: str = "2026-12-24T00:00:01.000Z",
    endpoint: str = "login",
) -> CollectedTelemetryEvent:
    return CollectedTelemetryEvent(
        event_id=event_id,
        timestamp=timestamp,
        endpoint=endpoint,
        http_method="GET" if endpoint != "login" else "POST",
        response_status=status,
        response_time_ms=duration_ms,
        error_count=1 if status >= 400 else 0,
        request_volume=1,
        cpu_utilization_pct=1.0,
        memory_utilization_pct=2.0,
        test_run_id=run_id,
    )


def _seed_report_database(tmp_path: Path) -> TelemetryDatabase:
    database = TelemetryDatabase(tmp_path / "reports.db")
    database.start_test_run(
        "run-baseline",
        "demo-suite",
        started_at="2026-12-24T00:00:00Z",
        base_url="http://127.0.0.1:8001",
    )
    database.record_test_result(
        TestResult(
            run_id="run-baseline",
            test_name="baseline_case",
            status="passed",
            started_at="2026-12-24T00:00:01Z",
            duration_ms=5.0,
        )
    )
    database.finish_test_run(
        "run-baseline", finished_at="2026-12-24T00:00:02Z"
    )
    database.insert_collected_events(
        [
            _event("base-1", "run-baseline", duration_ms=20.0),
            _event(
                "base-2",
                "run-baseline",
                duration_ms=20.0,
                endpoint="dashboard",
                timestamp="2026-12-24T00:00:02.000Z",
            ),
        ]
    )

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
            error_message="AssertionError: synthetic failure detail",
        )
    )
    database.finish_test_run(
        "run-candidate", finished_at="2026-12-24T00:05:03Z"
    )
    candidate_events = [
        _event(
            "cand-1",
            "run-candidate",
            status=200,
            duration_ms=100.0,
            timestamp="2026-12-24T00:05:10.000Z",
        ),
        _event(
            "cand-2",
            "run-candidate",
            status=500,
            duration_ms=100.0,
            timestamp="2026-12-24T00:05:11.000Z",
            endpoint="dashboard",
        ),
        _event(
            "cand-3",
            "run-candidate",
            status=404,
            duration_ms=100.0,
            timestamp="2026-12-24T00:05:12.000Z",
            endpoint="search",
        ),
        _event(
            "cand-4",
            "run-candidate",
            status=200,
            duration_ms=100.0,
            timestamp="2026-12-24T00:05:13.000Z",
            endpoint="search",
        ),
    ]
    database.insert_collected_events(candidate_events)
    database.insert_labels(
        [
            GroundTruthLabel(
                event.event_id,
                1,
                "secret_label_value",
            )
            for event in candidate_events
        ]
    )
    return database


def test_build_report_and_downloadable_markdown_and_json(tmp_path: Path) -> None:
    database = _seed_report_database(tmp_path)
    report = build_test_run_report(database, "run-candidate")

    assert isinstance(report, TestRunReport)
    assert report.run.run_id == "run-candidate"
    assert report.run.status == "failed"
    assert [result.test_name for result in report.results] == [
        "candidate_pass",
        "candidate_fail",
    ]
    assert report.telemetry.request_count == 4
    assert report.telemetry.average_response_time_ms == 100.0
    assert report.telemetry.total_errors == 2
    assert report.telemetry.error_rate == 0.5
    assert report.comparison.baseline_run is not None
    assert report.comparison.baseline_run.run_id == "run-baseline"
    codes = [finding.code for finding in report.patterns]
    assert codes == [
        "failed_tests",
        "server_errors",
        "client_errors",
        "elevated_error_rate",
        "response_time_regression",
        "error_rate_regression",
        "run_status_changed",
    ]
    assert report.generated_at.endswith("Z")

    markdown = render_report_markdown(report)
    assert markdown.startswith("# SentinelLens QA Test Run Report")
    assert "- Run ID: `run-candidate`" in markdown
    assert "- Status: **failed**" in markdown
    assert "| candidate_fail | failed | 15.00 |" in markdown
    assert "AssertionError: synthetic failure detail" in markdown
    assert "## Collected telemetry summary" in markdown
    assert "- Collected requests: 4" in markdown
    assert "### Endpoint breakdown" in markdown
    assert "| dashboard | 1 | 100.0000 | 100.0000 | 1 | 100.00% | 500: 1 |" in markdown
    assert "## Baseline comparison" in markdown
    assert "- Baseline run: `run-baseline` (passed)" in markdown
    assert "- Average response-time delta: 80.0000 ms (400.0000%)" in markdown
    assert "## Anomaly and operational findings" in markdown
    for finding in report.patterns:
        assert finding.code in markdown
        assert finding.evidence in markdown
    assert "secret_label_value" not in markdown
    assert "is_anomaly" not in markdown
    assert "anomaly_type" not in markdown

    json_text = render_report_json(report)
    decoded = json.loads(json_text)
    assert decoded["run"]["run_id"] == "run-candidate"
    assert decoded["run"]["finished_at"] == "2026-12-24T00:05:03Z"
    assert decoded["telemetry"]["request_count"] == 4
    assert decoded["comparison"]["baseline_run"]["run_id"] == "run-baseline"
    assert [pattern["code"] for pattern in decoded["patterns"]] == codes
    assert decoded["results"][1]["error_message"] == (
        "AssertionError: synthetic failure detail"
    )
    assert json_text == render_report_json(report)
    assert "secret_label_value" not in json_text
    assert report_to_dict(report)["run"]["run_id"] == "run-candidate"

    output = write_report_file(markdown, tmp_path / "nested" / "qa-report.md")
    assert output.is_file()
    assert output.read_text(encoding="utf-8") == markdown
    assert write_report_file("hello", tmp_path / "simple.txt").read_text(
        encoding="utf-8"
    ) == "hello"

    with pytest.raises(TypeError):
        build_test_run_report("bad", "run-candidate")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="non-empty"):
        build_test_run_report(database, " ")
    with pytest.raises(ValueError, match="does not exist"):
        build_test_run_report(database, "missing")
    for bad_call in (
        lambda: report_to_dict("bad"),
        lambda: render_report_json("bad"),
        lambda: render_report_markdown("bad"),
    ):
        with pytest.raises(TypeError):
            bad_call()
    with pytest.raises(TypeError):
        write_report_file("text", None)  # type: ignore[arg-type]


def test_report_handles_missing_baseline_and_no_results(tmp_path: Path) -> None:
    database = TelemetryDatabase(tmp_path / "no-baseline.db")
    database.start_test_run("solo", "suite")
    database.finish_test_run("solo", status="passed")
    report = build_test_run_report(database, "solo")
    assert report.comparison.baseline_run is None
    markdown = render_report_markdown(report)
    assert "No test-case results are stored for this run." in markdown
    assert "No collected request telemetry was associated with this run." in markdown
    assert "No suitable baseline run was available for comparison." in markdown
    assert "missing_telemetry" in markdown


def test_trends_rendering_and_empty_state(tmp_path: Path) -> None:
    database = _seed_report_database(tmp_path)
    trends = build_performance_trends(database)
    assert [point.run_id for point in trends.points] == [
        "run-baseline",
        "run-candidate",
    ]
    markdown = render_trends_markdown(trends)
    assert markdown.startswith("# SentinelLens QA Performance Trends")
    assert "- Runs included: 2" in markdown
    assert "| run-baseline |" in markdown
    assert "| run-candidate |" in markdown
    assert "| 1/2 |" in markdown
    assert "secret_label_value" not in markdown

    json_text = render_trends_json(trends)
    decoded = json.loads(json_text)
    assert [point["run_id"] for point in decoded["points"]] == [
        "run-baseline",
        "run-candidate",
    ]
    assert decoded["points"][1]["error_rate"] == 0.5
    assert decoded["generated_at"] == trends.generated_at

    empty_db = TelemetryDatabase(tmp_path / "empty-trends.db")
    empty = build_performance_trends(empty_db)
    assert empty.points == ()
    assert "No QA test runs are stored yet." in render_trends_markdown(empty)
    assert json.loads(render_trends_json(empty))["points"] == []
    with pytest.raises(TypeError):
        render_trends_markdown("bad")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        render_trends_json("bad")  # type: ignore[arg-type]


def test_explanation_evidence_excludes_labels_and_raw_test_errors(
    tmp_path: Path,
) -> None:
    database = _seed_report_database(tmp_path)
    report = build_test_run_report(database, "run-candidate")
    payload = report_evidence_payload(report)
    evidence_lines = build_report_evidence_lines(report)
    prompt = build_report_explanation_prompt(report)

    assert set(payload) == {
        "test_run",
        "test_results",
        "collected_telemetry",
        "baseline_comparison",
        "operational_findings",
        "evidence_boundaries",
    }
    serialized = json.dumps(payload, sort_keys=True)
    assert "run-candidate" in serialized
    assert "run-baseline" in serialized
    assert "average_response_time_ms" in serialized
    assert "operational_findings" in serialized
    assert any("run_id=run-candidate" in line for line in evidence_lines)
    assert any("baseline_run_id=run-baseline" in line for line in evidence_lines)
    assert any("finding=" in line for line in evidence_lines)
    assert "REPORT EVIDENCE (JSON)" in prompt
    assert "run-candidate" in prompt
    assert "run-baseline" in prompt
    assert "response_time_delta_ms" in prompt

    combined = "\n".join(
        [serialized, "\n".join(evidence_lines), prompt]
    )
    assert "secret_label_value" not in combined
    assert "is_anomaly" not in combined
    assert "anomaly_type" not in combined
    assert "evaluation_labels" not in combined
    # Raw test error messages stay in the deterministic report, not the LLM prompt.
    assert "synthetic failure detail" not in combined
    assert "error_message" not in prompt

    with pytest.raises(TypeError):
        report_evidence_payload("bad")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "bad_content",
    [
        "",
        "   ",
        "not json",
        "[]",
        "{}",
        json.dumps(
            {
                "summary": "ok",
                "hypotheses": [],
                "recommendations": [],
                "extra": [],
            }
        ),
        json.dumps({"summary": "ok", "hypotheses": []}),
        json.dumps(
            {"summary": 5, "hypotheses": [], "recommendations": []}
        ),
        json.dumps(
            {"summary": "", "hypotheses": [], "recommendations": []}
        ),
        json.dumps(
            {"summary": "ok", "hypotheses": "bad", "recommendations": []}
        ),
        json.dumps(
            {"summary": "ok", "hypotheses": [5], "recommendations": []}
        ),
        json.dumps(
            {"summary": "ok", "hypotheses": [""], "recommendations": []}
        ),
        json.dumps(
            {"summary": "ok", "hypotheses": [], "recommendations": [1]}
        ),
    ],
)
def test_parse_report_explanation_rejects_invalid_responses(
    bad_content: str,
) -> None:
    with pytest.raises(OllamaResponseError):
        parse_report_explanation_response(
            bad_content,
            run_id="run-candidate",
            model="local-model",
            evidence_lines=("run_id=run-candidate",),
        )


def test_parse_report_explanation_accepts_valid_response() -> None:
    content = json.dumps(
        {
            "summary": "  Observed elevated synthetic error rate.  ",
            "hypotheses": ["  Possible synthetic dependency issue.  "],
            "recommendations": ["  Review stored evidence.  "],
        }
    )
    explanation = parse_report_explanation_response(
        content,
        run_id="run-candidate",
        model="local-model",
        evidence_lines=("run_id=run-candidate",),
    )
    assert explanation.run_id == "run-candidate"
    assert explanation.model == "local-model"
    assert explanation.summary == "Observed elevated synthetic error rate."
    assert explanation.hypotheses == ("Possible synthetic dependency issue.",)
    assert explanation.recommendations == ("Review stored evidence.",)
    assert explanation.evidence_lines == ("run_id=run-candidate",)


def test_generate_report_explanation_is_grounded_and_read_only(
    tmp_path: Path,
) -> None:
    database = _seed_report_database(tmp_path)
    captured: dict[str, object] = {}

    def fake_transport(request, timeout):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        explanation_json = json.dumps(
            {
                "summary": "Synthetic candidate run had elevated error rate.",
                "hypotheses": [
                    "Possible injected HTTP 500 response during synthetic run."
                ],
                "recommendations": [
                    "Inspect deterministic endpoint breakdown evidence."
                ],
            }
        )
        return json.dumps({"response": explanation_json}).encode("utf-8")

    client = OllamaClient(
        model="local-test-model",
        timeout_seconds=12.0,
        transport=fake_transport,
    )
    runs_before = database.fetch_test_runs()
    results_before = database.fetch_test_results("run-candidate")
    events_before = database.fetch_collected_events()
    report_before = build_test_run_report(database, "run-candidate")

    explanation = generate_report_explanation(
        database, "run-candidate", client=client
    )

    assert explanation.run_id == "run-candidate"
    assert explanation.model == "local-test-model"
    assert explanation.summary == (
        "Synthetic candidate run had elevated error rate."
    )
    assert explanation.hypotheses == (
        "Possible injected HTTP 500 response during synthetic run.",
    )
    assert explanation.recommendations == (
        "Inspect deterministic endpoint breakdown evidence.",
    )
    assert any("run_id=run-candidate" in line for line in explanation.evidence_lines)
    assert captured["url"] == "http://127.0.0.1:11434/api/generate"
    assert captured["timeout"] == 12.0
    payload = captured["payload"]
    assert isinstance(payload, dict)
    assert payload["model"] == "local-test-model"
    assert payload["stream"] is False
    assert payload["system"] == REPORT_EXPLANATION_SYSTEM_PROMPT
    assert payload["format"] == EXPLANATION_RESPONSE_SCHEMA
    prompt = payload["prompt"]
    assert isinstance(prompt, str)
    assert "run-candidate" in prompt
    assert "run-baseline" in prompt
    assert "secret_label_value" not in prompt
    assert "is_anomaly" not in prompt
    assert "synthetic failure detail" not in prompt

    # Generating explanation text never mutates stored results or telemetry.
    assert database.fetch_test_runs() == runs_before
    assert database.fetch_test_results("run-candidate") == results_before
    assert database.fetch_collected_events() == events_before
    assert database.count_labels() == 4
    report_after = build_test_run_report(database, "run-candidate")
    assert report_after.run == report_before.run
    assert report_after.telemetry == report_before.telemetry
    assert report_after.patterns == report_before.patterns

    with pytest.raises(TypeError, match="client"):
        generate_report_explanation(
            database, "run-candidate", client="not-a-client"  # type: ignore[arg-type]
        )
    with pytest.raises(ValueError, match="does not exist"):
        generate_report_explanation(database, "missing", client=client)


def test_generate_report_explanation_propagates_ollama_errors(
    tmp_path: Path,
) -> None:
    database = _seed_report_database(tmp_path)

    def unavailable_transport(request, timeout):
        raise urllib.error.URLError(OSError("connection refused"))

    with pytest.raises(OllamaUnavailableError):
        generate_report_explanation(
            database,
            "run-candidate",
            client=OllamaClient(transport=unavailable_transport),
        )

    def malformed_content_transport(request, timeout):
        return json.dumps({"response": "not-json"}).encode("utf-8")

    with pytest.raises(OllamaResponseError):
        generate_report_explanation(
            database,
            "run-candidate",
            client=OllamaClient(transport=malformed_content_transport),
        )


def test_reports_cli_outputs_downloads_trends_and_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    database = _seed_report_database(tmp_path)
    db_path = Path(database.db_path)

    output_path = tmp_path / "downloads" / "candidate.md"
    exit_code = reports_cli.main(
        [
            "--db",
            str(db_path),
            "--run-id",
            "run-candidate",
            "--output",
            str(output_path),
        ]
    )
    captured_out = capsys.readouterr().out
    assert exit_code == 0
    assert f"Wrote report to {output_path}" in captured_out
    assert output_path.is_file()
    markdown = output_path.read_text(encoding="utf-8")
    assert "# SentinelLens QA Test Run Report" in markdown
    assert "secret_label_value" not in markdown

    exit_code = reports_cli.main(
        [
            "--db",
            str(db_path),
            "--run-id",
            "run-candidate",
            "--format",
            "json",
        ]
    )
    stdout = capsys.readouterr().out
    assert exit_code == 0
    rendered_json = json.loads(stdout)
    assert rendered_json["run"]["run_id"] == "run-candidate"
    assert rendered_json["comparison"]["baseline_run"]["run_id"] == (
        "run-baseline"
    )

    exit_code = reports_cli.main(
        ["--db", str(db_path), "--trends"]
    )
    trends_markdown = capsys.readouterr().out
    assert exit_code == 0
    assert "# SentinelLens QA Performance Trends" in trends_markdown
    assert "| run-candidate |" in trends_markdown

    trends_json_path = tmp_path / "downloads" / "trends.json"
    exit_code = reports_cli.main(
        [
            "--db",
            str(db_path),
            "--trends",
            "--format",
            "json",
            "--limit",
            "1",
            "--output",
            str(trends_json_path),
        ]
    )
    assert exit_code == 0
    assert "Wrote report to" in capsys.readouterr().out
    trends_payload = json.loads(trends_json_path.read_text(encoding="utf-8"))
    assert [point["run_id"] for point in trends_payload["points"]] == [
        "run-candidate"
    ]

    # Validation and graceful errors.
    assert reports_cli.main(["--db", str(db_path)]) == 1
    assert "--run-id is required" in capsys.readouterr().out
    assert reports_cli.main(["--db", str(db_path), "--run-id", "missing"]) == 1
    assert "Report failed" in capsys.readouterr().out
    assert reports_cli.main(["--db", str(db_path), "--trends", "--limit", "0"]) == 1
    assert "Trend report failed" in capsys.readouterr().out
    assert (
        reports_cli.main(
            [
                "--db",
                str(db_path),
                "--run-id",
                "run-candidate",
                "--format",
                "json",
                "--explain",
            ]
        )
        == 1
    )
    assert "--explain is only supported" in capsys.readouterr().out
    bad_db_dir = tmp_path / "db-is-directory"
    bad_db_dir.mkdir()
    assert reports_cli.main(["--db", str(bad_db_dir), "--trends"]) == 1
    assert "Could not open database" in capsys.readouterr().out

    # Explanation integration is injectable and gracefully handles Ollama errors.
    def fake_explanation(*args, **kwargs) -> ReportExplanation:
        return ReportExplanation(
            run_id="run-candidate",
            model="local-test-model",
            summary="Synthetic explanation summary.",
            hypotheses=("Possible synthetic hypothesis.",),
            recommendations=("Possible synthetic check.",),
            evidence_lines=("run_id=run-candidate",),
        )

    monkeypatch.setattr(
        reports_cli, "generate_report_explanation", fake_explanation
    )
    exit_code = reports_cli.main(
        [
            "--db",
            str(db_path),
            "--run-id",
            "run-candidate",
            "--explain",
        ]
    )
    explained = capsys.readouterr().out
    assert exit_code == 0
    assert "## Unverified local Ollama explanation" in explained
    assert "unverified generated text" in explained
    assert "Synthetic explanation summary." in explained
    assert "Possible synthetic hypothesis." in explained
    assert "Possible synthetic check." in explained

    def failing_explanation(*args, **kwargs):
        raise OllamaUnavailableError("local ollama offline")

    monkeypatch.setattr(
        reports_cli, "generate_report_explanation", failing_explanation
    )
    exit_code = reports_cli.main(
        [
            "--db",
            str(db_path),
            "--run-id",
            "run-candidate",
            "--explain",
        ]
    )
    failed = capsys.readouterr().out
    assert exit_code == 1
    assert "Explanation failed: local ollama offline" in failed


def test_dashboard_renders_qa_reports_and_download_controls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = _seed_report_database(tmp_path)
    db_path = Path(database.db_path)
    report = build_test_run_report(database, "run-candidate")
    before_events = database.fetch_collected_events()

    def fake_explanation(*args, **kwargs) -> ReportExplanation:
        return ReportExplanation(
            run_id="run-candidate",
            model="local-test-model",
            summary="Dashboard synthetic explanation.",
            hypotheses=("Dashboard hypothesis to verify.",),
            recommendations=("Dashboard recommendation.",),
            evidence_lines=("run_id=run-candidate",),
        )

    monkeypatch.setattr(
        "src.dashboard.ui.generate_report_explanation", fake_explanation
    )
    script = (
        "from src.dashboard.ui import render_dashboard\n"
        f"render_dashboard(db_path={str(db_path)!r})\n"
    )
    at = AppTest.from_string(script, default_timeout=15).run()
    assert not at.exception

    metrics = {metric.label: metric.value for metric in at.metric}
    assert metrics["QA run status"] == "Failed"
    assert metrics["QA tests passed"] == "1/2"
    assert metrics["Collected requests"] == "4"
    assert metrics["QA avg response time"] == "100.00 ms"
    assert metrics["QA request error rate"] == "50.0%"

    report_frame = next(
        frame.value
        for frame in at.dataframe
        if list(frame.value.columns) == ["Test", "Status", "Duration (ms)", "Error"]
    )
    assert report_frame.to_dict("records") == [
        {
            "Test": "candidate_pass",
            "Status": "passed",
            "Duration (ms)": 11.0,
            "Error": "",
        },
        {
            "Test": "candidate_fail",
            "Status": "failed",
            "Duration (ms)": 15.0,
            "Error": "AssertionError: synthetic failure detail",
        },
    ]
    assert any("failed_tests" in error.value for error in at.error)
    assert not any(
        "secret_label_value" in str(item.value)
        for collection in (
            at.markdown,
            at.warning,
            at.error,
            at.info,
        )
        for item in collection
    )
    # Evaluation labels are rendered only in the dedicated label explorer
    # table (Milestone 12), never in telemetry or QA report tables.
    label_columns = ["event_id", "is_anomaly", "anomaly_type"]
    label_frames = [
        frame for frame in at.dataframe if list(frame.value.columns) == label_columns
    ]
    assert len(label_frames) == 1
    assert any(
        "secret_label_value" in str(record)
        for record in label_frames[0].value.to_dict("records")
    )
    assert not any(
        "secret_label_value" in str(frame.value)
        for frame in at.dataframe
        if list(frame.value.columns) != label_columns
    )
    assert report.generated_at.endswith("Z")
    assert database.fetch_collected_events() == before_events

    explain_button = next(
        button
        for button in at.button
        if button.label
        == "Generate grounded report explanation (local Ollama)"
    )
    at = explain_button.click().run()
    assert not at.exception
    assert any(
        "Unverified local LLM-generated explanation" in warning.value
        for warning in at.warning
    )
    assert any(
        "Dashboard synthetic explanation." in item.value
        for item in at.markdown
    )
    assert any(
        "Dashboard hypothesis to verify." in item.value
        for item in at.markdown
    )
    assert any(
        "Dashboard recommendation." in item.value for item in at.markdown
    )
    assert database.fetch_collected_events() == before_events
    assert database.count_labels() == 4


def test_dashboard_qa_section_empty_state(tmp_path: Path) -> None:
    db_path = tmp_path / "empty-dashboard.db"
    TelemetryDatabase(db_path)
    script = (
        "from src.dashboard.ui import render_dashboard\n"
        f"render_dashboard(db_path={str(db_path)!r})\n"
    )
    at = AppTest.from_string(script, default_timeout=15).run()
    assert not at.exception
    assert any(
        "No Playwright QA test runs are stored yet." in info.value
        for info in at.info
    )
    assert not any(
        metric.label == "QA run status" for metric in at.metric
    )
