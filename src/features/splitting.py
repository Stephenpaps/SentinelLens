"""Deterministic train/evaluation splitting for feature matrices.

The split preserves input order so callers using telemetry ordered by timestamp
and event ID get a chronological training set and a later held-out evaluation
set. It operates only on :class:`~src.features.engineering.FeatureMatrix`
objects and never touches evaluation labels.
"""

from __future__ import annotations

import math

from src.features.engineering import FeatureMatrix


def split_feature_matrix(
    matrix: FeatureMatrix,
    train_fraction: float = 0.8,
) -> tuple[FeatureMatrix, FeatureMatrix]:
    """Split a feature matrix chronologically into train and evaluation parts.

    The first ``int(row_count * train_fraction)`` rows become the training
    matrix and the remaining rows become the evaluation matrix. Both returned
    matrices keep the input feature order and their own event-ID mapping.
    """
    if not isinstance(matrix, FeatureMatrix):
        raise TypeError("matrix must be a FeatureMatrix")
    if isinstance(train_fraction, bool) or not isinstance(
        train_fraction, (int, float)
    ):
        raise ValueError("train_fraction must be a finite number between 0 and 1")
    fraction = float(train_fraction)
    if not math.isfinite(fraction) or not 0.0 < fraction < 1.0:
        raise ValueError("train_fraction must be a finite number between 0 and 1")
    if matrix.row_count < 2:
        raise ValueError(
            "splitting requires at least 2 feature rows to create two non-empty sets"
        )

    train_count = int(matrix.row_count * fraction)
    if train_count == 0:
        raise ValueError("train_fraction produces an empty training split")
    if train_count >= matrix.row_count:
        raise ValueError("train_fraction produces an empty evaluation split")

    train_matrix = FeatureMatrix(
        feature_names=matrix.feature_names,
        rows=matrix.rows[:train_count],
        event_ids=matrix.event_ids[:train_count],
    )
    evaluation_matrix = FeatureMatrix(
        feature_names=matrix.feature_names,
        rows=matrix.rows[train_count:],
        event_ids=matrix.event_ids[train_count:],
    )
    return train_matrix, evaluation_matrix


__all__ = ["split_feature_matrix"]
