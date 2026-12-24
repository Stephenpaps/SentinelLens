"""Grounded prompt construction for local Ollama explanations.

The prompt supplies exact stored telemetry values and model outputs. It never
supplies evaluation labels, and it explicitly forbids the model from creating
or overriding anomaly predictions.
"""

from __future__ import annotations

import json

from src.llm.models import AnomalyEvidence, ExplanationEvidence

EXPLANATION_SYSTEM_PROMPT = """\
You are a local explanation assistant for SentinelLens, a synthetic \
telemetry software QA monitoring project. The Isolation Forest model has \
already detected anomalies and produced anomaly scores. You explain the \
supplied evidence only.

Rules:
- Never generate, change, re-rank, or override anomaly predictions or scores.
- Use only the exact event IDs, timestamps, telemetry values, and anomaly \
scores in the supplied evidence.
- Do not invent events, measurements, scores, labels, metrics, or causes.
- Clearly separate observations from possible hypotheses. Phrase possible \
causes as hypotheses, not confirmed facts.
- Make recommendations suggestions for human verification, not guaranteed \
fixes.
- The telemetry is synthetic. Do not claim a hypothesis is a verified defect \
or confirmed root cause.
- Return JSON only with the keys: summary (string), hypotheses (array of \
strings), recommendations (array of strings).
"""

EXPLANATION_RESPONSE_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "hypotheses": {
            "type": "array",
            "items": {"type": "string"},
        },
        "recommendations": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
    "required": ["summary", "hypotheses", "recommendations"],
    "additionalProperties": False,
}


def _anomaly_payload(rank: int, anomaly: AnomalyEvidence) -> dict[str, object]:
    """Return exact telemetry and ML evidence for one anomaly."""
    return {
        "rank": rank,
        "event_id": anomaly.event_id,
        "timestamp": anomaly.timestamp,
        "model_predicted_anomaly": True,
        "anomaly_score": anomaly.anomaly_score,
        "telemetry": {
            "response_time_ms": anomaly.response_time_ms,
            "error_count": anomaly.error_count,
            "request_volume": anomaly.request_volume,
            "cpu_utilization_pct": anomaly.cpu_utilization_pct,
            "memory_utilization_pct": anomaly.memory_utilization_pct,
        },
    }


def _evidence_payload(evidence: ExplanationEvidence) -> dict[str, object]:
    """Return a deterministic JSON-serializable evidence payload."""
    run = evidence.model_run
    summary = evidence.telemetry_summary
    return {
        "model_run": {
            "run_id": run.run_id,
            "created_at": run.created_at,
            "model_type": run.model_type,
            "feature_names": list(run.feature_names),
            "n_estimators": run.n_estimators,
            "max_samples": run.max_samples,
            "contamination": run.contamination,
            "random_state": run.random_state,
            "training_row_count": run.training_row_count,
            "prediction_count": run.prediction_count,
            "predicted_anomaly_count": run.predicted_anomaly_count,
        },
        "stored_telemetry_summary_all_events": {
            "event_count": summary.event_count,
            "average_response_time_ms": summary.average_response_time_ms,
            "average_error_count": summary.average_error_count,
            "average_request_volume": summary.average_request_volume,
            "average_cpu_utilization_pct": (
                summary.average_cpu_utilization_pct
            ),
            "average_memory_utilization_pct": (
                summary.average_memory_utilization_pct
            ),
        },
        "explanation_scope": {
            "selected_predicted_anomalies": (
                evidence.selected_anomaly_count
            ),
            "total_predicted_anomalies": run.predicted_anomaly_count,
        },
        "detected_anomalies": [
            _anomaly_payload(rank, anomaly)
            for rank, anomaly in enumerate(evidence.anomalies, start=1)
        ],
    }


def build_explanation_prompt(evidence: ExplanationEvidence) -> str:
    """Build a deterministic, evidence-grounded prompt for Ollama.

    Only the supplied evidence is included; evaluation labels are never
    queried or rendered.
    """
    if not isinstance(evidence, ExplanationEvidence):
        raise TypeError("evidence must be an ExplanationEvidence")
    evidence_json = json.dumps(
        _evidence_payload(evidence),
        indent=2,
        sort_keys=True,
        allow_nan=False,
    )
    return (
        "Explain the model-detected anomalies below using only the evidence.\n\n"
        "Important boundaries:\n"
        "1. Treat the evidence as fixed observed data.\n"
        "2. Do not create or alter anomaly predictions or scores.\n"
        "3. Separate observed patterns from possible hypotheses.\n"
        "4. State recommendations as checks for a human reviewer.\n"
        "5. Return only JSON with the keys summary, hypotheses, and "
        "recommendations.\n\n"
        "EVIDENCE (JSON):\n"
        f"{evidence_json}\n"
    )


__all__ = [
    "EXPLANATION_RESPONSE_SCHEMA",
    "EXPLANATION_SYSTEM_PROMPT",
    "build_explanation_prompt",
]
