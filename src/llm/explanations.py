"""Grounded local-Ollama explanations for stored SentinelLens model outputs.

This module builds evidence from telemetry and stored model predictions only.
It never reads evaluation labels, changes predictions, or stores generated
explanations in SQLite. Generated text is always treated as unverified.
"""

from __future__ import annotations

import json

from src.data.generate import TelemetryEvent
from src.data.storage import StoredModelRun, TelemetryDatabase
from src.llm.client import (
    OllamaClient,
    OllamaResponseError,
)
from src.llm.models import (
    AnomalyEvidence,
    ExplanationEvidence,
    GroundedExplanation,
    TelemetrySummary,
)
from src.llm.prompts import (
    EXPLANATION_RESPONSE_SCHEMA,
    EXPLANATION_SYSTEM_PROMPT,
    build_explanation_prompt,
)

DEFAULT_EXPLANATION_ANOMALY_LIMIT = 5
MAX_EXPLANATION_ANOMALY_LIMIT = 20


def _validate_run_id(run_id: object) -> str:
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("run_id must be a non-empty string")
    return run_id


def _validate_max_anomalies(max_anomalies: object) -> int:
    if (
        isinstance(max_anomalies, bool)
        or not isinstance(max_anomalies, int)
        or not 1 <= max_anomalies <= MAX_EXPLANATION_ANOMALY_LIMIT
    ):
        raise ValueError(
            "max_anomalies must be an integer between 1 and "
            f"{MAX_EXPLANATION_ANOMALY_LIMIT}"
        )
    return max_anomalies


def _summarize_events(events: list[TelemetryEvent]) -> TelemetrySummary:
    """Compute transparent averages across all stored telemetry events."""
    count = len(events)
    if count == 0:
        return TelemetrySummary(
            event_count=0,
            average_response_time_ms=0.0,
            average_error_count=0.0,
            average_request_volume=0.0,
            average_cpu_utilization_pct=0.0,
            average_memory_utilization_pct=0.0,
        )
    return TelemetrySummary(
        event_count=count,
        average_response_time_ms=round(
            sum(event.response_time_ms for event in events) / count, 4
        ),
        average_error_count=round(
            sum(event.error_count for event in events) / count, 4
        ),
        average_request_volume=round(
            sum(event.request_volume for event in events) / count, 4
        ),
        average_cpu_utilization_pct=round(
            sum(event.cpu_utilization_pct for event in events) / count, 4
        ),
        average_memory_utilization_pct=round(
            sum(event.memory_utilization_pct for event in events) / count,
            4,
        ),
    )


def build_explanation_evidence(
    database: TelemetryDatabase,
    run_id: str,
    *,
    max_anomalies: int = DEFAULT_EXPLANATION_ANOMALY_LIMIT,
) -> ExplanationEvidence:
    """Build exact grounding evidence for one stored model run.

    Detected anomalies are ordered by descending stored anomaly score (event ID
    as a deterministic tie-breaker), and at most ``max_anomalies`` are included.
    Only stored telemetry and model outputs are read; evaluation labels are
    never queried, and the database is not modified.
    """
    if not isinstance(database, TelemetryDatabase):
        raise TypeError("database must be a TelemetryDatabase")
    validated_run_id = _validate_run_id(run_id)
    limit = _validate_max_anomalies(max_anomalies)

    model_run = database.get_model_run(validated_run_id)
    if model_run is None:
        raise ValueError(
            f"model run {validated_run_id!r} does not exist"
        )
    predictions = database.fetch_model_predictions(validated_run_id)
    events = database.fetch_events()

    anomalous_predictions = [
        prediction
        for prediction in predictions
        if prediction.predicted_anomaly
    ]
    if model_run.prediction_count != len(predictions):
        raise ValueError(
            f"model run {validated_run_id!r} prediction count is "
            "inconsistent with stored predictions"
        )
    if model_run.predicted_anomaly_count != len(anomalous_predictions):
        raise ValueError(
            f"model run {validated_run_id!r} predicted anomaly count is "
            "inconsistent with stored predictions"
        )

    event_by_id = {event.event_id: event for event in events}
    anomalous_predictions.sort(
        key=lambda prediction: (
            -prediction.anomaly_score,
            prediction.event_id,
        )
    )
    selected = anomalous_predictions[:limit]
    anomaly_evidence: list[AnomalyEvidence] = []
    for prediction in selected:
        event = event_by_id.get(prediction.event_id)
        if event is None:
            raise ValueError(
                f"prediction {prediction.event_id!r} references a missing "
                "telemetry event"
            )
        anomaly_evidence.append(
            AnomalyEvidence(
                event_id=event.event_id,
                timestamp=event.timestamp,
                anomaly_score=prediction.anomaly_score,
                response_time_ms=event.response_time_ms,
                error_count=event.error_count,
                request_volume=event.request_volume,
                cpu_utilization_pct=event.cpu_utilization_pct,
                memory_utilization_pct=event.memory_utilization_pct,
            )
        )

    return ExplanationEvidence(
        model_run=model_run,
        telemetry_summary=_summarize_events(events),
        anomalies=tuple(anomaly_evidence),
    )


def parse_explanation_response(
    content: str,
    *,
    run_id: str,
    model: str,
    evidence: ExplanationEvidence,
) -> GroundedExplanation:
    """Parse and strictly validate the model's structured JSON response."""
    if not isinstance(content, str) or not content.strip():
        raise OllamaResponseError(
            "Ollama returned an empty explanation response"
        )
    try:
        decoded = json.loads(content)
    except json.JSONDecodeError as exc:
        raise OllamaResponseError(
            f"Ollama explanation response was not valid JSON: {exc.msg}"
        ) from exc
    if not isinstance(decoded, dict):
        raise OllamaResponseError(
            "Ollama explanation response JSON must be an object"
        )
    expected_keys = {"summary", "hypotheses", "recommendations"}
    actual_keys = set(decoded)
    missing = sorted(expected_keys - actual_keys)
    unexpected = sorted(actual_keys - expected_keys)
    if missing or unexpected:
        details: list[str] = []
        if missing:
            details.append("missing keys: " + ", ".join(missing))
        if unexpected:
            details.append("unexpected keys: " + ", ".join(unexpected))
        raise OllamaResponseError(
            "Ollama explanation JSON has invalid keys ("
            + "; ".join(details)
            + ")"
        )

    summary = decoded["summary"]
    if not isinstance(summary, str) or not summary.strip():
        raise OllamaResponseError(
            "Ollama explanation summary must be a non-empty string"
        )

    def _string_list(key: str) -> tuple[str, ...]:
        raw_items = decoded[key]
        if not isinstance(raw_items, list):
            raise OllamaResponseError(
                f"Ollama explanation {key} must be a list of strings"
            )
        items: list[str] = []
        for index, item in enumerate(raw_items):
            if not isinstance(item, str) or not item.strip():
                raise OllamaResponseError(
                    f"Ollama explanation {key}[{index}] must be a "
                    "non-empty string"
                )
            items.append(item.strip())
        return tuple(items)

    return GroundedExplanation(
        run_id=_validate_run_id(run_id),
        model=model,
        summary=summary.strip(),
        hypotheses=_string_list("hypotheses"),
        recommendations=_string_list("recommendations"),
        evidence=evidence,
    )


def explain_stored_run(
    database: TelemetryDatabase,
    run_id: str,
    *,
    client: OllamaClient | None = None,
    max_anomalies: int = DEFAULT_EXPLANATION_ANOMALY_LIMIT,
) -> GroundedExplanation:
    """Generate an unverified explanation for one stored model run.

    The stored run's predicted anomalies, scores, telemetry, and predictions
    are never modified. Evaluation labels are never read. Ollama failures
    propagate as specific :class:`OllamaError` subclasses for graceful display.
    """
    if client is not None and not isinstance(client, OllamaClient):
        raise TypeError("client must be an OllamaClient or None")
    if client is None:
        client = OllamaClient()
    evidence = build_explanation_evidence(
        database,
        run_id,
        max_anomalies=max_anomalies,
    )
    if not evidence.anomalies:
        raise ValueError(
            f"model run {evidence.model_run.run_id!r} has no predicted "
            "anomalies to explain"
        )
    prompt = build_explanation_prompt(evidence)
    content = client.generate(
        prompt,
        system_prompt=EXPLANATION_SYSTEM_PROMPT,
        response_format=EXPLANATION_RESPONSE_SCHEMA,
    )
    return parse_explanation_response(
        content,
        run_id=evidence.model_run.run_id,
        model=client.model,
        evidence=evidence,
    )


__all__ = [
    "DEFAULT_EXPLANATION_ANOMALY_LIMIT",
    "MAX_EXPLANATION_ANOMALY_LIMIT",
    "build_explanation_evidence",
    "explain_stored_run",
    "parse_explanation_response",
]
