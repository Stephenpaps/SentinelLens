"""End-to-end Isolation Forest pipeline backed by SQLite telemetry.

This module connects the existing telemetry storage, feature preparation,
chronological splitting, Isolation Forest training, prediction, and model-output
storage layers. Evaluation labels are never read: only telemetry events are
queried, and model predictions are stored in separate model-output tables.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from src.data.storage import (
    ModelPrediction,
    ModelRunMetadata,
    StoredModelRun,
    TelemetryDatabase,
)
from src.features.engineering import prepare_feature_matrix
from src.features.splitting import split_feature_matrix
from src.models.isolation_forest import (
    IsolationForestConfig,
    PredictionResult,
    TrainedIsolationForest,
    predict_isolation_forest,
    train_isolation_forest,
)

MODEL_TYPE = "IsolationForest"


@dataclass(frozen=True, slots=True)
class ModelRunResult:
    """Result of one database-backed training and prediction pipeline run."""

    model: TrainedIsolationForest
    predictions: PredictionResult
    stored_run: StoredModelRun


def _normalize_created_at(value: str | datetime | None) -> str:
    """Normalize a run timestamp to UTC ISO 8601 format."""
    if value is None:
        parsed = datetime.now(timezone.utc)
    elif isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            raise ValueError("created_at must not be blank")
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(
                "created_at must be an ISO 8601 timestamp"
            ) from exc
    else:
        raise ValueError("created_at must be an ISO 8601 timestamp or None")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run_isolation_forest_pipeline(
    database: TelemetryDatabase,
    *,
    run_id: str,
    config: IsolationForestConfig | None = None,
    train_fraction: float = 0.8,
    created_at: str | datetime | None = None,
) -> ModelRunResult:
    """Train, predict, and store an Isolation Forest run from SQLite telemetry.

    Telemetry events are read in chronological order, validated and
    feature-prepared, split chronologically, used to train the model on the
    first partition, and scored on the later held-out partition. The model run
    metadata and event-aligned predictions are stored in the separate model
    output tables in one transaction. Re-running with the same ``run_id`` and
    identical inputs/timestamp is idempotent; reusing a ``run_id`` with
    different inputs or metadata raises ``ValueError``.

    Evaluation labels are never queried or used. No evaluation metrics are
    calculated and no artifact file is written by this function.
    """
    if not isinstance(database, TelemetryDatabase):
        raise TypeError("database must be a TelemetryDatabase")
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("run_id must be a non-empty string")
    if config is not None and not isinstance(config, IsolationForestConfig):
        raise TypeError("config must be an IsolationForestConfig or None")
    normalized_created_at = _normalize_created_at(created_at)

    events = database.fetch_events()
    matrix = prepare_feature_matrix(events)
    train_matrix, evaluation_matrix = split_feature_matrix(
        matrix, train_fraction
    )
    model = train_isolation_forest(train_matrix, config)
    predictions = predict_isolation_forest(model, evaluation_matrix)
    stored_predictions = tuple(
        ModelPrediction(
            event_id=event_id,
            predicted_anomaly=predicted,
            anomaly_score=score,
        )
        for event_id, predicted, score in zip(
            predictions.event_ids,
            predictions.predicted_anomalies,
            predictions.anomaly_scores,
            strict=True,
        )
    )
    metadata = ModelRunMetadata(
        run_id=run_id,
        created_at=normalized_created_at,
        model_type=MODEL_TYPE,
        feature_names=model.feature_names,
        n_estimators=model.config.n_estimators,
        max_samples=model.config.max_samples,
        contamination=model.config.contamination,
        random_state=model.config.random_state,
        training_row_count=model.training_row_count,
    )
    stored_run = database.insert_model_run(metadata, stored_predictions)
    return ModelRunResult(
        model=model,
        predictions=predictions,
        stored_run=stored_run,
    )


__all__ = [
    "MODEL_TYPE",
    "ModelRunResult",
    "run_isolation_forest_pipeline",
]
