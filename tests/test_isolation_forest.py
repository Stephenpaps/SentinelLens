"""Tests for Isolation Forest configuration and training."""

from __future__ import annotations

from collections.abc import Iterable

import pytest
from sklearn.ensemble import IsolationForest

from src.data.generate import generate_dataset
from src.features import (
    APPROVED_FEATURE_COLUMNS,
    FeatureMatrix,
    prepare_feature_matrix,
)
from src.models import (
    IsolationForestConfig,
    TrainedIsolationForest,
    train_isolation_forest,
)


def _matrix(row_count: int) -> FeatureMatrix:
    """Build a valid deterministic feature matrix for training tests."""
    return FeatureMatrix(
        feature_names=APPROVED_FEATURE_COLUMNS,
        rows=tuple(
            (100.0 + index, float(index % 3), 400 + index, 40.0, 50.0)
            for index in range(row_count)
        ),
        event_ids=tuple(f"EVT-{index:03d}" for index in range(row_count)),
    )


def _score_fingerprint(
    model: TrainedIsolationForest, matrix: FeatureMatrix
) -> list[float]:
    """Return model outputs used only to compare determinism across runs."""
    return model.estimator.score_samples(matrix.rows).tolist()


def test_default_configuration() -> None:
    config = IsolationForestConfig()

    assert config.n_estimators == 100
    assert config.max_samples == "auto"
    assert config.contamination == "auto"
    assert config.random_state == 42


def test_custom_configuration_is_accepted() -> None:
    config = IsolationForestConfig(
        n_estimators=25,
        max_samples=0.5,
        contamination=0.1,
        random_state=7,
    )

    assert config.n_estimators == 25
    assert config.max_samples == 0.5
    assert config.contamination == 0.1
    assert config.random_state == 7


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("n_estimators", 0, "n_estimators"),
        ("n_estimators", -1, "n_estimators"),
        ("n_estimators", True, "n_estimators"),
        ("n_estimators", 1.5, "n_estimators"),
        ("n_estimators", "100", "n_estimators"),
        ("max_samples", 0, "max_samples"),
        ("max_samples", -5, "max_samples"),
        ("max_samples", True, "max_samples"),
        ("max_samples", 0.0, "max_samples"),
        ("max_samples", -0.1, "max_samples"),
        ("max_samples", 1.1, "max_samples"),
        ("max_samples", float("nan"), "max_samples"),
        ("max_samples", float("inf"), "max_samples"),
        ("max_samples", "bad", "max_samples"),
        ("max_samples", None, "max_samples"),
        ("contamination", 0, "contamination"),
        ("contamination", -0.1, "contamination"),
        ("contamination", 0.6, "contamination"),
        ("contamination", float("nan"), "contamination"),
        ("contamination", float("inf"), "contamination"),
        ("contamination", True, "contamination"),
        ("contamination", "bad", "contamination"),
        ("contamination", None, "contamination"),
        ("random_state", -1, "random_state"),
        ("random_state", True, "random_state"),
        ("random_state", 1.5, "random_state"),
        ("random_state", "42", "random_state"),
        ("random_state", 2**32, "random_state"),
    ],
)
def test_invalid_configuration_values_are_rejected(
    field: str, value: object, message: str
) -> None:
    with pytest.raises(ValueError) as exc_info:
        IsolationForestConfig(**{field: value})

    assert message in str(exc_info.value)


def test_training_fits_estimator_and_returns_metadata() -> None:
    matrix = _matrix(30)
    config = IsolationForestConfig(
        n_estimators=10,
        max_samples=20,
        contamination=0.1,
        random_state=11,
    )

    model = train_isolation_forest(matrix, config)

    assert isinstance(model, TrainedIsolationForest)
    assert isinstance(model.estimator, IsolationForest)
    assert model.feature_names == APPROVED_FEATURE_COLUMNS
    assert model.config == config
    assert model.training_row_count == 30
    assert model.estimator.n_features_in_ == len(APPROVED_FEATURE_COLUMNS)
    assert len(model.estimator.estimators_) == 10
    assert model.estimator.max_samples_ == 20
    params = model.estimator.get_params()
    assert params["contamination"] == 0.1
    assert params["random_state"] == 11
    assert params["n_jobs"] == 1


def test_default_training_uses_auto_max_samples() -> None:
    small_matrix = _matrix(25)
    large_matrix = _matrix(300)

    small_model = train_isolation_forest(
        small_matrix, IsolationForestConfig(n_estimators=5)
    )
    large_model = train_isolation_forest(
        large_matrix, IsolationForestConfig(n_estimators=5)
    )

    assert small_model.estimator.max_samples_ == 25
    assert large_model.estimator.max_samples_ == 256


def test_empty_and_single_row_training_data_are_rejected() -> None:
    empty = FeatureMatrix(
        feature_names=APPROVED_FEATURE_COLUMNS,
        rows=(),
        event_ids=(),
    )

    with pytest.raises(ValueError, match="at least 2 feature rows"):
        train_isolation_forest(empty)
    with pytest.raises(ValueError, match="at least 2 feature rows"):
        train_isolation_forest(_matrix(1))


def test_explicit_max_samples_larger_than_training_data_is_rejected() -> None:
    config = IsolationForestConfig(max_samples=6)

    with pytest.raises(ValueError, match="must not exceed"):
        train_isolation_forest(_matrix(5), config)


def test_training_requires_feature_matrix_and_valid_config_instance() -> None:
    with pytest.raises(TypeError, match="FeatureMatrix"):
        train_isolation_forest(object())  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="IsolationForestConfig"):
        train_isolation_forest(_matrix(10), config=object())  # type: ignore[arg-type]


def test_training_is_reproducible_with_same_config_and_seed() -> None:
    matrix = _matrix(50)
    config = IsolationForestConfig(n_estimators=20, random_state=42)

    first = train_isolation_forest(matrix, config)
    second = train_isolation_forest(matrix, config)

    assert _score_fingerprint(first, matrix) == _score_fingerprint(
        second, matrix
    )
    assert first.estimator.offset_ == second.estimator.offset_


def test_different_estimator_configuration_changes_fitted_model() -> None:
    matrix = _matrix(50)

    first = train_isolation_forest(
        matrix, IsolationForestConfig(n_estimators=10, random_state=42)
    )
    second = train_isolation_forest(
        matrix, IsolationForestConfig(n_estimators=20, random_state=42)
    )

    assert len(first.estimator.estimators_) == 10
    assert len(second.estimator.estimators_) == 20
    assert _score_fingerprint(first, matrix) != _score_fingerprint(
        second, matrix
    )


def test_training_is_unaffected_by_evaluation_label_fields() -> None:
    events, labels = generate_dataset(n_events=60, anomaly_rate=0.2, seed=3)
    plain_matrix = prepare_feature_matrix(events)
    labelled_records: Iterable[dict[str, object]] = (
        {
            **event.to_row(),
            "is_anomaly": label.is_anomaly,
            "anomaly_type": label.anomaly_type,
        }
        for event, label in zip(events, labels)
    )
    labelled_matrix = prepare_feature_matrix(labelled_records)
    config = IsolationForestConfig(n_estimators=15, random_state=9)

    plain_model = train_isolation_forest(plain_matrix, config)
    labelled_model = train_isolation_forest(labelled_matrix, config)

    assert plain_matrix == labelled_matrix
    assert _score_fingerprint(plain_model, plain_matrix) == _score_fingerprint(
        labelled_model, labelled_matrix
    )


def test_training_does_not_modify_input_matrix() -> None:
    matrix = _matrix(20)
    original = _matrix(20)

    train_isolation_forest(matrix)

    assert matrix == original
    assert matrix.event_ids == tuple(f"EVT-{index:03d}" for index in range(20))


def test_trained_wrapper_rejects_unfitted_or_mismatched_estimator() -> None:
    config = IsolationForestConfig()
    with pytest.raises(ValueError):
        TrainedIsolationForest(
            estimator=IsolationForest(),
            feature_names=APPROVED_FEATURE_COLUMNS,
            config=config,
            training_row_count=10,
        )

    fitted = train_isolation_forest(_matrix(10))
    with pytest.raises(ValueError, match="APPROVED_FEATURE_COLUMNS"):
        TrainedIsolationForest(
            estimator=fitted.estimator,
            feature_names=("wrong",),
            config=config,
            training_row_count=10,
        )
    with pytest.raises(TypeError, match="IsolationForest"):
        TrainedIsolationForest(
            estimator=object(),  # type: ignore[arg-type]
            feature_names=APPROVED_FEATURE_COLUMNS,
            config=config,
            training_row_count=10,
        )
    with pytest.raises(ValueError, match="training_row_count"):
        TrainedIsolationForest(
            estimator=fitted.estimator,
            feature_names=APPROVED_FEATURE_COLUMNS,
            config=config,
            training_row_count=0,
        )
