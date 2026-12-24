"""Evaluation metrics for SentinelLens anomaly predictions.

Ground-truth labels are used here only to score predictions after they have
been generated. Nothing in this module mutates telemetry, model runs, or
predictions, and no training or prediction code imports this module.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass

from src.data.generate import GroundTruthLabel
from src.data.storage import ModelPrediction, TelemetryDatabase


def _validate_event_id(value: object, name: str = "event_id") -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")


def _validate_score(value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("anomaly_score must be a finite number")
    try:
        score = float(value)
    except OverflowError:
        raise ValueError("anomaly_score must be a finite number") from None
    if not math.isfinite(score):
        raise ValueError("anomaly_score must be a finite number")


@dataclass(frozen=True, slots=True)
class EvaluationMismatch:
    """One false positive or false negative evaluation case."""

    event_id: str
    predicted_anomaly: bool
    anomaly_score: float
    actual_anomaly: bool
    anomaly_type: str

    def __post_init__(self) -> None:
        _validate_event_id(self.event_id)
        if not isinstance(self.predicted_anomaly, bool):
            raise ValueError("predicted_anomaly must be a bool")
        if not isinstance(self.actual_anomaly, bool):
            raise ValueError("actual_anomaly must be a bool")
        _validate_score(self.anomaly_score)
        if not isinstance(self.anomaly_type, str) or not self.anomaly_type.strip():
            raise ValueError("anomaly_type must be a non-empty string")


@dataclass(frozen=True, slots=True)
class EvaluationReport:
    """Immutable evaluation metrics and mismatch details for one model run.

    Counts are computed over predictions that have a matching stored
    ground-truth label. ``missing_label_count`` records predictions excluded for
    lack of a label; ``ignored_label_count`` records labels for events the model
    did not predict. Undefined precision, recall, or F1 values are ``None``
    rather than fabricated numbers.
    """

    run_id: str | None
    prediction_count: int
    evaluated_count: int
    missing_label_count: int
    ignored_label_count: int
    true_positive_count: int
    true_negative_count: int
    false_positive_count: int
    false_negative_count: int
    precision: float | None
    recall: float | None
    f1_score: float | None
    false_positives: tuple[EvaluationMismatch, ...]
    false_negatives: tuple[EvaluationMismatch, ...]

    def __post_init__(self) -> None:
        if self.run_id is not None:
            _validate_event_id(self.run_id, "run_id")
        count_names = (
            "prediction_count",
            "evaluated_count",
            "missing_label_count",
            "ignored_label_count",
            "true_positive_count",
            "true_negative_count",
            "false_positive_count",
            "false_negative_count",
        )
        for name in count_names:
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        if self.prediction_count != self.evaluated_count + self.missing_label_count:
            raise ValueError(
                "prediction_count must equal evaluated_count plus "
                "missing_label_count"
            )
        if self.evaluated_count != (
            self.true_positive_count
            + self.true_negative_count
            + self.false_positive_count
            + self.false_negative_count
        ):
            raise ValueError(
                "evaluated_count must equal the sum of confusion-matrix counts"
            )
        if self.false_positive_count != len(self.false_positives):
            raise ValueError(
                "false_positive_count must match the number of false positives"
            )
        if self.false_negative_count != len(self.false_negatives):
            raise ValueError(
                "false_negative_count must match the number of false negatives"
            )
        for name in ("precision", "recall", "f1_score"):
            value = getattr(self, name)
            if value is None:
                continue
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(float(value))
                or not 0.0 <= float(value) <= 1.0
            ):
                raise ValueError(
                    f"{name} must be a finite number between 0 and 1 or None"
                )
        for mismatch in self.false_positives:
            if mismatch.predicted_anomaly is not True:
                raise ValueError("false positives must be predicted anomalies")
            if mismatch.actual_anomaly is not False:
                raise ValueError("false positives must have normal labels")
        for mismatch in self.false_negatives:
            if mismatch.predicted_anomaly is not False:
                raise ValueError("false negatives must be predicted normal")
            if mismatch.actual_anomaly is not True:
                raise ValueError("false negatives must have anomaly labels")


def _safe_ratio(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return numerator / denominator


def evaluate_model_predictions(
    predictions: Iterable[ModelPrediction],
    labels: Iterable[GroundTruthLabel],
    *,
    run_id: str | None = None,
) -> EvaluationReport:
    """Compare model predictions with separate ground-truth labels.

    Predictions and labels are aligned by event ID. Predictions without a
    matching label are excluded and counted as ``missing_label_count``; labels
    for events that were not predicted are excluded and counted as
    ``ignored_label_count``. Metrics are computed only once, at evaluation time,
    and never feed back into training or prediction.
    """
    if run_id is not None:
        _validate_event_id(run_id, "run_id")

    prediction_rows = tuple(predictions)
    prediction_map: dict[str, ModelPrediction] = {}
    for index, prediction in enumerate(prediction_rows):
        if not isinstance(prediction, ModelPrediction):
            raise TypeError(
                f"predictions[{index}] must be a ModelPrediction"
            )
        if prediction.event_id in prediction_map:
            raise ValueError("prediction event IDs must be unique")
        prediction_map[prediction.event_id] = prediction

    label_rows = tuple(labels)
    label_map: dict[str, GroundTruthLabel] = {}
    for index, label in enumerate(label_rows):
        if not isinstance(label, GroundTruthLabel):
            raise TypeError(f"labels[{index}] must be a GroundTruthLabel")
        _validate_event_id(label.event_id, "label event_id")
        if (
            isinstance(label.is_anomaly, bool)
            or not isinstance(label.is_anomaly, int)
            or label.is_anomaly not in (0, 1)
        ):
            raise ValueError("label is_anomaly must be 0 or 1")
        if (
            not isinstance(label.anomaly_type, str)
            or not label.anomaly_type.strip()
        ):
            raise ValueError("label anomaly_type must be a non-empty string")
        if label.event_id in label_map:
            raise ValueError("label event IDs must be unique")
        label_map[label.event_id] = label

    true_positive_count = 0
    true_negative_count = 0
    false_positives: list[EvaluationMismatch] = []
    false_negatives: list[EvaluationMismatch] = []
    missing_label_count = 0

    for event_id in sorted(prediction_map):
        prediction = prediction_map[event_id]
        label = label_map.get(event_id)
        if label is None:
            missing_label_count += 1
            continue
        actual_anomaly = bool(label.is_anomaly)
        predicted_anomaly = prediction.predicted_anomaly
        if predicted_anomaly and actual_anomaly:
            true_positive_count += 1
        elif not predicted_anomaly and not actual_anomaly:
            true_negative_count += 1
        elif predicted_anomaly:
            false_positives.append(
                EvaluationMismatch(
                    event_id=event_id,
                    predicted_anomaly=True,
                    anomaly_score=prediction.anomaly_score,
                    actual_anomaly=False,
                    anomaly_type=label.anomaly_type,
                )
            )
        else:
            false_negatives.append(
                EvaluationMismatch(
                    event_id=event_id,
                    predicted_anomaly=False,
                    anomaly_score=prediction.anomaly_score,
                    actual_anomaly=True,
                    anomaly_type=label.anomaly_type,
                )
            )

    ignored_label_count = sum(
        1 for event_id in label_map if event_id not in prediction_map
    )
    evaluated_count = (
        true_positive_count
        + true_negative_count
        + len(false_positives)
        + len(false_negatives)
    )
    precision = _safe_ratio(
        true_positive_count,
        true_positive_count + len(false_positives),
    )
    recall = _safe_ratio(
        true_positive_count,
        true_positive_count + len(false_negatives),
    )
    if precision is None or recall is None:
        f1_score = None
    elif precision + recall == 0.0:
        f1_score = 0.0
    else:
        f1_score = 2.0 * precision * recall / (precision + recall)

    return EvaluationReport(
        run_id=run_id,
        prediction_count=len(prediction_rows),
        evaluated_count=evaluated_count,
        missing_label_count=missing_label_count,
        ignored_label_count=ignored_label_count,
        true_positive_count=true_positive_count,
        true_negative_count=true_negative_count,
        false_positive_count=len(false_positives),
        false_negative_count=len(false_negatives),
        precision=precision,
        recall=recall,
        f1_score=f1_score,
        false_positives=tuple(false_positives),
        false_negatives=tuple(false_negatives),
    )


def evaluate_stored_model_run(
    database: TelemetryDatabase,
    run_id: str,
) -> EvaluationReport:
    """Evaluate one stored model run against separate ground-truth labels.

    Predictions are loaded from ``model_predictions`` and labels only from
    ``evaluation_labels``. The database, telemetry, predictions, and labels are
    not modified.
    """
    if not isinstance(database, TelemetryDatabase):
        raise TypeError("database must be a TelemetryDatabase")
    _validate_event_id(run_id, "run_id")
    if database.get_model_run(run_id) is None:
        raise ValueError(f"model run {run_id!r} does not exist")
    predictions = database.fetch_model_predictions(run_id)
    labels = database.fetch_labels()
    return evaluate_model_predictions(predictions, labels, run_id=run_id)


__all__ = [
    "EvaluationMismatch",
    "EvaluationReport",
    "evaluate_model_predictions",
    "evaluate_stored_model_run",
]
