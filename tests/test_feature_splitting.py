"""Tests for deterministic feature-matrix train/evaluation splitting."""

from __future__ import annotations

import pytest

from src.features import (
    APPROVED_FEATURE_COLUMNS,
    FeatureMatrix,
    split_feature_matrix,
)


def _matrix(row_count: int) -> FeatureMatrix:
    """Build a valid matrix whose event IDs and rows reveal their order."""
    return FeatureMatrix(
        feature_names=APPROVED_FEATURE_COLUMNS,
        rows=tuple(
            (100.0 + index, float(index % 3), 400 + index, 40.0, 50.0)
            for index in range(row_count)
        ),
        event_ids=tuple(f"EVT-{index:03d}" for index in range(row_count)),
    )


def test_default_split_is_chronological_and_preserves_mapping() -> None:
    matrix = _matrix(10)

    train, evaluation = split_feature_matrix(matrix)

    assert train.row_count == 8
    assert evaluation.row_count == 2
    assert train.feature_names == APPROVED_FEATURE_COLUMNS
    assert evaluation.feature_names == APPROVED_FEATURE_COLUMNS
    assert train.event_ids == tuple(f"EVT-{index:03d}" for index in range(8))
    assert evaluation.event_ids == ("EVT-008", "EVT-009")
    assert train.rows == matrix.rows[:8]
    assert evaluation.rows == matrix.rows[8:]
    assert matrix.row_count == 10


def test_split_is_disjoint_and_complete() -> None:
    matrix = _matrix(12)

    train, evaluation = split_feature_matrix(matrix, train_fraction=0.5)

    assert set(train.event_ids).isdisjoint(evaluation.event_ids)
    assert train.event_ids + evaluation.event_ids == matrix.event_ids
    assert train.rows + evaluation.rows == matrix.rows
    assert train.row_count == 6
    assert evaluation.row_count == 6


def test_split_is_reproducible_and_does_not_modify_input() -> None:
    matrix = _matrix(20)
    original = _matrix(20)

    first_train, first_eval = split_feature_matrix(matrix, 0.75)
    second_train, second_eval = split_feature_matrix(matrix, 0.75)

    assert first_train == second_train
    assert first_eval == second_eval
    assert matrix == original
    assert first_train.row_count == 15
    assert first_eval.row_count == 5


@pytest.mark.parametrize(
    "train_fraction",
    [0, 0.0, 1, 1.0, -0.1, 1.1, float("nan"), float("inf"), True, "0.8"],
)
def test_invalid_train_fraction_is_rejected(train_fraction: object) -> None:
    with pytest.raises(ValueError, match="train_fraction"):
        split_feature_matrix(_matrix(10), train_fraction=train_fraction)  # type: ignore[arg-type]


def test_fraction_that_produces_empty_train_split_is_rejected() -> None:
    with pytest.raises(ValueError, match="empty training split"):
        split_feature_matrix(_matrix(10), train_fraction=0.01)


def test_too_few_rows_are_rejected() -> None:
    empty = FeatureMatrix(
        feature_names=APPROVED_FEATURE_COLUMNS,
        rows=(),
        event_ids=(),
    )

    with pytest.raises(ValueError, match="at least 2 feature rows"):
        split_feature_matrix(empty)
    with pytest.raises(ValueError, match="at least 2 feature rows"):
        split_feature_matrix(_matrix(1))


def test_non_feature_matrix_is_rejected() -> None:
    with pytest.raises(TypeError, match="FeatureMatrix"):
        split_feature_matrix(object())  # type: ignore[arg-type]
