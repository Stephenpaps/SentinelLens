"""Cross-interface parity and reproducibility tests for model runs (Task 13.3)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import src.dashboard.ui as dashboard_ui
import src.models.cli as model_cli
import src.models.pipeline as model_pipeline
from src.data.generate import generate_dataset
from src.data.storage import TelemetryDatabase
from src.models.isolation_forest import IsolationForestConfig

_RUN_COLUMNS = (
    "run_id, created_at, model_type, feature_names_json, n_estimators, "
    "max_samples_json, contamination_json, random_state, training_row_count, "
    "prediction_count, predicted_anomaly_count"
)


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


def _configure_dashboard(
    at: AppTest,
    *,
    n_estimators: int,
    random_state: int,
    train_fraction: float,
) -> AppTest:
    at = _number_input(at, "model_n_estimators").set_value(n_estimators).run()
    at = _number_input(at, "model_random_state").set_value(random_state).run()
    at = _number_input(at, "model_train_fraction").set_value(
        train_fraction
    ).run()
    assert not at.exception
    return at


def _seed_database(
    tmp_path: Path,
    *,
    name: str,
    include_labels: bool,
    n_events: int = 24,
    seed: int = 1330,
) -> tuple[TelemetryDatabase, list[str]]:
    events, labels = generate_dataset(
        n_events=n_events, anomaly_rate=0.25, seed=seed
    )
    database = TelemetryDatabase(tmp_path / name)
    database.insert_events(events)
    if include_labels:
        database.insert_labels(labels)
    return database, [event.event_id for event in events]


def _raw_run_rows(
    db_path: Path,
    run_id: str,
) -> tuple[tuple[object, ...], tuple[tuple[object, ...], ...]]:
    with sqlite3.connect(db_path) as connection:
        run_rows = connection.execute(
            f"SELECT {_RUN_COLUMNS} FROM model_runs WHERE run_id = ?",
            (run_id,),
        ).fetchall()
        prediction_rows = connection.execute(
            """
            SELECT run_id, event_id, predicted_anomaly, anomaly_score
            FROM model_predictions
            WHERE run_id = ?
            ORDER BY event_id
            """,
            (run_id,),
        ).fetchall()
    assert len(run_rows) == 1
    return run_rows[0], tuple(prediction_rows)


def test_dashboard_and_cli_share_pipeline_and_configuration_semantics(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert (
        model_cli.run_isolation_forest_pipeline
        is model_pipeline.run_isolation_forest_pipeline
    )
    assert (
        dashboard_ui.run_isolation_forest_pipeline
        is model_pipeline.run_isolation_forest_pipeline
    )
    database, event_ids = _seed_database(
        tmp_path, name="shared-pipeline.db", include_labels=True
    )

    real_pipeline = model_pipeline.run_isolation_forest_pipeline
    dashboard_calls: list[tuple[TelemetryDatabase, dict[str, object]]] = []

    def capture_dashboard(database_arg, **kwargs):
        dashboard_calls.append((database_arg, kwargs))
        return real_pipeline(database_arg, **kwargs)

    monkeypatch.setattr(
        dashboard_ui,
        "run_isolation_forest_pipeline",
        capture_dashboard,
    )
    at = _run_ui(database.db_path)
    at = _configure_dashboard(
        at, n_estimators=7, random_state=13, train_fraction=0.6
    )
    at = _model_button(at).click().run()
    assert not at.exception

    assert len(dashboard_calls) == 1
    dashboard_database, dashboard_kwargs = dashboard_calls[0]
    assert isinstance(dashboard_database, TelemetryDatabase)
    dashboard_config = dashboard_kwargs["config"]
    assert isinstance(dashboard_config, IsolationForestConfig)
    assert dashboard_config == IsolationForestConfig(
        n_estimators=7,
        max_samples="auto",
        contamination="auto",
        random_state=13,
    )
    assert dashboard_kwargs["train_fraction"] == 0.6
    assert str(dashboard_kwargs["run_id"]).startswith("dashboard-")
    assert "created_at" in dashboard_kwargs

    cli_calls: list[tuple[TelemetryDatabase, dict[str, object]]] = []

    def capture_cli(database_arg, **kwargs):
        cli_calls.append((database_arg, kwargs))
        return real_pipeline(database_arg, **kwargs)

    monkeypatch.setattr(
        model_cli, "run_isolation_forest_pipeline", capture_cli
    )
    assert (
        model_cli.main(
            [
                "--db",
                str(database.db_path),
                "--run-id",
                "cli-parity",
                "--created-at",
                "2026-12-27T09:00:00Z",
                "--n-estimators",
                "7",
                "--random-state",
                "13",
                "--train-fraction",
                "0.6",
            ]
        )
        == 0
    )
    output = capsys.readouterr().out
    assert "Model run: cli-parity" in output

    assert len(cli_calls) == 1
    cli_database, cli_kwargs = cli_calls[0]
    assert isinstance(cli_database, TelemetryDatabase)
    cli_config = cli_kwargs["config"]
    assert isinstance(cli_config, IsolationForestConfig)
    assert cli_config == dashboard_config
    assert cli_config.max_samples == "auto"
    assert cli_config.contamination == "auto"
    assert cli_kwargs["train_fraction"] == dashboard_kwargs["train_fraction"]
    assert cli_kwargs["run_id"] == "cli-parity"
    assert cli_kwargs["created_at"] == "2026-12-27T09:00:00Z"

    assert database.count_events() == len(event_ids)
    assert database.count_labels() == len(event_ids)
    assert database.count_model_runs() == 2


def test_same_config_and_run_id_replay_is_byte_identical_and_label_free(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with_labels, event_ids = _seed_database(
        tmp_path,
        name="with-labels.db",
        include_labels=True,
        seed=1331,
    )
    without_labels, _ = _seed_database(
        tmp_path,
        name="without-labels.db",
        include_labels=False,
        seed=1331,
    )
    labels_before = with_labels.fetch_labels()

    at = _run_ui(with_labels.db_path)
    at = _configure_dashboard(
        at, n_estimators=7, random_state=13, train_fraction=0.6
    )
    at = _model_button(at).click().run()
    assert not at.exception

    stored_runs = with_labels.fetch_model_runs()
    assert len(stored_runs) == 1
    dashboard_run = stored_runs[0]
    assert dashboard_run.run_id.startswith("dashboard-")
    assert dashboard_run.n_estimators == 7
    assert dashboard_run.random_state == 13
    assert dashboard_run.max_samples == "auto"
    assert dashboard_run.contamination == "auto"
    assert dashboard_run.training_row_count == 14
    assert dashboard_run.prediction_count == 10
    dashboard_rows = _raw_run_rows(
        with_labels.db_path, dashboard_run.run_id
    )

    replay_args = [
        "--db",
        str(without_labels.db_path),
        "--run-id",
        dashboard_run.run_id,
        "--created-at",
        dashboard_run.created_at,
        "--n-estimators",
        "7",
        "--random-state",
        "13",
        "--train-fraction",
        "0.6",
    ]
    assert model_cli.main(replay_args) == 0
    first_cli_output = capsys.readouterr().out
    assert f"Model run: {dashboard_run.run_id}" in first_cli_output
    assert "Training split fraction: 0.6" in first_cli_output

    cli_run = without_labels.get_model_run(dashboard_run.run_id)
    assert cli_run == dashboard_run
    cli_rows = _raw_run_rows(
        without_labels.db_path, dashboard_run.run_id
    )
    assert cli_rows == dashboard_rows
    assert (
        with_labels.fetch_model_predictions(dashboard_run.run_id)
        == without_labels.fetch_model_predictions(dashboard_run.run_id)
    )

    # Replaying the identical run on the same database is idempotent and does
    # not alter the stored run or predictions.
    assert model_cli.main(replay_args) == 0
    second_cli_output = capsys.readouterr().out
    assert second_cli_output == first_cli_output
    assert without_labels.count_model_runs() == 1
    assert (
        _raw_run_rows(without_labels.db_path, dashboard_run.run_id)
        == cli_rows
    )

    assert with_labels.count_events() == len(event_ids)
    assert with_labels.count_labels() == len(event_ids)
    assert with_labels.fetch_labels() == labels_before
    assert without_labels.count_events() == len(event_ids)
    assert without_labels.count_labels() == 0


def test_configuration_changes_affect_only_new_runs_and_preserve_history(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    database, event_ids = _seed_database(
        tmp_path, name="immutable-runs.db", include_labels=True, seed=1332
    )
    labels_before = database.fetch_labels()

    at = _run_ui(database.db_path)
    at = _configure_dashboard(
        at, n_estimators=7, random_state=13, train_fraction=0.6
    )
    at = _model_button(at).click().run()
    assert not at.exception
    first_runs = database.fetch_model_runs()
    assert len(first_runs) == 1
    first = first_runs[0]
    first_snapshot = _raw_run_rows(database.db_path, first.run_id)

    assert (
        model_cli.main(
            [
                "--db",
                str(database.db_path),
                "--run-id",
                "cli-compare",
                "--created-at",
                "2026-12-27T09:00:00Z",
                "--n-estimators",
                "9",
                "--random-state",
                "21",
                "--train-fraction",
                "0.7",
            ]
        )
        == 0
    )
    capsys.readouterr()

    after_cli = database.fetch_model_runs()
    assert len(after_cli) == 2
    assert database.get_model_run(first.run_id) == first
    assert _raw_run_rows(database.db_path, first.run_id) == first_snapshot
    second = database.get_model_run("cli-compare")
    assert second is not None
    assert second.n_estimators == 9
    assert second.random_state == 21
    assert second.max_samples == "auto"
    assert second.contamination == "auto"
    assert second.training_row_count == 16
    assert second.prediction_count == 8
    second_snapshot = _raw_run_rows(database.db_path, second.run_id)

    at = _run_ui(database.db_path)
    at = _configure_dashboard(
        at, n_estimators=5, random_state=99, train_fraction=0.75
    )
    at = _model_button(at).click().run()
    assert not at.exception

    after_dashboard = database.fetch_model_runs()
    assert len(after_dashboard) == 3
    assert _raw_run_rows(database.db_path, first.run_id) == first_snapshot
    assert _raw_run_rows(database.db_path, second.run_id) == second_snapshot
    third = next(
        run
        for run in after_dashboard
        if run.run_id not in {first.run_id, second.run_id}
    )
    assert third.run_id.startswith("dashboard-")
    assert third.n_estimators == 5
    assert third.random_state == 99
    assert third.max_samples == "auto"
    assert third.contamination == "auto"
    assert third.training_row_count == 18
    assert third.prediction_count == 6

    runs_frame = next(
        frame.value
        for frame in at.dataframe
        if "run_id" in frame.value.columns
    )
    rows = runs_frame.to_dict("records")
    assert {row["run_id"] for row in rows} == {
        first.run_id,
        second.run_id,
        third.run_id,
    }
    assert {row["n_estimators"] for row in rows} == {5, 7, 9}
    assert {row["random_state"] for row in rows} == {13, 21, 99}
    assert all(row["max_samples"] == "auto" for row in rows)
    assert all(row["contamination"] == "auto" for row in rows)

    assert database.count_events() == len(event_ids)
    assert database.count_labels() == len(event_ids)
    assert database.fetch_labels() == labels_before
