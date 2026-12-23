"""Isolation Forest training for SentinelLens telemetry features.

This module fits a scikit-learn :class:`~sklearn.ensemble.IsolationForest` on a
validated :class:`~src.features.engineering.FeatureMatrix` and generates
event-aligned anomaly predictions and scores. It does not read evaluation labels,
compute evaluation metrics, or persist model artifacts; those responsibilities
belong to later tasks.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from sklearn.ensemble import IsolationForest
from sklearn.utils.validation import check_is_fitted

from src.features.engineering import APPROVED_FEATURE_COLUMNS, FeatureMatrix

_MAX_RANDOM_STATE = 2**32


@dataclass(frozen=True, slots=True)
class IsolationForestConfig:
    """Validated configuration for training an Isolation Forest.

    ``contamination="auto"`` avoids assuming an anomaly rate. If a numeric
    value is supplied it must be in ``(0, 0.5]`` to match scikit-learn's
    accepted range.
    """

    n_estimators: int = 100
    max_samples: int | float | Literal["auto"] = "auto"
    contamination: float | Literal["auto"] = "auto"
    random_state: int = 42

    def __post_init__(self) -> None:
        if (
            isinstance(self.n_estimators, bool)
            or not isinstance(self.n_estimators, int)
            or self.n_estimators < 1
        ):
            raise ValueError("n_estimators must be an integer greater than or equal to 1")

        if isinstance(self.max_samples, str):
            if self.max_samples != "auto":
                raise ValueError(
                    "max_samples must be 'auto', a positive integer, or a float in (0, 1]"
                )
        elif isinstance(self.max_samples, bool):
            raise ValueError(
                "max_samples must be 'auto', a positive integer, or a float in (0, 1]"
            )
        elif isinstance(self.max_samples, int):
            if self.max_samples < 1:
                raise ValueError("max_samples must be at least 1 when given as an integer")
        elif isinstance(self.max_samples, float):
            if not math.isfinite(self.max_samples) or not 0.0 < self.max_samples <= 1.0:
                raise ValueError(
                    "max_samples must be a finite float in (0, 1] when given as a float"
                )
        else:
            raise ValueError(
                "max_samples must be 'auto', a positive integer, or a float in (0, 1]"
            )

        if isinstance(self.contamination, str):
            if self.contamination != "auto":
                raise ValueError("contamination must be 'auto' or a float in (0, 0.5]")
        elif isinstance(self.contamination, bool) or not isinstance(
            self.contamination, (int, float)
        ):
            raise ValueError("contamination must be 'auto' or a float in (0, 0.5]")
        else:
            contamination = float(self.contamination)
            if (
                not math.isfinite(contamination)
                or not 0.0 < contamination <= 0.5
            ):
                raise ValueError(
                    "contamination must be a finite float in (0, 0.5]"
                )

        if (
            isinstance(self.random_state, bool)
            or not isinstance(self.random_state, int)
            or not 0 <= self.random_state < _MAX_RANDOM_STATE
        ):
            raise ValueError(
                "random_state must be an integer between 0 and 2**32 - 1"
            )


@dataclass(frozen=True, slots=True)
class TrainedIsolationForest:
    """In-memory result of fitting an Isolation Forest.

    The wrapper records the model configuration and feature order alongside the
    fitted scikit-learn estimator. The estimator itself should be treated as
    read-only after training.
    """

    estimator: IsolationForest
    feature_names: tuple[str, ...]
    config: IsolationForestConfig
    training_row_count: int

    def __post_init__(self) -> None:
        if self.feature_names != APPROVED_FEATURE_COLUMNS:
            raise ValueError(
                "feature_names must match APPROVED_FEATURE_COLUMNS exactly"
            )
        if not isinstance(self.estimator, IsolationForest):
            raise TypeError("estimator must be an IsolationForest")
        check_is_fitted(self.estimator, attributes=["estimators_"])
        if self.training_row_count < 1:
            raise ValueError("training_row_count must be at least 1")


def train_isolation_forest(
    matrix: FeatureMatrix,
    config: IsolationForestConfig | None = None,
) -> TrainedIsolationForest:
    """Fit an Isolation Forest on a validated telemetry feature matrix.

    Only the approved features in ``matrix`` are used. Evaluation labels are
    not accepted by this API and are never accessed. The source matrix is not
    modified, and the fitted model remains in memory only.
    """
    if not isinstance(matrix, FeatureMatrix):
        raise TypeError("matrix must be a FeatureMatrix")
    if config is None:
        config = IsolationForestConfig()
    elif not isinstance(config, IsolationForestConfig):
        raise TypeError("config must be an IsolationForestConfig or None")
    if matrix.row_count < 2:
        raise ValueError("training requires at least 2 feature rows")
    if isinstance(config.max_samples, int) and config.max_samples > matrix.row_count:
        raise ValueError(
            "max_samples must not exceed the number of training rows "
            f"({matrix.row_count})"
        )

    estimator = IsolationForest(
        n_estimators=config.n_estimators,
        max_samples=config.max_samples,
        contamination=config.contamination,
        random_state=config.random_state,
        n_jobs=1,
    )
    estimator.fit(matrix.rows)
    return TrainedIsolationForest(
        estimator=estimator,
        feature_names=matrix.feature_names,
        config=config,
        training_row_count=matrix.row_count,
    )


@dataclass(frozen=True, slots=True)
class PredictionResult:
    """Immutable per-event anomaly predictions and scores.

    ``event_ids`` preserves the source row mapping. ``predicted_anomalies``
    contains ``True`` where the model predicts an outlier (scikit-learn label
    ``-1``). ``anomaly_scores`` are the negated scikit-learn ``score_samples``
    values, so a higher score means the event is more anomalous.
    """

    event_ids: tuple[str, ...]
    predicted_anomalies: tuple[bool, ...]
    anomaly_scores: tuple[float, ...]

    def __post_init__(self) -> None:
        lengths = {
            len(self.event_ids),
            len(self.predicted_anomalies),
            len(self.anomaly_scores),
        }
        if len(lengths) != 1:
            raise ValueError(
                "event_ids, predicted_anomalies, and anomaly_scores "
                "must have the same length"
            )
        for index, event_id in enumerate(self.event_ids):
            if not isinstance(event_id, str) or not event_id.strip():
                raise ValueError(
                    f"event_ids[{index}] must be a non-empty string"
                )
        if len(set(self.event_ids)) != len(self.event_ids):
            raise ValueError("event_ids must be unique")
        for index, predicted in enumerate(self.predicted_anomalies):
            if not isinstance(predicted, bool):
                raise ValueError(
                    f"predicted_anomalies[{index}] must be a bool"
                )
        for index, score in enumerate(self.anomaly_scores):
            if isinstance(score, bool) or not isinstance(score, (int, float)):
                raise ValueError(
                    f"anomaly_scores[{index}] must be a number"
                )
            try:
                number = float(score)
            except OverflowError:
                raise ValueError(
                    f"anomaly_scores[{index}] must be finite"
                ) from None
            if not math.isfinite(number):
                raise ValueError(
                    f"anomaly_scores[{index}] must be finite"
                )

    @property
    def row_count(self) -> int:
        """Return the number of predicted events."""
        return len(self.event_ids)


def predict_isolation_forest(
    model: TrainedIsolationForest,
    matrix: FeatureMatrix,
) -> PredictionResult:
    """Generate anomaly predictions and scores for a feature matrix.

    Predictions and scores are aligned with ``matrix.event_ids``. An empty
    matrix returns an empty result. Evaluation labels are not accepted or
    accessed, and no model state is persisted or modified beyond normal
    read-only inference.
    """
    if not isinstance(model, TrainedIsolationForest):
        raise TypeError("model must be a TrainedIsolationForest")
    if not isinstance(matrix, FeatureMatrix):
        raise TypeError("matrix must be a FeatureMatrix")
    if matrix.feature_names != model.feature_names:
        raise ValueError(
            "matrix feature names must match the trained model feature names"
        )
    if matrix.row_count == 0:
        return PredictionResult(
            event_ids=(),
            predicted_anomalies=(),
            anomaly_scores=(),
        )

    predictions = model.estimator.predict(matrix.rows)
    raw_scores = model.estimator.score_samples(matrix.rows)
    return PredictionResult(
        event_ids=matrix.event_ids,
        predicted_anomalies=tuple(bool(value == -1) for value in predictions),
        anomaly_scores=tuple(float(-value) for value in raw_scores),
    )


__all__ = [
    "IsolationForestConfig",
    "PredictionResult",
    "TrainedIsolationForest",
    "predict_isolation_forest",
    "train_isolation_forest",
]
