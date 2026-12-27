"""Tests for SQLite telemetry and label storage."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from src.data.generate import (
    FEATURE_COLUMNS,
    GroundTruthLabel,
    TelemetryEvent,
    generate_dataset,
)
from src.data.storage import (
    ModelPrediction,
    ModelRunMetadata,
    StoredModelRun,
    TelemetryDatabase,
    TelemetryOverview,
)
from src.features.engineering import APPROVED_FEATURE_COLUMNS


def test_insert_and_fetch_round_trip(tmp_path: Path) -> None:
    events, labels = generate_dataset(n_events=20, anomaly_rate=0.2, seed=3)
    database = TelemetryDatabase(tmp_path / "test.db")

    assert database.count_events() == 0
    assert database.count_labels() == 0

    event_summary = database.insert_events(events)
    label_summary = database.insert_labels(labels)

    assert event_summary.inserted == 20
    assert event_summary.skipped == 0
    assert label_summary.inserted == 20
    assert label_summary.skipped == 0
    assert database.count_events() == 20
    assert database.count_labels() == 20
    assert database.fetch_events() == events
    assert database.get_event(events[5].event_id) == events[5]
    assert database.fetch_labels() == sorted(
        labels, key=lambda label: label.event_id
    )
    assert database.get_label(labels[5].event_id) == labels[5]
    assert database.get_event("missing") is None
    assert database.get_label("missing") is None


def test_duplicate_inserts_are_skipped_and_data_persists(tmp_path: Path) -> None:
    events, labels = generate_dataset(n_events=10, anomaly_rate=0.1, seed=4)
    db_path = tmp_path / "test.db"
    database = TelemetryDatabase(db_path)

    first_events = database.insert_events(events)
    second_events = database.insert_events(events)
    first_labels = database.insert_labels(labels)
    second_labels = database.insert_labels(labels)

    assert first_events.inserted == 10
    assert second_events.inserted == 0
    assert second_events.skipped == 10
    assert first_labels.inserted == 10
    assert second_labels.inserted == 0
    assert second_labels.skipped == 10
    assert database.count_events() == 10

    reopened = TelemetryDatabase(db_path)
    assert reopened.count_events() == 10
    assert reopened.count_labels() == 10
    assert reopened.fetch_events() == events


def test_label_requires_existing_telemetry_event(tmp_path: Path) -> None:
    database = TelemetryDatabase(tmp_path / "test.db")
    orphan = GroundTruthLabel(
        event_id="EVT-MISSING",
        is_anomaly=1,
        anomaly_type="latency_spike",
    )

    with pytest.raises(sqlite3.IntegrityError):
        database.insert_labels([orphan])

    assert database.count_labels() == 0


def test_pagination_and_validation(tmp_path: Path) -> None:
    events, _ = generate_dataset(n_events=6, anomaly_rate=0.0, seed=5)
    database = TelemetryDatabase(tmp_path / "test.db")
    database.insert_events(events)

    assert database.fetch_events(limit=2) == events[:2]
    assert database.fetch_events(limit=2, offset=2) == events[2:4]
    with pytest.raises(ValueError, match="limit"):
        database.fetch_events(limit=-1)
    with pytest.raises(ValueError, match="offset"):
        database.fetch_events(offset=-1)


def test_labels_are_stored_in_a_separate_table(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    TelemetryDatabase(db_path)

    with sqlite3.connect(db_path) as connection:
        telemetry_columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(telemetry_events)"
            ).fetchall()
        }
        label_columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(evaluation_labels)"
            ).fetchall()
        }

    assert set(FEATURE_COLUMNS).issubset(telemetry_columns)
    assert "is_anomaly" not in telemetry_columns
    assert "anomaly_type" not in telemetry_columns
    assert label_columns == {"event_id", "is_anomaly", "anomaly_type"}


def test_empty_batches_are_noops(tmp_path: Path) -> None:
    database = TelemetryDatabase(tmp_path / "test.db")

    assert database.insert_events([]).inserted == 0
    assert database.insert_labels([]).inserted == 0
    assert database.fetch_events() == []
    assert database.fetch_labels() == []
    assert database.event_ids() == set()


def _sample_events_and_labels() -> tuple[list[TelemetryEvent], list[GroundTruthLabel]]:
    events = [
        TelemetryEvent(
            "EVT-000001", "2026-01-01T00:00:00Z", 100.0, 0, 400, 20.0, 30.0
        ),
        TelemetryEvent(
            "EVT-000002", "2026-01-01T00:05:00Z", 300.0, 4, 500, 50.0, 60.0
        ),
        TelemetryEvent(
            "EVT-000003", "2026-01-01T00:10:00Z", 200.0, 1, 600, 70.0, 80.0
        ),
        TelemetryEvent(
            "EVT-000004", "2026-01-02T00:00:00Z", 500.0, 0, 550, 40.0, 45.0
        ),
    ]
    labels = [
        GroundTruthLabel("EVT-000001", 0, "none"),
        GroundTruthLabel("EVT-000002", 1, "error_burst"),
        GroundTruthLabel("EVT-000003", 0, "none"),
        GroundTruthLabel("EVT-000004", 0, "none"),
    ]
    return events, labels


def test_fetch_overview_empty_database(tmp_path: Path) -> None:
    database = TelemetryDatabase(tmp_path / "test.db")

    assert database.fetch_overview() == TelemetryOverview(
        total_events=0,
        average_response_time_ms=None,
        total_error_count=0,
        events_with_errors=0,
        evaluation_label_count=0,
        evaluation_anomaly_count=0,
    )


def test_fetch_overview_aggregates_telemetry_and_evaluation_counts(
    tmp_path: Path,
) -> None:
    events, labels = _sample_events_and_labels()
    database = TelemetryDatabase(tmp_path / "test.db")
    database.insert_events(events)
    database.insert_labels(labels)

    overview = database.fetch_overview()

    assert overview == TelemetryOverview(
        total_events=4,
        average_response_time_ms=275.0,
        total_error_count=5,
        events_with_errors=2,
        evaluation_label_count=4,
        evaluation_anomaly_count=1,
    )


def test_query_events_filters_and_pagination(tmp_path: Path) -> None:
    events, labels = _sample_events_and_labels()
    database = TelemetryDatabase(tmp_path / "test.db")
    database.insert_events(events)
    database.insert_labels(labels)

    page, total = database.query_events(limit=2, offset=1)
    assert page == events[1:3]
    assert total == 4

    page, total = database.query_events(event_id_contains="000003")
    assert page == [events[2]]
    assert total == 1

    # LIKE wildcards in user input are treated as literal characters.
    page, total = database.query_events(event_id_contains="%")
    assert page == []
    assert total == 0

    page, total = database.query_events(has_errors=True)
    assert page == [events[1], events[2]]
    assert total == 2

    page, total = database.query_events(has_errors=False)
    assert page == [events[0], events[3]]
    assert total == 2

    page, total = database.query_events(
        min_response_time_ms=200, max_response_time_ms=400
    )
    assert page == [events[1], events[2]]
    assert total == 2

    page, total = database.query_events(
        start_timestamp="2026-01-01T00:05:00Z",
        end_timestamp="2026-01-01T00:10:00Z",
    )
    assert page == [events[1], events[2]]
    assert total == 2

    page, total = database.query_events(
        event_id_contains="evt-000",
        start_timestamp="2026-01-01T00:00:00Z",
        end_timestamp="2026-01-01T23:59:59Z",
        has_errors=True,
        min_response_time_ms=250,
        max_response_time_ms=350,
    )
    assert page == [events[1]]
    assert total == 1

    page, total = database.query_events(limit=2, offset=10)
    assert page == []
    assert total == 4


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"limit": -1}, "limit"),
        ({"offset": -1}, "offset"),
        ({"limit": True}, "limit"),
        (
            {
                "start_timestamp": "2026-01-02T00:00:00Z",
                "end_timestamp": "2026-01-01T00:00:00Z",
            },
            "start_timestamp",
        ),
        ({"has_errors": "yes"}, "has_errors"),
        ({"min_response_time_ms": -1}, "min_response_time_ms"),
        ({"max_response_time_ms": float("nan")}, "max_response_time_ms"),
        (
            {
                "min_response_time_ms": 10,
                "max_response_time_ms": 5,
            },
            "min_response_time_ms",
        ),
    ],
)
def test_query_events_rejects_invalid_arguments(
    tmp_path: Path, kwargs: dict[str, object], match: str
) -> None:
    database = TelemetryDatabase(tmp_path / "test.db")

    with pytest.raises(ValueError, match=match):
        database.query_events(**kwargs)


def test_query_labels_pagination_and_empty_database(tmp_path: Path) -> None:
    database = TelemetryDatabase(tmp_path / "test.db")

    assert database.query_labels() == ([], 0)
    with pytest.raises(ValueError, match="limit"):
        database.query_labels(limit=-1)
    with pytest.raises(ValueError, match="offset"):
        database.query_labels(offset=-1)

    events, labels = _sample_events_and_labels()
    database.insert_events(events)
    database.insert_labels(labels)

    page, total = database.query_labels(limit=2, offset=1)
    assert page == labels[1:3]
    assert total == 4

    all_labels, total = database.query_labels()
    assert all_labels == labels
    assert total == 4

    page, total = database.query_labels(limit=2, offset=10)
    assert page == []
    assert total == 4


def test_query_labels_filters_combined_and_validates(tmp_path: Path) -> None:
    database = TelemetryDatabase(tmp_path / "test.db")
    events, labels = _sample_events_and_labels()
    database.insert_events(events)
    database.insert_labels(labels)

    anomalies, total = database.query_labels(is_anomaly=True)
    assert anomalies == [labels[1]]
    assert total == 1

    normal, total = database.query_labels(is_anomaly=False)
    assert normal == [labels[0], labels[2], labels[3]]
    assert total == 3

    error_burst, total = database.query_labels(anomaly_type="error_burst")
    assert error_burst == [labels[1]]
    assert total == 1

    none_labels, total = database.query_labels(anomaly_type="  none  ")
    assert none_labels == [labels[0], labels[2], labels[3]]
    assert total == 3

    matched, total = database.query_labels(
        event_id_contains="00000",
        is_anomaly=False,
        limit=2,
        offset=1,
    )
    assert matched == [labels[2], labels[3]]
    assert total == 3

    escaped, total = database.query_labels(event_id_contains="%")
    assert escaped == []
    assert total == 0
    escaped_underscore, total = database.query_labels(
        event_id_contains="EVT_000"
    )
    assert escaped_underscore == []
    assert total == 0

    all_labels, total = database.query_labels(
        event_id_contains="  ", anomaly_type=" ", is_anomaly=None
    )
    assert all_labels == labels
    assert total == 4

    with pytest.raises(ValueError, match="is_anomaly"):
        database.query_labels(is_anomaly=1)
    with pytest.raises(ValueError, match="event_id_contains"):
        database.query_labels(event_id_contains=123)
    with pytest.raises(ValueError, match="anomaly_type"):
        database.query_labels(anomaly_type=123)


def _sample_model_metadata(
    run_id: str = "run-1",
    created_at: str = "2026-01-02T03:04:05Z",
) -> ModelRunMetadata:
    return ModelRunMetadata(
        run_id=run_id,
        created_at=created_at,
        model_type="IsolationForest",
        feature_names=APPROVED_FEATURE_COLUMNS,
        n_estimators=100,
        max_samples="auto",
        contamination="auto",
        random_state=42,
        training_row_count=4,
    )


def _sample_predictions() -> tuple[ModelPrediction, ...]:
    return (
        ModelPrediction(
            event_id="EVT-000002",
            predicted_anomaly=True,
            anomaly_score=0.71,
        ),
        ModelPrediction(
            event_id="EVT-000004",
            predicted_anomaly=False,
            anomaly_score=0.42,
        ),
    )


def test_model_run_storage_round_trip_and_separate_tables(
    tmp_path: Path,
) -> None:
    events, labels = _sample_events_and_labels()
    db_path = tmp_path / "test.db"
    database = TelemetryDatabase(db_path)
    database.insert_events(events)
    database.insert_labels(labels)
    metadata = _sample_model_metadata()
    predictions = _sample_predictions()

    stored = database.insert_model_run(metadata, predictions)

    assert stored == StoredModelRun(
        run_id="run-1",
        created_at="2026-01-02T03:04:05Z",
        model_type="IsolationForest",
        feature_names=APPROVED_FEATURE_COLUMNS,
        n_estimators=100,
        max_samples="auto",
        contamination="auto",
        random_state=42,
        training_row_count=4,
        prediction_count=2,
        predicted_anomaly_count=1,
    )
    assert database.count_model_runs() == 1
    assert database.get_model_run("run-1") == stored
    assert database.get_model_run("missing") is None
    assert database.fetch_model_runs() == [stored]
    assert database.fetch_model_predictions("run-1") == list(predictions)
    assert database.fetch_model_predictions("missing") == []
    assert database.query_model_predictions(
        "run-1", limit=1, offset=1
    ) == ([predictions[1]], 2)
    assert database.query_model_predictions("missing") == ([], 0)
    assert database.fetch_events() == events
    assert database.fetch_labels() == sorted(
        labels, key=lambda label: label.event_id
    )

    overview = database.fetch_overview()
    assert overview.evaluation_label_count == 4
    assert overview.evaluation_anomaly_count == 1
    assert overview.model_run_count == 1
    assert overview.model_prediction_count == 2
    assert overview.predicted_anomaly_count == 1

    with sqlite3.connect(db_path) as connection:
        telemetry_columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(telemetry_events)"
            ).fetchall()
        }
        label_columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(evaluation_labels)"
            ).fetchall()
        }
        run_columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(model_runs)"
            ).fetchall()
        }
        prediction_columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(model_predictions)"
            ).fetchall()
        }

    assert "is_anomaly" not in telemetry_columns
    assert "anomaly_type" not in telemetry_columns
    assert label_columns == {"event_id", "is_anomaly", "anomaly_type"}
    assert "is_anomaly" not in run_columns
    assert "anomaly_type" not in run_columns
    assert "is_anomaly" not in prediction_columns
    assert "anomaly_type" not in prediction_columns
    assert prediction_columns == {
        "run_id",
        "event_id",
        "predicted_anomaly",
        "anomaly_score",
    }


def test_model_run_insert_is_idempotent_and_orders_newest_first(
    tmp_path: Path,
) -> None:
    events, _ = _sample_events_and_labels()
    database = TelemetryDatabase(tmp_path / "test.db")
    database.insert_events(events)
    metadata = _sample_model_metadata()
    predictions = _sample_predictions()

    first = database.insert_model_run(metadata, predictions)
    second = database.insert_model_run(metadata, predictions)
    assert second == first
    assert database.count_model_runs() == 1
    assert len(database.fetch_model_predictions("run-1")) == 2

    older = database.insert_model_run(
        _sample_model_metadata("run-old", "2026-01-01T00:00:00Z"),
        predictions,
    )
    newer = database.insert_model_run(
        _sample_model_metadata("run-new", "2026-01-03T00:00:00Z"),
        predictions,
    )
    assert database.fetch_model_runs() == [newer, first, older]
    assert database.fetch_model_runs(limit=1, offset=1) == [first]


def test_model_run_insert_rejects_conflicting_reuse_and_inputs(
    tmp_path: Path,
) -> None:
    events, _ = _sample_events_and_labels()
    database = TelemetryDatabase(tmp_path / "test.db")
    database.insert_events(events)
    metadata = _sample_model_metadata()
    predictions = _sample_predictions()
    database.insert_model_run(metadata, predictions)

    with pytest.raises(ValueError, match="different metadata"):
        database.insert_model_run(
            _sample_model_metadata(created_at="2026-01-09T00:00:00Z"),
            predictions,
        )
    conflicting_prediction = (
        ModelPrediction(
            event_id="EVT-000002",
            predicted_anomaly=True,
            anomaly_score=0.99,
        ),
        predictions[1],
    )
    with pytest.raises(ValueError, match="different predictions"):
        database.insert_model_run(metadata, conflicting_prediction)
    with pytest.raises(ValueError, match="at least one prediction"):
        database.insert_model_run(_sample_model_metadata("empty"), [])
    with pytest.raises(ValueError, match="unique"):
        database.insert_model_run(
            _sample_model_metadata("duplicate"),
            (predictions[0], predictions[0]),
        )
    with pytest.raises(TypeError, match="predictions"):
        database.insert_model_run(metadata, (object(),))  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="metadata"):
        database.insert_model_run(object(), predictions)  # type: ignore[arg-type]
    with pytest.raises(sqlite3.IntegrityError):
        database.insert_model_run(
            _sample_model_metadata("missing-event"),
            (
                ModelPrediction(
                    event_id="EVT-MISSING",
                    predicted_anomaly=False,
                    anomaly_score=0.1,
                ),
            ),
        )
    assert database.get_model_run("missing-event") is None
    assert database.count_model_runs() == 1


def test_model_run_query_validation_and_metadata_validation(
    tmp_path: Path,
) -> None:
    database = TelemetryDatabase(tmp_path / "test.db")
    assert database.fetch_model_runs() == []
    assert database.fetch_model_predictions("missing") == []

    with pytest.raises(ValueError, match="run_id"):
        database.get_model_run("   ")
    with pytest.raises(ValueError, match="run_id"):
        database.query_model_predictions("")
    with pytest.raises(ValueError, match="limit"):
        database.fetch_model_runs(limit=-1)
    with pytest.raises(ValueError, match="offset"):
        database.fetch_model_runs(offset=-1)
    with pytest.raises(ValueError, match="limit"):
        database.query_model_predictions("run-1", limit=-1)
    with pytest.raises(ValueError, match="offset"):
        database.query_model_predictions("run-1", offset=-1)

    with pytest.raises(ValueError, match="run_id"):
        _sample_model_metadata(" ")
    with pytest.raises(ValueError, match="feature_names"):
        ModelRunMetadata(
            run_id="run-1",
            created_at="2026-01-01T00:00:00Z",
            model_type="IsolationForest",
            feature_names=("response_time_ms", "response_time_ms"),
            n_estimators=10,
            max_samples="auto",
            contamination="auto",
            random_state=42,
            training_row_count=4,
        )
    with pytest.raises(ValueError, match="training_row_count"):
        ModelRunMetadata(
            run_id="run-1",
            created_at="2026-01-01T00:00:00Z",
            model_type="IsolationForest",
            feature_names=APPROVED_FEATURE_COLUMNS,
            n_estimators=10,
            max_samples="auto",
            contamination="auto",
            random_state=42,
            training_row_count=0,
        )
    with pytest.raises(ValueError, match="max_samples"):
        ModelRunMetadata(
            run_id="run-1",
            created_at="2026-01-01T00:00:00Z",
            model_type="IsolationForest",
            feature_names=APPROVED_FEATURE_COLUMNS,
            n_estimators=10,
            max_samples=float("inf"),
            contamination="auto",
            random_state=42,
            training_row_count=4,
        )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_samples": True},
        {"max_samples": "all"},
        {"max_samples": 0},
        {"max_samples": 1.5},
        {"contamination": True},
        {"contamination": "some"},
        {"contamination": 0.0},
        {"contamination": 0.75},
        {"contamination": float("nan")},
        {"random_state": -1},
        {"random_state": True},
    ],
)
def test_model_run_metadata_rejects_out_of_range_configuration(
    kwargs: dict[str, object],
) -> None:
    values: dict[str, object] = {
        "run_id": "run-1",
        "created_at": "2026-01-01T00:00:00Z",
        "model_type": "IsolationForest",
        "feature_names": APPROVED_FEATURE_COLUMNS,
        "n_estimators": 10,
        "max_samples": "auto",
        "contamination": "auto",
        "random_state": 42,
        "training_row_count": 4,
    }
    values.update(kwargs)

    with pytest.raises(ValueError):
        ModelRunMetadata(**values)  # type: ignore[arg-type]
