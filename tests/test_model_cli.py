"""Tests for the model-run command-line interface (Milestone 13.2)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from src.data.generate import generate_dataset
from src.data.storage import StoredModelRun, TelemetryDatabase
from src.models.cli import (
    DEFAULT_N_ESTIMATORS,
    DEFAULT_RANDOM_STATE,
    DEFAULT_TRAIN_FRACTION,
    format_model_run_summary,
    main,
)


def _seed_database(
    tmp_path: Path,
    *,
    name: str = "model-cli.db",
    n_events: int = 40,
    seed: int = 1320,
    include_labels: bool = True,
) -> TelemetryDatabase:
    events, labels = generate_dataset(
        n_events=n_events,
        anomaly_rate=0.25,
        seed=seed,
    )
    database = TelemetryDatabase(tmp_path / name)
    database.insert_events(events)
    if include_labels:
        database.insert_labels(labels)
    return database


def test_cli_stores_custom_run_and_prints_summary(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    database = _seed_database(tmp_path)
    labels_before = database.fetch_labels()

    exit_code = main(
        [
            "--db",
            str(database.db_path),
            "--run-id",
            "cli-custom-run",
            "--created-at",
            "2026-02-01T12:00:00+02:00",
            "--n-estimators",
            "10",
            "--random-state",
            "7",
            "--train-fraction",
            "0.75",
        ]
    )

    assert exit_code == 0
    output = capsys.readouterr().out
    assert "Model run: cli-custom-run" in output
    assert "Created at: 2026-02-01T10:00:00Z" in output
    assert "Model type: IsolationForest" in output
    assert "Trees (n_estimators): 10" in output
    assert "Random state: 7" in output
    assert "max_samples: auto" in output
    assert "contamination: auto" in output
    assert "Training split fraction: 0.75" in output
    assert "Training rows: 30" in output
    assert "Predictions: 10" in output

    stored_runs = database.fetch_model_runs()
    assert len(stored_runs) == 1
    stored = stored_runs[0]
    assert stored.run_id == "cli-custom-run"
    assert stored.created_at == "2026-02-01T10:00:00Z"
    assert stored.n_estimators == 10
    assert stored.max_samples == "auto"
    assert stored.contamination == "auto"
    assert stored.random_state == 7
    assert stored.training_row_count == 30
    assert stored.prediction_count == 10
    assert stored.predicted_anomaly_count == sum(
        1
        for prediction in database.fetch_model_predictions("cli-custom-run")
        if prediction.predicted_anomaly
    )
    assert f"Predicted anomalies: {stored.predicted_anomaly_count}" in output
    assert database.count_events() == 40
    assert database.count_labels() == 40
    assert database.fetch_labels() == labels_before


def test_cli_uses_dashboard_defaults_and_generated_run_id(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    database = _seed_database(tmp_path, n_events=20)

    assert main(["--db", str(database.db_path)]) == 0
    output = capsys.readouterr().out

    stored_runs = database.fetch_model_runs()
    assert len(stored_runs) == 1
    stored = stored_runs[0]
    assert re.fullmatch(r"cli-\d{8}T\d{12}Z", stored.run_id)
    assert stored.created_at.endswith("Z")
    assert stored.n_estimators == DEFAULT_N_ESTIMATORS
    assert stored.max_samples == "auto"
    assert stored.contamination == "auto"
    assert stored.random_state == DEFAULT_RANDOM_STATE
    assert stored.training_row_count == int(20 * DEFAULT_TRAIN_FRACTION)
    assert stored.prediction_count == 20 - int(
        20 * DEFAULT_TRAIN_FRACTION
    )
    assert f"Training split fraction: {DEFAULT_TRAIN_FRACTION:g}" in output
    assert "max_samples: auto" in output
    assert "contamination: auto" in output


def test_cli_does_not_read_evaluation_labels(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with_labels = _seed_database(
        tmp_path, name="with-labels.db", include_labels=True
    )
    without_labels = _seed_database(
        tmp_path, name="without-labels.db", include_labels=False
    )
    common_args = [
        "--run-id",
        "same-cli-run",
        "--created-at",
        "2026-01-01T00:00:00Z",
        "--n-estimators",
        "8",
        "--random-state",
        "5",
        "--train-fraction",
        "0.7",
    ]

    assert main(["--db", str(with_labels.db_path), *common_args]) == 0
    with_output = capsys.readouterr().out
    assert main(["--db", str(without_labels.db_path), *common_args]) == 0
    without_output = capsys.readouterr().out

    assert with_output == without_output
    with_run = with_labels.fetch_model_runs()[0]
    without_run = without_labels.fetch_model_runs()[0]
    assert with_run == without_run
    assert with_labels.fetch_model_predictions("same-cli-run") == (
        without_labels.fetch_model_predictions("same-cli-run")
    )
    assert with_labels.count_labels() == 40
    assert without_labels.count_labels() == 0


@pytest.mark.parametrize(
    "extra_args",
    [
        ["--n-estimators", "0"],
        ["--n-estimators", "501"],
        ["--trees", "0"],
        ["--random-state", "-1"],
        ["--random-state", str(2**32)],
        ["--train-fraction", "0.49"],
        ["--train-fraction", "0.951"],
        ["--train-fraction", "nan"],
        ["--train-fraction", "inf"],
    ],
)
def test_cli_rejects_out_of_range_configuration(
    tmp_path: Path,
    extra_args: list[str],
) -> None:
    database = _seed_database(tmp_path)

    with pytest.raises(SystemExit) as exc_info:
        main(["--db", str(database.db_path), *extra_args])

    assert exc_info.value.code == 2
    assert database.count_model_runs() == 0
    assert database.count_labels() == 40


def test_cli_accepts_trees_alias(tmp_path: Path) -> None:
    database = _seed_database(tmp_path)

    assert (
        main(
            [
                "--db",
                str(database.db_path),
                "--trees",
                "6",
                "--run-id",
                "alias-run",
            ]
        )
        == 0
    )
    assert database.fetch_model_runs()[0].n_estimators == 6


def test_cli_requires_existing_file_database(tmp_path: Path) -> None:
    missing = tmp_path / "missing.db"
    with pytest.raises(SystemExit) as exc_info:
        main(["--db", str(missing)])
    assert exc_info.value.code == 2
    assert not missing.exists()

    directory = tmp_path / "not-a-database"
    directory.mkdir()
    with pytest.raises(SystemExit) as exc_info:
        main(["--db", str(directory)])
    assert exc_info.value.code == 2
    assert directory.is_dir()


def test_cli_requires_at_least_three_telemetry_events(tmp_path: Path) -> None:
    database = _seed_database(tmp_path, n_events=2)

    with pytest.raises(SystemExit) as exc_info:
        main(["--db", str(database.db_path)])

    assert exc_info.value.code == 2
    assert database.count_model_runs() == 0
    assert database.count_events() == 2
    assert database.count_labels() == 2


def test_cli_replay_is_idempotent_and_conflicts_fail(
    tmp_path: Path,
) -> None:
    database = _seed_database(tmp_path)
    args = [
        "--db",
        str(database.db_path),
        "--run-id",
        "repeat-cli",
        "--created-at",
        "2026-01-01T00:00:00Z",
        "--n-estimators",
        "10",
        "--random-state",
        "7",
    ]

    assert main(args) == 0
    assert main(args) == 0
    first = database.fetch_model_runs()
    assert len(first) == 1
    first_predictions = database.fetch_model_predictions("repeat-cli")

    conflicting = list(args)
    conflicting[conflicting.index("7")] = "8"
    with pytest.raises(SystemExit) as exc_info:
        main(conflicting)

    assert exc_info.value.code == 2
    assert database.fetch_model_runs() == first
    assert database.fetch_model_predictions("repeat-cli") == first_predictions


def test_cli_rejects_invalid_run_id_and_created_at(tmp_path: Path) -> None:
    database = _seed_database(tmp_path)

    with pytest.raises(SystemExit) as exc_info:
        main(["--db", str(database.db_path), "--run-id", "   "])
    assert exc_info.value.code == 2

    with pytest.raises(SystemExit) as exc_info:
        main(
            [
                "--db",
                str(database.db_path),
                "--run-id",
                "bad-time",
                "--created-at",
                "not-a-timestamp",
            ]
        )
    assert exc_info.value.code == 2
    assert database.count_model_runs() == 0


def test_format_model_run_summary_validates_inputs() -> None:
    with pytest.raises(TypeError, match="StoredModelRun"):
        format_model_run_summary("not-a-run", train_fraction=0.8)  # type: ignore[arg-type]

    run = StoredModelRun(
        run_id="run-1",
        created_at="2026-01-01T00:00:00Z",
        model_type="IsolationForest",
        feature_names=("response_time_ms",),
        n_estimators=10,
        max_samples="auto",
        contamination="auto",
        random_state=7,
        training_row_count=30,
        prediction_count=10,
        predicted_anomaly_count=2,
    )
    with pytest.raises(ValueError, match="finite"):
        format_model_run_summary(run, train_fraction=float("nan"))
    assert "Model run: run-1" in format_model_run_summary(
        run, train_fraction=0.75
    )
