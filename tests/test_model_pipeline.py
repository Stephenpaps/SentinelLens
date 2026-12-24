"""Integration tests for the database-backed Isolation Forest pipeline."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from src.data.generate import generate_dataset
from src.data.storage import (
    ModelPrediction,
    StoredModelRun,
    TelemetryDatabase,
)
from src.features.engineering import APPROVED_FEATURE_COLUMNS
from src.models import (
    IsolationForestConfig,
    run_isolation_forest_pipeline,
)


def _make_database(tmp_path: Path, name: str = "test.db") -> TelemetryDatabase:
    events, labels = generate_dataset(
        n_events=40, anomaly_rate=0.25, seed=321
    )
    database = TelemetryDatabase(tmp_path / name)
    database.insert_events(events)
    database.insert_labels(labels)
    return database


def _small_config() -> IsolationForestConfig:
    return IsolationForestConfig(
        n_estimators=10,
        max_samples="auto",
        contamination="auto",
        random_state=7,
    )


def test_pipeline_trains_predicts_and_stores_separately(
    tmp_path: Path,
) -> None:
    database = _make_database(tmp_path)
    labels_before = database.fetch_labels()

    result = run_isolation_forest_pipeline(
        database,
        run_id="run-1",
        config=_small_config(),
        created_at="2026-01-01T00:00:00+02:00",
    )

    assert result.stored_run == StoredModelRun(
        run_id="run-1",
        created_at="2025-12-31T22:00:00Z",
        model_type="IsolationForest",
        feature_names=APPROVED_FEATURE_COLUMNS,
        n_estimators=10,
        max_samples="auto",
        contamination="auto",
        random_state=7,
        training_row_count=32,
        prediction_count=8,
        predicted_anomaly_count=sum(
            result.predictions.predicted_anomalies
        ),
    )
    assert result.model.training_row_count == 32
    assert result.predictions.row_count == 8
    assert database.count_model_runs() == 1
    assert database.get_model_run("run-1") == result.stored_run
    assert database.fetch_model_predictions("run-1") == [
        ModelPrediction(
            event_id=event_id,
            predicted_anomaly=predicted,
            anomaly_score=score,
        )
        for event_id, predicted, score in zip(
            result.predictions.event_ids,
            result.predictions.predicted_anomalies,
            result.predictions.anomaly_scores,
            strict=True,
        )
    ]
    assert database.fetch_labels() == labels_before
    assert database.count_events() == 40
    assert database.count_labels() == 40
    overview = database.fetch_overview()
    assert overview.model_run_count == 1
    assert overview.model_prediction_count == 8
    assert overview.predicted_anomaly_count == result.stored_run.predicted_anomaly_count
    assert overview.evaluation_label_count == 40


def test_pipeline_does_not_use_evaluation_labels(tmp_path: Path) -> None:
    events, labels = generate_dataset(
        n_events=40, anomaly_rate=0.25, seed=654
    )
    with_labels = TelemetryDatabase(tmp_path / "with-labels.db")
    with_labels.insert_events(events)
    with_labels.insert_labels(labels)
    without_labels = TelemetryDatabase(tmp_path / "without-labels.db")
    without_labels.insert_events(events)

    first = run_isolation_forest_pipeline(
        with_labels,
        run_id="same-run",
        config=_small_config(),
        created_at="2026-01-01T00:00:00Z",
    )
    second = run_isolation_forest_pipeline(
        without_labels,
        run_id="same-run",
        config=_small_config(),
        created_at="2026-01-01T00:00:00Z",
    )

    assert first.predictions == second.predictions
    assert first.stored_run == second.stored_run
    assert with_labels.count_labels() == 40
    assert without_labels.count_labels() == 0


def test_pipeline_is_reproducible_with_different_run_ids(
    tmp_path: Path,
) -> None:
    database = _make_database(tmp_path)

    first = run_isolation_forest_pipeline(
        database,
        run_id="run-a",
        config=_small_config(),
        created_at="2026-01-01T00:00:00Z",
    )
    second = run_isolation_forest_pipeline(
        database,
        run_id="run-b",
        config=_small_config(),
        created_at="2026-01-01T00:00:00Z",
    )

    assert first.predictions == second.predictions
    assert first.stored_run.run_id == "run-a"
    assert second.stored_run.run_id == "run-b"
    assert database.count_model_runs() == 2
    assert database.fetch_model_predictions("run-a") == database.fetch_model_predictions(
        "run-b"
    )


def test_pipeline_rerun_is_idempotent_and_conflicts_are_rejected(
    tmp_path: Path,
) -> None:
    database = _make_database(tmp_path)
    config = _small_config()

    first = run_isolation_forest_pipeline(
        database,
        run_id="repeat",
        config=config,
        created_at="2026-01-01T00:00:00Z",
    )
    second = run_isolation_forest_pipeline(
        database,
        run_id="repeat",
        config=config,
        created_at="2026-01-01T00:00:00Z",
    )
    assert second.stored_run == first.stored_run
    assert database.count_model_runs() == 1
    assert database.query_model_predictions("repeat")[1] == 8

    with pytest.raises(ValueError, match="different metadata"):
        run_isolation_forest_pipeline(
            database,
            run_id="repeat",
            config=IsolationForestConfig(n_estimators=5, random_state=7),
            created_at="2026-01-01T00:00:00Z",
        )
    with pytest.raises(ValueError, match="different metadata"):
        run_isolation_forest_pipeline(
            database,
            run_id="repeat",
            config=config,
            created_at="2026-01-02T00:00:00Z",
        )
    assert database.count_model_runs() == 1


@pytest.mark.parametrize(
    ("kwargs", "exception", "match"),
    [
        ({"run_id": "   "}, ValueError, "run_id"),
        ({"run_id": 123}, ValueError, "run_id"),
        ({"run_id": "run-1", "config": object()}, TypeError, "config"),
        (
            {"run_id": "run-1", "created_at": "not-a-timestamp"},
            ValueError,
            "created_at",
        ),
        ({"run_id": "run-1", "created_at": "   "}, ValueError, "created_at"),
        ({"run_id": "run-1", "created_at": 123}, ValueError, "created_at"),
        ({"run_id": "run-1", "train_fraction": 0}, ValueError, "train_fraction"),
        ({"run_id": "run-1", "train_fraction": 1}, ValueError, "train_fraction"),
        (
            {"run_id": "run-1", "train_fraction": float("nan")},
            ValueError,
            "train_fraction",
        ),
    ],
)
def test_pipeline_rejects_invalid_arguments(
    tmp_path: Path,
    kwargs: dict[str, object],
    exception: type[Exception],
    match: str,
) -> None:
    database = _make_database(tmp_path)

    with pytest.raises(exception, match=match):
        run_isolation_forest_pipeline(database, **kwargs)  # type: ignore[arg-type]
    assert database.count_model_runs() == 0


def test_pipeline_rejects_wrong_database_type_and_too_few_events(
    tmp_path: Path,
) -> None:
    with pytest.raises(TypeError, match="database"):
        run_isolation_forest_pipeline(
            object(),  # type: ignore[arg-type]
            run_id="run-1",
        )

    empty = TelemetryDatabase(tmp_path / "empty.db")
    with pytest.raises(ValueError, match="2"):
        run_isolation_forest_pipeline(empty, run_id="run-1")
    assert empty.count_model_runs() == 0

    events, _ = generate_dataset(n_events=2, anomaly_rate=0.5, seed=11)
    two_events = TelemetryDatabase(tmp_path / "two.db")
    two_events.insert_events(events)
    with pytest.raises(ValueError, match="2 feature rows"):
        run_isolation_forest_pipeline(two_events, run_id="run-1")
    assert two_events.count_model_runs() == 0


def test_pipeline_rejects_invalid_training_parameters_and_rolls_back(
    tmp_path: Path,
) -> None:
    database = _make_database(tmp_path)
    with pytest.raises(ValueError, match="max_samples"):
        run_isolation_forest_pipeline(
            database,
            run_id="too-many-samples",
            config=IsolationForestConfig(
                n_estimators=5, max_samples=100, random_state=7
            ),
        )
    assert database.count_model_runs() == 0

    # Stored predictions still respect the telemetry foreign key.
    metadata_run = run_isolation_forest_pipeline(
        database,
        run_id="rollback-run",
        config=_small_config(),
    )
    assert metadata_run.stored_run.prediction_count == 8
    with sqlite3.connect(database.db_path) as connection:
        foreign_keys = connection.execute(
            "PRAGMA foreign_key_list(model_predictions)"
        ).fetchall()
    assert any(row[2] == "telemetry_events" for row in foreign_keys)
    assert any(row[2] == "model_runs" for row in foreign_keys)
