"""Tests for Isolation Forest anomaly prediction and score generation."""

from __future__ import annotations

import math
from dataclasses import fields

import pytest

from src.data.generate import generate_dataset
from src.features import (
    APPROVED_FEATURE_COLUMNS,
    FeatureMatrix,
    prepare_feature_matrix,
    split_feature_matrix,
)
from src.models import (
    IsolationForestConfig,
    PredictionResult,
    TrainedIsolationForest,
    predict_isolation_forest,
    train_isolation_forest,
)


def _matrix(
    row_count: int,
    *,
    prefix: str = "EVT-T",
    offset: int = 0,
) -> FeatureMatrix:
    """Build a valid deterministic feature matrix for prediction tests."""
    return FeatureMatrix(
        feature_names=APPROVED_FEATURE_COLUMNS,
        rows=tuple(
            (
                100.0 + offset + index,
                float((offset + index) % 3),
                400 + offset + index,
                40.0,
                50.0,
            )
            for index in range(row_count)
        ),
        event_ids=tuple(
            f"{prefix}-{index:03d}" for index in range(row_count)
        ),
    )


def _trained_model(row_count: int = 60) -> TrainedIsolationForest:
    matrix = _matrix(row_count)
    return train_isolation_forest(
        matrix, IsolationForestConfig(n_estimators=20, random_state=42)
    )


def test_prediction_aligns_predictions_and_scores_with_event_ids() -> None:
    model = _trained_model()
    prediction_matrix = _matrix(8, prefix="EVT-P")
    original_matrix = _matrix(8, prefix="EVT-P")
    original_params = model.estimator.get_params()

    result = predict_isolation_forest(model, prediction_matrix)

    assert isinstance(result, PredictionResult)
    assert result.row_count == 8
    assert result.event_ids == prediction_matrix.event_ids
    assert len(result.predicted_anomalies) == 8
    assert len(result.anomaly_scores) == 8
    assert all(isinstance(value, bool) for value in result.predicted_anomalies)
    assert all(math.isfinite(score) for score in result.anomaly_scores)
    assert prediction_matrix == original_matrix
    assert model.estimator.get_params() == original_params


def test_prediction_score_convention_matches_scikit_learn_estimator() -> None:
    model = _trained_model()
    prediction_matrix = _matrix(10, prefix="EVT-S")

    result = predict_isolation_forest(model, prediction_matrix)
    expected_predictions = model.estimator.predict(prediction_matrix.rows)
    expected_scores = model.estimator.score_samples(prediction_matrix.rows)

    assert result.predicted_anomalies == tuple(
        bool(value == -1) for value in expected_predictions
    )
    assert result.anomaly_scores == tuple(
        float(-value) for value in expected_scores
    )


def test_prediction_is_reproducible() -> None:
    first_model = _trained_model()
    second_model = _trained_model()
    prediction_matrix = _matrix(12, prefix="EVT-R")

    first = predict_isolation_forest(first_model, prediction_matrix)
    repeated = predict_isolation_forest(first_model, prediction_matrix)
    retrained = predict_isolation_forest(second_model, prediction_matrix)

    assert first == repeated == retrained


def test_empty_matrix_returns_empty_prediction_result() -> None:
    model = _trained_model()
    empty = FeatureMatrix(
        feature_names=APPROVED_FEATURE_COLUMNS,
        rows=(),
        event_ids=(),
    )

    result = predict_isolation_forest(model, empty)

    assert result == PredictionResult(
        event_ids=(),
        predicted_anomalies=(),
        anomaly_scores=(),
    )
    assert result.row_count == 0


def test_prediction_preserves_event_mapping_when_rows_are_reordered() -> None:
    model = _trained_model()
    first = _matrix(2, prefix="EVT-A", offset=1)
    second = FeatureMatrix(
        feature_names=APPROVED_FEATURE_COLUMNS,
        rows=tuple(reversed(first.rows)),
        event_ids=tuple(reversed(first.event_ids)),
    )

    first_result = predict_isolation_forest(model, first)
    second_result = predict_isolation_forest(model, second)

    assert second_result.event_ids == ("EVT-A-001", "EVT-A-000")
    assert second_result.predicted_anomalies == tuple(
        reversed(first_result.predicted_anomalies)
    )
    assert second_result.anomaly_scores == tuple(
        reversed(first_result.anomaly_scores)
    )


def test_prediction_requires_model_and_feature_matrix_types() -> None:
    model = _trained_model()
    matrix = _matrix(5)

    with pytest.raises(TypeError, match="TrainedIsolationForest"):
        predict_isolation_forest(object(), matrix)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="FeatureMatrix"):
        predict_isolation_forest(model, object())  # type: ignore[arg-type]


def test_prediction_does_not_use_or_expose_evaluation_labels() -> None:
    events, labels = generate_dataset(
        n_events=80, anomaly_rate=0.2, seed=13
    )
    plain_matrix = prepare_feature_matrix(events)
    labelled_matrix = prepare_feature_matrix(
        {
            **event.to_row(),
            "is_anomaly": label.is_anomaly,
            "anomaly_type": label.anomaly_type,
        }
        for event, label in zip(events, labels)
    )
    plain_train, plain_eval = split_feature_matrix(plain_matrix)
    labelled_train, labelled_eval = split_feature_matrix(labelled_matrix)
    config = IsolationForestConfig(n_estimators=15, random_state=8)

    plain_model = train_isolation_forest(plain_train, config)
    labelled_model = train_isolation_forest(labelled_train, config)
    plain_result = predict_isolation_forest(plain_model, plain_eval)
    labelled_result = predict_isolation_forest(labelled_model, labelled_eval)

    assert plain_matrix == labelled_matrix
    assert plain_result == labelled_result
    prediction_fields = {field.name for field in fields(PredictionResult)}
    assert prediction_fields == {
        "event_ids",
        "predicted_anomalies",
        "anomaly_scores",
    }
    assert prediction_fields.isdisjoint({"is_anomaly", "anomaly_type"})


def test_prediction_integrates_with_generated_telemetry_and_split() -> None:
    events, _labels = generate_dataset(
        n_events=100, anomaly_rate=0.1, seed=21
    )
    matrix = prepare_feature_matrix(events)
    train_matrix, evaluation_matrix = split_feature_matrix(matrix, 0.8)
    model = train_isolation_forest(
        train_matrix,
        IsolationForestConfig(n_estimators=25, random_state=42),
    )

    result = predict_isolation_forest(model, evaluation_matrix)

    assert result.row_count == evaluation_matrix.row_count
    assert result.event_ids == evaluation_matrix.event_ids
    assert len(result.predicted_anomalies) == evaluation_matrix.row_count
    assert len(result.anomaly_scores) == evaluation_matrix.row_count
    assert all(isinstance(value, bool) for value in result.predicted_anomalies)
    assert all(math.isfinite(score) for score in result.anomaly_scores)


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        (
            {
                "event_ids": ("EVT-1",),
                "predicted_anomalies": (),
                "anomaly_scores": (0.5,),
            },
            "same length",
        ),
        (
            {
                "event_ids": ("",),
                "predicted_anomalies": (False,),
                "anomaly_scores": (0.5,),
            },
            "non-empty string",
        ),
        (
            {
                "event_ids": ("EVT-1", "EVT-1"),
                "predicted_anomalies": (False, False),
                "anomaly_scores": (0.5, 0.6),
            },
            "unique",
        ),
        (
            {
                "event_ids": ("EVT-1",),
                "predicted_anomalies": (1,),
                "anomaly_scores": (0.5,),
            },
            "must be a bool",
        ),
        (
            {
                "event_ids": ("EVT-1",),
                "predicted_anomalies": (False,),
                "anomaly_scores": ("bad",),
            },
            "must be a number",
        ),
        (
            {
                "event_ids": ("EVT-1",),
                "predicted_anomalies": (False,),
                "anomaly_scores": (True,),
            },
            "must be a number",
        ),
        (
            {
                "event_ids": ("EVT-1",),
                "predicted_anomalies": (False,),
                "anomaly_scores": (float("nan"),),
            },
            "must be finite",
        ),
        (
            {
                "event_ids": ("EVT-1",),
                "predicted_anomalies": (False,),
                "anomaly_scores": (float("inf"),),
            },
            "must be finite",
        ),
    ],
)
def test_prediction_result_rejects_invalid_values(
    kwargs: dict[str, object], message: str
) -> None:
    with pytest.raises(ValueError) as exc_info:
        PredictionResult(**kwargs)

    assert message in str(exc_info.value)
