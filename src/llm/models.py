"""Immutable evidence and explanation data structures for local Ollama use.

These structures contain only observable telemetry, stored model outputs, and
unverified generated explanation text. They never contain evaluation labels
and cannot modify anomaly predictions.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from src.data.storage import StoredModelRun


def _validate_text(value: object, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")


def _validate_finite_number(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number")
    try:
        number = float(value)
    except OverflowError:
        raise ValueError(f"{name} must be a finite number") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number")
    return number


def _validate_non_negative_int(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a non-negative integer")
    return value


@dataclass(frozen=True, slots=True)
class AnomalyEvidence:
    """Exact telemetry and ML facts supplied for one predicted anomaly."""

    event_id: str
    timestamp: str
    anomaly_score: float
    response_time_ms: float
    error_count: int
    request_volume: int
    cpu_utilization_pct: float
    memory_utilization_pct: float

    def __post_init__(self) -> None:
        _validate_text(self.event_id, "event_id")
        _validate_text(self.timestamp, "timestamp")
        _validate_finite_number(self.anomaly_score, "anomaly_score")
        response_time = _validate_finite_number(
            self.response_time_ms, "response_time_ms"
        )
        if response_time <= 0.0:
            raise ValueError("response_time_ms must be greater than 0")
        _validate_non_negative_int(self.error_count, "error_count")
        _validate_non_negative_int(self.request_volume, "request_volume")
        cpu = _validate_finite_number(
            self.cpu_utilization_pct, "cpu_utilization_pct"
        )
        memory = _validate_finite_number(
            self.memory_utilization_pct, "memory_utilization_pct"
        )
        if not 0.0 <= cpu <= 100.0:
            raise ValueError(
                "cpu_utilization_pct must be between 0 and 100"
            )
        if not 0.0 <= memory <= 100.0:
            raise ValueError(
                "memory_utilization_pct must be between 0 and 100"
            )


@dataclass(frozen=True, slots=True)
class TelemetrySummary:
    """Averages computed locally across all stored telemetry events."""

    event_count: int
    average_response_time_ms: float
    average_error_count: float
    average_request_volume: float
    average_cpu_utilization_pct: float
    average_memory_utilization_pct: float

    def __post_init__(self) -> None:
        _validate_non_negative_int(self.event_count, "event_count")
        response_time = _validate_finite_number(
            self.average_response_time_ms, "average_response_time_ms"
        )
        errors = _validate_finite_number(
            self.average_error_count, "average_error_count"
        )
        requests = _validate_finite_number(
            self.average_request_volume, "average_request_volume"
        )
        cpu = _validate_finite_number(
            self.average_cpu_utilization_pct,
            "average_cpu_utilization_pct",
        )
        memory = _validate_finite_number(
            self.average_memory_utilization_pct,
            "average_memory_utilization_pct",
        )
        if response_time < 0.0 or errors < 0.0 or requests < 0.0:
            raise ValueError(
                "telemetry averages must be non-negative numbers"
            )
        if not 0.0 <= cpu <= 100.0:
            raise ValueError(
                "average_cpu_utilization_pct must be between 0 and 100"
            )
        if not 0.0 <= memory <= 100.0:
            raise ValueError(
                "average_memory_utilization_pct must be between 0 and 100"
            )


@dataclass(frozen=True, slots=True)
class ExplanationEvidence:
    """Grounding data for one stored model run's explanation."""

    model_run: StoredModelRun
    telemetry_summary: TelemetrySummary
    anomalies: tuple[AnomalyEvidence, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.model_run, StoredModelRun):
            raise TypeError("model_run must be a StoredModelRun")
        if not isinstance(self.telemetry_summary, TelemetrySummary):
            raise TypeError(
                "telemetry_summary must be a TelemetrySummary"
            )
        if not isinstance(self.anomalies, tuple):
            raise TypeError("anomalies must be a tuple of AnomalyEvidence")
        event_ids: set[str] = set()
        for index, anomaly in enumerate(self.anomalies):
            if not isinstance(anomaly, AnomalyEvidence):
                raise TypeError(
                    f"anomalies[{index}] must be an AnomalyEvidence"
                )
            if anomaly.event_id in event_ids:
                raise ValueError("anomaly event IDs must be unique")
            event_ids.add(anomaly.event_id)
        if len(self.anomalies) > self.model_run.predicted_anomaly_count:
            raise ValueError(
                "anomalies cannot exceed the run's predicted anomaly count"
            )

    @property
    def selected_anomaly_count(self) -> int:
        """Return how many detected anomalies are included as evidence."""
        return len(self.anomalies)


@dataclass(frozen=True, slots=True)
class GroundedExplanation:
    """Unverified generated explanation plus the exact evidence supplied."""

    run_id: str
    model: str
    summary: str
    hypotheses: tuple[str, ...]
    recommendations: tuple[str, ...]
    evidence: ExplanationEvidence

    def __post_init__(self) -> None:
        _validate_text(self.run_id, "run_id")
        _validate_text(self.model, "model")
        _validate_text(self.summary, "summary")
        if not isinstance(self.evidence, ExplanationEvidence):
            raise TypeError("evidence must be an ExplanationEvidence")
        if self.run_id != self.evidence.model_run.run_id:
            raise ValueError("run_id must match evidence.model_run.run_id")
        for name, items in (
            ("hypotheses", self.hypotheses),
            ("recommendations", self.recommendations),
        ):
            if not isinstance(items, tuple):
                raise TypeError(f"{name} must be a tuple of strings")
            for index, item in enumerate(items):
                _validate_text(item, f"{name}[{index}]")


__all__ = [
    "AnomalyEvidence",
    "ExplanationEvidence",
    "GroundedExplanation",
    "TelemetrySummary",
]
