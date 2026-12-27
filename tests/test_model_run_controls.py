"""Tests for configurable dashboard model-run controls (Milestone 13.1)."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from src.data.generate import generate_dataset
from src.data.storage import TelemetryDatabase

DEFAULT_TREES = 100
DEFAULT_RANDOM_STATE = 42
DEFAULT_TRAIN_FRACTION = 0.8


def _run_ui(db_path: Path) -> AppTest:
    script = (
        "from src.dashboard.ui import render_dashboard\n"
        f"render_dashboard(db_path={str(db_path)!r})\n"
    )
    return AppTest.from_string(script, default_timeout=15).run()


def _number_input(at: AppTest, key: str):
    return next(
        number_input
        for number_input in at.number_input
        if number_input.key == key
    )


def _model_button(at: AppTest):
    return next(
        button
        for button in at.button
        if button.label == "Train Isolation Forest and store predictions"
    )


def _seed_database(
    tmp_path: Path, *, n_events: int, seed: int
) -> tuple[Path, list[str]]:
    events, labels = generate_dataset(
        n_events=n_events, anomaly_rate=0.25, seed=seed
    )
    db_path = tmp_path / f"controls-{seed}.db"
    database = TelemetryDatabase(db_path)
    database.insert_events(events)
    database.insert_labels(labels)
    return db_path, [event.event_id for event in events]


def test_dashboard_model_controls_default_to_existing_configuration(
    tmp_path: Path,
) -> None:
    db_path, event_ids = _seed_database(tmp_path, n_events=12, seed=1301)

    at = _run_ui(db_path)
    assert not at.exception

    assert _number_input(at, "model_n_estimators").value == DEFAULT_TREES
    assert _number_input(at, "model_random_state").value == DEFAULT_RANDOM_STATE
    assert (
        _number_input(at, "model_train_fraction").value
        == DEFAULT_TRAIN_FRACTION
    )
    assert any(
        "max_samples and contamination stay fixed at 'auto'" in caption.value
        for caption in at.caption
    )

    at = _model_button(at).click().run()
    assert not at.exception

    stored_runs = TelemetryDatabase(db_path).fetch_model_runs()
    assert len(stored_runs) == 1
    stored = stored_runs[0]
    assert stored.run_id.startswith("dashboard-")
    assert stored.n_estimators == DEFAULT_TREES
    assert stored.max_samples == "auto"
    assert stored.contamination == "auto"
    assert stored.random_state == DEFAULT_RANDOM_STATE
    assert stored.training_row_count == int(12 * DEFAULT_TRAIN_FRACTION)
    assert stored.prediction_count == 12 - int(
        12 * DEFAULT_TRAIN_FRACTION
    )
    assert TelemetryDatabase(db_path).count_events() == len(event_ids)
    assert TelemetryDatabase(db_path).count_labels() == 12


def test_dashboard_model_controls_store_custom_configuration(
    tmp_path: Path,
) -> None:
    db_path, event_ids = _seed_database(tmp_path, n_events=20, seed=1302)

    at = _run_ui(db_path)
    assert not at.exception
    at = _number_input(at, "model_n_estimators").set_value(7).run()
    at = _number_input(at, "model_random_state").set_value(13).run()
    at = _number_input(at, "model_train_fraction").set_value(0.6).run()
    assert not at.exception

    at = _model_button(at).click().run()
    assert not at.exception
    assert any(
        "Model run dashboard-" in message.value
        and "8 predictions" in message.value
        for message in at.success
    )

    database = TelemetryDatabase(db_path)
    stored_runs = database.fetch_model_runs()
    assert len(stored_runs) == 1
    stored = stored_runs[0]
    assert stored.n_estimators == 7
    assert stored.max_samples == "auto"
    assert stored.contamination == "auto"
    assert stored.random_state == 13
    assert stored.training_row_count == 12
    assert stored.prediction_count == 8
    assert database.count_events() == len(event_ids)
    assert database.count_labels() == 20

    # Stored predictions match the configured held-out count and stay separate
    # from evaluation labels.
    predictions = database.fetch_model_predictions(stored.run_id)
    assert len(predictions) == 8
    assert all(not hasattr(row, "is_anomaly") for row in predictions)

    runs_frame = next(
        frame.value
        for frame in at.dataframe
        if "run_id" in frame.value.columns
    )
    assert runs_frame.to_dict("records")[0]["n_estimators"] == 7
    assert runs_frame.to_dict("records")[0]["random_state"] == 13


def test_dashboard_model_controls_apply_to_next_run_only(
    tmp_path: Path,
) -> None:
    db_path, _ = _seed_database(tmp_path, n_events=12, seed=1303)

    at = _run_ui(db_path)
    assert not at.exception
    at = _model_button(at).click().run()
    assert not at.exception
    first_runs = TelemetryDatabase(db_path).fetch_model_runs()
    assert len(first_runs) == 1
    first = first_runs[0]

    at = _number_input(at, "model_n_estimators").set_value(5).run()
    at = _number_input(at, "model_random_state").set_value(99).run()
    at = _number_input(at, "model_train_fraction").set_value(0.75).run()
    assert not at.exception
    at = _model_button(at).click().run()
    assert not at.exception

    database = TelemetryDatabase(db_path)
    stored_runs = database.fetch_model_runs()
    assert len(stored_runs) == 2
    by_id = {run.run_id: run for run in stored_runs}
    assert first.run_id in by_id
    assert by_id[first.run_id] == first
    second = next(run for run in stored_runs if run.run_id != first.run_id)
    assert second.n_estimators == 5
    assert second.random_state == 99
    assert second.max_samples == "auto"
    assert second.contamination == "auto"
    assert second.training_row_count == int(12 * 0.75)
    assert second.prediction_count == 12 - int(12 * 0.75)
    assert database.count_labels() == 12
