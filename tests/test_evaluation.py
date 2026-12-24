"""Tests for label-safe model evaluation metrics and reporting."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from src.data.generate import GroundTruthLabel, generate_dataset
from src.data.storage import ModelPrediction, TelemetryDatabase
from src.evaluation import (
    EvaluationMismatch,
    EvaluationReport,
    evaluate_model_predictions,
    evaluate_stored_model_run,
)
from src.models import (
    IsolationForestConfig,
    run_isolation_forest_pipeline,
)


def _prediction(
    event_id: str, predicted: bool, score: float = 0.5
) -> ModelPrediction:
    return ModelPrediction(
        event_id=event_id,
        predicted_anomaly=predicted,
        anomaly_score=score,
    )


def _label(event_id: str, is_anomaly: int, anomaly_type: str = "none") -> GroundTruthLabel:
    return GroundTruthLabel(
        event_id=event_id,
        is_anomaly=is_anomaly,
        anomaly_type=anomaly_type,
    )


def test_evaluate_model_predictions_perfect_classification() -> None:
    report = evaluate_model_predictions(
        [
            _prediction("EVT-1", True, 0.9),
            _prediction("EVT-2", True, 0.8),
            _prediction("EVT-3", False, 0.2),
            _prediction("EVT-4", False, 0.1),
        ],
        [
            _label("EVT-1", 1, "latency_spike"),
            _label("EVT-2", 1, "error_burst"),
            _label("EVT-3", 0),
            _label("EVT-4", 0),
        ],
        run_id="perfect-run",
    )

    assert report.run_id == "perfect-run"
    assert report.prediction_count == 4
    assert report.evaluated_count == 4
    assert report.missing_label_count == 0
    assert report.ignored_label_count == 0
    assert report.true_positive_count == 2
    assert report.true_negative_count == 2
    assert report.false_positive_count == 0
    assert report.false_negative_count == 0
    assert report.precision == 1.0
    assert report.recall == 1.0
    assert report.f1_score == 1.0
    assert report.false_positives == ()
    assert report.false_negatives == ()


def test_evaluate_model_predictions_computes_confusion_matrix_and_details() -> None:
    report = evaluate_model_predictions(
        [
            _prediction("EVT-4", False, 0.2),
            _prediction("EVT-3", True, 0.8),
            _prediction("EVT-1", True, 0.9),
            _prediction("EVT-2", False, 0.1),
        ],
        [
            _label("EVT-4", 1, "error_burst"),
            _label("EVT-3", 0),
            _label("EVT-1", 1, "latency_spike"),
            _label("EVT-2", 0),
        ],
        run_id="mixed-run",
    )

    assert report.evaluated_count == 4
    assert report.true_positive_count == 1
    assert report.true_negative_count == 1
    assert report.false_positive_count == 1
    assert report.false_negative_count == 1
    assert report.precision == pytest.approx(0.5)
    assert report.recall == pytest.approx(0.5)
    assert report.f1_score == pytest.approx(0.5)
    assert report.false_positives == (
        EvaluationMismatch(
            event_id="EVT-3",
            predicted_anomaly=True,
            anomaly_score=0.8,
            actual_anomaly=False,
            anomaly_type="none",
        ),
    )
    assert report.false_negatives == (
        EvaluationMismatch(
            event_id="EVT-4",
            predicted_anomaly=False,
            anomaly_score=0.2,
            actual_anomaly=True,
            anomaly_type="error_burst",
        ),
    )


def test_evaluate_model_predictions_excludes_missing_and_ignored_labels() -> None:
    report = evaluate_model_predictions(
        [
            _prediction("EVT-1", True, 0.9),
            _prediction("EVT-2", False, 0.5),
            _prediction("EVT-3", False, 0.1),
        ],
        [
            _label("EVT-1", 1, "latency_spike"),
            _label("EVT-3", 1, "error_burst"),
            _label("EVT-IGNORED", 1, "resource_pressure"),
        ],
    )

    assert report.run_id is None
    assert report.prediction_count == 3
    assert report.evaluated_count == 2
    assert report.missing_label_count == 1
    assert report.ignored_label_count == 1
    assert report.true_positive_count == 1
    assert report.true_negative_count == 0
    assert report.false_positive_count == 0
    assert report.false_negative_count == 1
    assert report.precision == 1.0
    assert report.recall == 0.5
    assert report.f1_score == pytest.approx(2.0 / 3.0)
    assert [case.event_id for case in report.false_negatives] == ["EVT-3"]


def test_evaluate_model_predictions_no_matching_labels_is_undefined() -> None:
    report = evaluate_model_predictions(
        [_prediction("EVT-1", True, 0.9), _prediction("EVT-2", False, 0.1)],
        [_label("EVT-OTHER", 1, "latency_spike")],
    )

    assert report.prediction_count == 2
    assert report.evaluated_count == 0
    assert report.missing_label_count == 2
    assert report.ignored_label_count == 1
    assert report.true_positive_count == 0
    assert report.true_negative_count == 0
    assert report.false_positive_count == 0
    assert report.false_negative_count == 0
    assert report.precision is None
    assert report.recall is None
    assert report.f1_score is None


def test_evaluate_model_predictions_handles_empty_inputs() -> None:
    report = evaluate_model_predictions([], [])

    assert report.prediction_count == 0
    assert report.evaluated_count == 0
    assert report.missing_label_count == 0
    assert report.ignored_label_count == 0
    assert report.precision is None
    assert report.recall is None
    assert report.f1_score is None


@pytest.mark.parametrize(
    ("predictions", "labels", "precision", "recall", "f1_score"),
    [
        (
            [_prediction("EVT-1", False)],
            [_label("EVT-1", 1, "latency_spike")],
            None,
            0.0,
            None,
        ),
        (
            [_prediction("EVT-1", False)],
            [_label("EVT-1", 0)],
            None,
            None,
            None,
        ),
        (
            [_prediction("EVT-1", True)],
            [_label("EVT-1", 0)],
            0.0,
            None,
            None,
        ),
        (
            [_prediction("EVT-1", True), _prediction("EVT-2", False)],
            [_label("EVT-1", 0), _label("EVT-2", 1, "error_burst")],
            0.0,
            0.0,
            0.0,
        ),
    ],
)
def test_evaluate_model_predictions_undefined_metric_edges(
    predictions: list[ModelPrediction],
    labels: list[GroundTruthLabel],
    precision: float | None,
    recall: float | None,
    f1_score: float | None,
) -> None:
    report = evaluate_model_predictions(predictions, labels)

    assert report.precision == precision
    assert report.recall == recall
    assert report.f1_score == f1_score


def test_evaluate_model_predictions_rejects_duplicates_and_invalid_inputs() -> None:
    with pytest.raises(ValueError, match="run_id"):
        evaluate_model_predictions([], [], run_id=" ")
    with pytest.raises(TypeError, match="predictions"):
        evaluate_model_predictions([object()], [])  # type: ignore[list-item]
    with pytest.raises(ValueError, match="prediction event IDs"):
        evaluate_model_predictions(
            [_prediction("EVT-1", True), _prediction("EVT-1", False)],
            [],
        )
    with pytest.raises(TypeError, match="labels"):
        evaluate_model_predictions([], [object()])  # type: ignore[list-item]
    with pytest.raises(ValueError, match="label event IDs"):
        evaluate_model_predictions(
            [],
            [_label("EVT-1", 0), _label("EVT-1", 1)],
        )
    with pytest.raises(ValueError, match="label event_id"):
        evaluate_model_predictions([], [_label(" ", 0)])
    with pytest.raises(ValueError, match="is_anomaly"):
        evaluate_model_predictions([], [_label("EVT-1", 2)])
    with pytest.raises(ValueError, match="is_anomaly"):
        evaluate_model_predictions(
            [],
            [GroundTruthLabel(event_id="EVT-1", is_anomaly=True, anomaly_type="none")],
        )
    with pytest.raises(ValueError, match="anomaly_type"):
        evaluate_model_predictions([], [_label("EVT-1", 0, " ")])


def test_evaluation_mismatch_validates_fields() -> None:
    with pytest.raises(ValueError, match="event_id"):
        EvaluationMismatch("", True, 0.5, False, "none")
    with pytest.raises(ValueError, match="predicted_anomaly"):
        EvaluationMismatch("EVT-1", 1, 0.5, False, "none")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="actual_anomaly"):
        EvaluationMismatch("EVT-1", True, 0.5, 0, "none")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="anomaly_score"):
        EvaluationMismatch("EVT-1", True, float("nan"), False, "none")
    with pytest.raises(ValueError, match="anomaly_type"):
        EvaluationMismatch("EVT-1", True, 0.5, False, " ")


def test_evaluation_report_validates_count_consistency() -> None:
    valid = evaluate_model_predictions(
        [_prediction("EVT-1", True, 0.9), _prediction("EVT-2", True, 0.8)],
        [_label("EVT-1", 1, "latency_spike"), _label("EVT-2", 0)],
        run_id="run-1",
    )

    with pytest.raises(ValueError, match="run_id"):
        replace(valid, run_id=" ")
    with pytest.raises(ValueError, match="prediction_count"):
        replace(valid, prediction_count=5)
    with pytest.raises(ValueError, match="evaluated_count"):
        replace(valid, true_positive_count=0)
    with pytest.raises(ValueError, match="false_positive_count"):
        replace(valid, false_positive_count=0, false_negative_count=1)
    with pytest.raises(ValueError, match="false negatives"):
        replace(
            valid,
            evaluated_count=3,
            prediction_count=3,
            false_negative_count=1,
        )
    with pytest.raises(ValueError, match="precision"):
        replace(valid, precision=1.5)
    with pytest.raises(ValueError, match="false positives must be predicted"):
        replace(
            valid,
            false_positives=(
                EvaluationMismatch("EVT-2", False, 0.1, False, "none"),
            ),
        )


def test_evaluate_stored_model_run_matches_stored_predictions_and_labels(
    tmp_path: Path,
) -> None:
    events, labels = generate_dataset(
        n_events=40, anomaly_rate=0.25, seed=404
    )
    database = TelemetryDatabase(tmp_path / "eval.db")
    database.insert_events(events)
    database.insert_labels(labels)
    pipeline_result = run_isolation_forest_pipeline(
        database,
        run_id="stored-run",
        config=IsolationForestConfig(n_estimators=10, random_state=7),
        created_at="2026-01-01T00:00:00Z",
    )
    predictions_before = database.fetch_model_predictions("stored-run")
    labels_before = database.fetch_labels()

    report = evaluate_stored_model_run(database, "stored-run")

    expected = evaluate_model_predictions(
        predictions_before,
        labels_before,
        run_id="stored-run",
    )
    assert report == expected
    assert report.run_id == "stored-run"
    assert report.prediction_count == pipeline_result.stored_run.prediction_count == 8
    assert report.evaluated_count == 8
    assert report.missing_label_count == 0
    assert report.ignored_label_count == 40 - 8
    assert (
        report.true_positive_count
        + report.true_negative_count
        + report.false_positive_count
        + report.false_negative_count
        == 8
    )
    assert report.true_positive_count + report.false_positive_count == (
        pipeline_result.stored_run.predicted_anomaly_count
    )
    assert database.fetch_model_predictions("stored-run") == predictions_before
    assert database.fetch_labels() == labels_before
    assert database.count_model_runs() == 1
    assert database.count_labels() == 40
    assert database.count_events() == 40


def test_evaluate_stored_model_run_rejects_missing_run_and_bad_arguments(
    tmp_path: Path,
) -> None:
    database = TelemetryDatabase(tmp_path / "missing-run.db")

    with pytest.raises(TypeError, match="database"):
        evaluate_stored_model_run(object(), "run-1")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="run_id"):
        evaluate_stored_model_run(database, "  ")
    with pytest.raises(ValueError, match="does not exist"):
        evaluate_stored_model_run(database, "missing")


def test_evaluate_stored_model_run_without_labels_has_undefined_metrics(
    tmp_path: Path,
) -> None:
    events, _ = generate_dataset(n_events=10, anomaly_rate=0.2, seed=505)
    database = TelemetryDatabase(tmp_path / "no-labels.db")
    database.insert_events(events)
    result = run_isolation_forest_pipeline(
        database,
        run_id="no-label-run",
        config=IsolationForestConfig(n_estimators=5, random_state=7),
        created_at="2026-01-01T00:00:00Z",
    )

    report = evaluate_stored_model_run(database, "no-label-run")

    assert report.prediction_count == result.stored_run.prediction_count == 2
    assert report.evaluated_count == 0
    assert report.missing_label_count == 2
    assert report.ignored_label_count == 0
    assert report.precision is None
    assert report.recall is None
    assert report.f1_score is None
    assert evaluate_stored_model_run(database, "no-label-run") == report
