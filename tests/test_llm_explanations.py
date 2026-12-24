"""Tests for grounded local Ollama explanations and graceful failures."""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from dataclasses import replace
from pathlib import Path

import pytest

from src.data.generate import GroundTruthLabel, TelemetryEvent
from src.data.storage import (
    ModelPrediction,
    ModelRunMetadata,
    TelemetryDatabase,
)
from src.features.engineering import APPROVED_FEATURE_COLUMNS
from src.llm import (
    EXPLANATION_RESPONSE_SCHEMA,
    EXPLANATION_SYSTEM_PROMPT,
    MAX_EXPLANATION_ANOMALY_LIMIT,
    AnomalyEvidence,
    ExplanationEvidence,
    GroundedExplanation,
    OllamaClient,
    OllamaResponseError,
    OllamaTimeoutError,
    OllamaUnavailableError,
    TelemetrySummary,
    build_explanation_evidence,
    build_explanation_prompt,
    explain_stored_run,
    parse_explanation_response,
)


def _make_evidence_database(
    tmp_path: Path, *, include_labels: bool = True
) -> TelemetryDatabase:
    database = TelemetryDatabase(tmp_path / "llm.db")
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
            TelemetryEvent(
                "EVT-3",
                "2026-01-01T00:03:00Z",
                900.0,
                5,
                600,
                85.0,
                75.0,
            ),
            TelemetryEvent(
                "EVT-4",
                "2026-01-01T00:04:00Z",
                450.0,
                2,
                800,
                60.0,
                65.0,
            ),
        ]
    )
    if include_labels:
        database.insert_labels(
            [
                GroundTruthLabel("EVT-1", 1, "latency_spike"),
                GroundTruthLabel("EVT-2", 0, "none"),
                GroundTruthLabel("EVT-3", 1, "error_burst"),
                GroundTruthLabel("EVT-4", 1, "resource_pressure"),
            ]
        )
    database.insert_model_run(
        ModelRunMetadata(
            run_id="llm-run",
            created_at="2026-01-01T00:00:00Z",
            model_type="IsolationForest",
            feature_names=APPROVED_FEATURE_COLUMNS,
            n_estimators=10,
            max_samples="auto",
            contamination="auto",
            random_state=7,
            training_row_count=2,
        ),
        [
            ModelPrediction("EVT-1", True, 0.7),
            ModelPrediction("EVT-2", False, 0.1),
            ModelPrediction("EVT-3", True, 0.95),
            ModelPrediction("EVT-4", True, 0.8),
        ],
    )
    return database


def _make_no_anomaly_database(tmp_path: Path) -> TelemetryDatabase:
    database = TelemetryDatabase(tmp_path / "no-anomalies.db")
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
    return database


def _response_body(content: str) -> bytes:
    return json.dumps({"response": content}).encode("utf-8")


def _valid_explanation_json() -> str:
    return json.dumps(
        {
            "summary": "EVT-3 has the highest stored anomaly score.",
            "hypotheses": [
                "Possible response-time spike in synthetic event EVT-3."
            ],
            "recommendations": [
                "Inspect EVT-3's stored telemetry values."
            ],
        }
    )


def _make_client(response_content: str, captured: dict | None = None) -> OllamaClient:
    def transport(request: urllib.request.Request, timeout: float) -> bytes:
        if captured is not None:
            captured["url"] = request.full_url
            captured["timeout"] = timeout
            captured["method"] = request.get_method()
            captured["content_type"] = request.get_header("Content-type")
            captured["payload"] = json.loads(request.data.decode("utf-8"))
        return _response_body(response_content)

    return OllamaClient(
        model="local-test-model",
        timeout_seconds=15.0,
        transport=transport,
    )


def test_build_explanation_evidence_selects_top_anomalies_and_summary(
    tmp_path: Path,
) -> None:
    database = _make_evidence_database(tmp_path)

    evidence = build_explanation_evidence(
        database, "llm-run", max_anomalies=2
    )

    assert evidence.model_run.run_id == "llm-run"
    assert evidence.model_run.training_row_count == 2
    assert evidence.model_run.prediction_count == 4
    assert evidence.model_run.predicted_anomaly_count == 3
    assert evidence.selected_anomaly_count == 2
    assert [item.event_id for item in evidence.anomalies] == [
        "EVT-3",
        "EVT-4",
    ]
    assert [item.anomaly_score for item in evidence.anomalies] == [
        0.95,
        0.8,
    ]
    first = evidence.anomalies[0]
    assert first.timestamp == "2026-01-01T00:03:00Z"
    assert first.response_time_ms == 900.0
    assert first.error_count == 5
    assert first.request_volume == 600
    assert first.cpu_utilization_pct == 85.0
    assert first.memory_utilization_pct == 75.0

    summary = evidence.telemetry_summary
    assert summary.event_count == 4
    assert summary.average_response_time_ms == pytest.approx(412.5)
    assert summary.average_error_count == pytest.approx(2.0)
    assert summary.average_request_volume == pytest.approx(575.0)
    assert summary.average_cpu_utilization_pct == pytest.approx(48.75)
    assert summary.average_memory_utilization_pct == pytest.approx(52.5)

    all_anomalies = build_explanation_evidence(
        database, "llm-run", max_anomalies=3
    )
    assert [item.event_id for item in all_anomalies.anomalies] == [
        "EVT-3",
        "EVT-4",
        "EVT-1",
    ]


def test_build_explanation_evidence_validates_arguments_without_labels(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = _make_evidence_database(tmp_path)
    predictions_before = database.fetch_model_predictions("llm-run")
    labels_before = database.fetch_labels()

    def fail_labels(self: TelemetryDatabase) -> list[GroundTruthLabel]:
        raise AssertionError("evaluation labels must not be read")

    monkeypatch.setattr(TelemetryDatabase, "fetch_labels", fail_labels)
    monkeypatch.setattr(TelemetryDatabase, "query_labels", fail_labels)

    evidence = build_explanation_evidence(database, "llm-run")
    assert evidence.selected_anomaly_count == 3

    with pytest.raises(TypeError, match="database"):
        build_explanation_evidence(object(), "llm-run")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="run_id"):
        build_explanation_evidence(database, " ")
    with pytest.raises(ValueError, match="does not exist"):
        build_explanation_evidence(database, "missing-run")
    for limit in (0, -1, True, 1.5, MAX_EXPLANATION_ANOMALY_LIMIT + 1):
        with pytest.raises(ValueError, match="max_anomalies"):
            build_explanation_evidence(
                database, "llm-run", max_anomalies=limit
            )
    assert database.fetch_model_predictions("llm-run") == predictions_before
    monkeypatch.undo()
    assert database.fetch_labels() == labels_before


def test_build_explanation_prompt_grounds_and_forbids_override(
    tmp_path: Path,
) -> None:
    database = _make_evidence_database(tmp_path)
    evidence = build_explanation_evidence(
        database, "llm-run", max_anomalies=2
    )

    prompt = build_explanation_prompt(evidence)

    assert prompt == build_explanation_prompt(evidence)
    assert "llm-run" in prompt
    assert "EVT-3" in prompt
    assert "EVT-4" in prompt
    assert "EVT-1" not in prompt
    assert "0.95" in prompt
    assert "900.0" in prompt
    assert "Do not create or alter anomaly predictions or scores." in prompt
    assert "is_anomaly" not in prompt
    assert "anomaly_type" not in prompt
    assert "latency_spike" not in prompt
    assert "error_burst" not in prompt
    assert "resource_pressure" not in prompt
    with pytest.raises(TypeError, match="evidence"):
        build_explanation_prompt(object())  # type: ignore[arg-type]


def test_ollama_client_posts_expected_local_request() -> None:
    captured: dict[str, object] = {}
    client = _make_client(_valid_explanation_json(), captured)

    response = client.generate(
        "explain these events",
        system_prompt="system safety rules",
        response_format=EXPLANATION_RESPONSE_SCHEMA,
    )

    assert response == _valid_explanation_json()
    assert captured["url"] == "http://127.0.0.1:11434/api/generate"
    assert captured["timeout"] == 15.0
    assert captured["method"] == "POST"
    assert captured["content_type"] == "application/json"
    payload = captured["payload"]
    assert payload["model"] == "local-test-model"
    assert payload["prompt"] == "explain these events"
    assert payload["system"] == "system safety rules"
    assert payload["stream"] is False
    assert payload["think"] is False
    assert payload["options"] == {"temperature": 0}
    assert payload["format"] == EXPLANATION_RESPONSE_SCHEMA


@pytest.mark.parametrize(
    ("base_url", "expected"),
    [
        ("http://localhost:11434", "http://localhost:11434"),
        ("http://127.0.0.1:11434/", "http://127.0.0.1:11434"),
        ("http://[::1]:11434", "http://[::1]:11434"),
        ("https://127.0.0.1:11434", "https://127.0.0.1:11434"),
    ],
)
def test_ollama_client_accepts_local_base_urls(
    base_url: str, expected: str
) -> None:
    client = OllamaClient(base_url=base_url)

    assert client.base_url == expected
    assert client.generate_url == f"{expected}/api/generate"


@pytest.mark.parametrize(
    "base_url",
    [
        "",
        "   ",
        "not-a-url",
        "ftp://127.0.0.1:11434",
        "http://example.com:11434",
        "http://192.168.1.20:11434",
        "http://user:pass@127.0.0.1:11434",
        "http://127.0.0.1:11434/other",
        "http://127.0.0.1:11434?x=1",
        "http://127.0.0.1:99999",
    ],
)
def test_ollama_client_rejects_non_local_or_invalid_base_urls(
    base_url: str,
) -> None:
    with pytest.raises(ValueError, match="base_url"):
        OllamaClient(base_url=base_url)


def test_ollama_client_validates_options() -> None:
    with pytest.raises(ValueError, match="model"):
        OllamaClient(model=" ")
    with pytest.raises(ValueError, match="model"):
        OllamaClient(model=123)  # type: ignore[arg-type]
    for timeout in (0, -1, True, float("nan"), float("inf"), "5"):
        with pytest.raises(ValueError, match="timeout_seconds"):
            OllamaClient(timeout_seconds=timeout)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="think"):
        OllamaClient(think="no")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="transport"):
        OllamaClient(transport="not-callable")  # type: ignore[arg-type]


def test_ollama_client_rejects_invalid_generate_arguments_before_calling() -> None:
    def unexpected_transport(
        request: urllib.request.Request, timeout: float
    ) -> bytes:
        raise AssertionError("transport must not be called")

    client = OllamaClient(transport=unexpected_transport)

    with pytest.raises(ValueError, match="prompt"):
        client.generate(" ")
    with pytest.raises(ValueError, match="system_prompt"):
        client.generate("prompt", system_prompt=" ")
    with pytest.raises(TypeError, match="response_format"):
        client.generate("prompt", response_format=[])  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (b"not json", "invalid JSON"),
        (b"\xff\xfe", "invalid JSON"),
        (b"[]", "must be an object"),
        (b"{}", "missing a non-empty 'response'"),
        (b'{"response": "   "}', "missing a non-empty 'response'"),
        (b'{"response": 42}', "missing a non-empty 'response'"),
        (b'{"error": "model missing"}', "returned an error"),
    ],
)
def test_ollama_client_rejects_malformed_responses(
    body: bytes, message: str
) -> None:
    client = OllamaClient(transport=lambda request, timeout: body)

    with pytest.raises(OllamaResponseError, match=message):
        client.generate("prompt")


def test_ollama_client_rejects_non_bytes_response() -> None:
    client = OllamaClient(
        transport=lambda request, timeout: "text"  # type: ignore[return-value]
    )

    with pytest.raises(OllamaResponseError, match="not bytes"):
        client.generate("prompt")


@pytest.mark.parametrize(
    ("error_factory", "expected_error", "message"),
    [
        (lambda: TimeoutError("slow"), OllamaTimeoutError, "timed out"),
        (
            lambda: ConnectionRefusedError("refused"),
            OllamaUnavailableError,
            "Could not reach local Ollama",
        ),
        (
            lambda: OSError("network down"),
            OllamaUnavailableError,
            "Could not reach local Ollama",
        ),
        (
            lambda: urllib.error.URLError(TimeoutError("slow")),
            OllamaTimeoutError,
            "timed out",
        ),
        (
            lambda: urllib.error.URLError("down"),
            OllamaUnavailableError,
            "Could not reach local Ollama",
        ),
    ],
)
def test_ollama_client_maps_transport_failures(
    error_factory: object, expected_error: type[Exception], message: str
) -> None:
    def transport(
        request: urllib.request.Request, timeout: float
    ) -> bytes:
        raise error_factory()  # type: ignore[operator]

    client = OllamaClient(timeout_seconds=2.5, transport=transport)

    with pytest.raises(expected_error, match=message):
        client.generate("prompt")


def test_ollama_client_maps_http_errors() -> None:
    def transport(
        request: urllib.request.Request, timeout: float
    ) -> bytes:
        raise urllib.error.HTTPError(
            request.full_url,
            404,
            "Not Found",
            {},
            io.BytesIO(b'{"error": "model not found"}'),
        )

    client = OllamaClient(transport=transport)

    with pytest.raises(
        OllamaResponseError,
        match="HTTP 404: model not found",
    ):
        client.generate("prompt")


def test_ollama_client_default_transport_uses_urllib(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    class FakeResponse:
        def __enter__(self) -> FakeResponse:
            return self

        def __exit__(self, *args: object) -> bool:
            return False

        def read(self) -> bytes:
            return b'{"response": "local reply"}'

    def fake_urlopen(
        request: urllib.request.Request, timeout: float
    ) -> FakeResponse:
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    client = OllamaClient(model="test-model", timeout_seconds=3)

    assert client.generate("hello") == "local reply"
    assert captured["url"] == "http://127.0.0.1:11434/api/generate"
    assert captured["timeout"] == 3.0
    assert captured["payload"]["model"] == "test-model"


@pytest.mark.parametrize(
    "content",
    [
        "",
        "   ",
        "not json",
        "[]",
        '{"hypotheses": [], "recommendations": []}',
        (
            '{"summary": "s", "hypotheses": [], '
            '"recommendations": [], "extra": 1}'
        ),
        '{"summary": " ", "hypotheses": [], "recommendations": []}',
        '{"summary": 1, "hypotheses": [], "recommendations": []}',
        '{"summary": "s", "hypotheses": "x", "recommendations": []}',
        '{"summary": "s", "hypotheses": [1], "recommendations": []}',
        '{"summary": "s", "hypotheses": [" "], "recommendations": []}',
        '{"summary": "s", "hypotheses": [], "recommendations": {}}',
        '{"summary": "s", "hypotheses": [], "recommendations": [null]}',
    ],
)
def test_parse_explanation_response_rejects_invalid_content(
    tmp_path: Path, content: str
) -> None:
    database = _make_evidence_database(tmp_path)
    evidence = build_explanation_evidence(database, "llm-run")

    with pytest.raises(OllamaResponseError):
        parse_explanation_response(
            content,
            run_id="llm-run",
            model="local-test-model",
            evidence=evidence,
        )


def test_explain_stored_run_grounds_prompt_and_preserves_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = _make_evidence_database(tmp_path)
    predictions_before = database.fetch_model_predictions("llm-run")
    labels_before = database.fetch_labels()
    captured: dict[str, object] = {}
    client = _make_client(_valid_explanation_json(), captured)

    def fail_labels(self: TelemetryDatabase) -> list[GroundTruthLabel]:
        raise AssertionError("evaluation labels must not be read")

    monkeypatch.setattr(TelemetryDatabase, "fetch_labels", fail_labels)
    monkeypatch.setattr(TelemetryDatabase, "query_labels", fail_labels)

    result = explain_stored_run(
        database,
        "llm-run",
        client=client,
        max_anomalies=2,
    )

    assert isinstance(result, GroundedExplanation)
    assert result.run_id == "llm-run"
    assert result.model == "local-test-model"
    assert result.summary == (
        "EVT-3 has the highest stored anomaly score."
    )
    assert result.hypotheses == (
        "Possible response-time spike in synthetic event EVT-3.",
    )
    assert result.recommendations == (
        "Inspect EVT-3's stored telemetry values.",
    )
    assert result.evidence == build_explanation_evidence(
        database, "llm-run", max_anomalies=2
    )
    assert result.evidence.selected_anomaly_count == 2
    assert [item.event_id for item in result.evidence.anomalies] == [
        "EVT-3",
        "EVT-4",
    ]

    payload = captured["payload"]
    assert payload["model"] == "local-test-model"
    assert payload["system"] == EXPLANATION_SYSTEM_PROMPT
    assert payload["format"] == EXPLANATION_RESPONSE_SCHEMA
    prompt = payload["prompt"]
    assert "EVT-3" in prompt
    assert "EVT-4" in prompt
    assert "EVT-1" not in prompt
    assert "is_anomaly" not in prompt
    assert "anomaly_type" not in prompt
    assert "latency_spike" not in prompt
    assert "resource_pressure" not in prompt
    assert database.fetch_model_predictions("llm-run") == predictions_before
    monkeypatch.undo()
    assert database.fetch_labels() == labels_before
    assert database.count_model_runs() == 1
    assert database.count_events() == 4
    assert database.count_labels() == 4


def test_explain_stored_run_accepts_empty_hypotheses_and_recommendations(
    tmp_path: Path,
) -> None:
    database = _make_evidence_database(tmp_path)
    content = json.dumps(
        {
            "summary": "Only one detected anomaly is shown.",
            "hypotheses": [],
            "recommendations": [],
        }
    )
    client = _make_client(content)

    result = explain_stored_run(database, "llm-run", client=client)

    assert result.hypotheses == ()
    assert result.recommendations == ()


def test_explain_stored_run_requires_predicted_anomalies(
    tmp_path: Path,
) -> None:
    database = _make_no_anomaly_database(tmp_path)

    evidence = build_explanation_evidence(database, "calm-run")
    assert evidence.anomalies == ()
    assert evidence.selected_anomaly_count == 0
    assert evidence.model_run.predicted_anomaly_count == 0

    def unexpected_transport(
        request: urllib.request.Request, timeout: float
    ) -> bytes:
        raise AssertionError("Ollama must not be called without anomalies")

    with pytest.raises(ValueError, match="no predicted anomalies"):
        explain_stored_run(
            database,
            "calm-run",
            client=OllamaClient(transport=unexpected_transport),
        )


def test_explain_stored_run_validates_inputs_and_surfaces_unavailable(
    tmp_path: Path,
) -> None:
    database = _make_evidence_database(tmp_path)

    with pytest.raises(TypeError, match="database"):
        explain_stored_run(object(), "llm-run")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="client"):
        explain_stored_run(
            database, "llm-run", client=object()  # type: ignore[arg-type]
        )
    with pytest.raises(ValueError, match="max_anomalies"):
        explain_stored_run(
            database, "llm-run", max_anomalies=0
        )
    with pytest.raises(ValueError, match="does not exist"):
        explain_stored_run(database, "missing-run")

    def refused(
        request: urllib.request.Request, timeout: float
    ) -> bytes:
        raise ConnectionRefusedError("connection refused")

    client = OllamaClient(transport=refused)
    with pytest.raises(
        OllamaUnavailableError, match="Could not reach local Ollama"
    ):
        explain_stored_run(database, "llm-run", client=client)


def test_explanation_models_validate_fields(tmp_path: Path) -> None:
    database = _make_evidence_database(tmp_path)
    evidence = build_explanation_evidence(database, "llm-run")
    valid = GroundedExplanation(
        run_id="llm-run",
        model="local-model",
        summary="Grounded summary.",
        hypotheses=("Possible hypothesis.",),
        recommendations=("Suggested check.",),
        evidence=evidence,
    )
    assert valid.run_id == "llm-run"

    with pytest.raises(ValueError, match="run_id"):
        replace(valid, run_id="other-run")
    with pytest.raises(ValueError, match="model"):
        replace(valid, model=" ")
    with pytest.raises(ValueError, match="summary"):
        replace(valid, summary=" ")
    with pytest.raises(TypeError, match="hypotheses"):
        replace(valid, hypotheses=["list"])  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="hypotheses"):
        replace(valid, hypotheses=(" ",))
    with pytest.raises(ValueError, match="recommendations"):
        replace(valid, recommendations=("",))

    anomaly = evidence.anomalies[0]
    with pytest.raises(ValueError, match="response_time_ms"):
        replace(anomaly, response_time_ms=0.0)
    with pytest.raises(ValueError, match="cpu_utilization_pct"):
        replace(anomaly, cpu_utilization_pct=101.0)
    with pytest.raises(ValueError, match="error_count"):
        replace(anomaly, error_count=-1)
    with pytest.raises(ValueError, match="anomaly_score"):
        replace(anomaly, anomaly_score=float("nan"))
    with pytest.raises(ValueError, match="average_cpu_utilization_pct"):
        TelemetrySummary(1, 1.0, 0.0, 1.0, 101.0, 10.0)
    with pytest.raises(TypeError, match="anomalies"):
        ExplanationEvidence(
            evidence.model_run,
            evidence.telemetry_summary,
            [anomaly],  # type: ignore[arg-type]
        )
    with pytest.raises(ValueError, match="unique"):
        ExplanationEvidence(
            evidence.model_run,
            evidence.telemetry_summary,
            (anomaly, anomaly),
        )

    duplicate_id = AnomalyEvidence(
        "EVT-3",
        anomaly.timestamp,
        0.5,
        anomaly.response_time_ms,
        anomaly.error_count,
        anomaly.request_volume,
        anomaly.cpu_utilization_pct,
        anomaly.memory_utilization_pct,
    )
    with pytest.raises(ValueError, match="unique"):
        ExplanationEvidence(
            evidence.model_run,
            evidence.telemetry_summary,
            (anomaly, duplicate_id),
        )
