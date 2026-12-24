"""Evaluation-only metrics and reporting for SentinelLens model predictions.

This package compares stored or in-memory model predictions with separate
ground-truth evaluation labels. It is intentionally kept outside the feature,
training, and prediction modules so labels cannot become model inputs.
"""

from src.evaluation.metrics import (
    EvaluationMismatch,
    EvaluationReport,
    evaluate_model_predictions,
    evaluate_stored_model_run,
)

__all__ = [
    "EvaluationMismatch",
    "EvaluationReport",
    "evaluate_model_predictions",
    "evaluate_stored_model_run",
]
