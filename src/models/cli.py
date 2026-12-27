"""Command-line interface for database-backed Isolation Forest runs.

The CLI reads stored telemetry only and delegates to the existing
``run_isolation_forest_pipeline()`` function. Evaluation labels are never read
or passed to training or prediction, and the database must already exist.
"""

from __future__ import annotations

import argparse
import math
import sqlite3
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

from src.data.storage import (
    DEFAULT_DATABASE_PATH,
    StoredModelRun,
    TelemetryDatabase,
)
from src.models.isolation_forest import IsolationForestConfig
from src.models.pipeline import run_isolation_forest_pipeline

MIN_N_ESTIMATORS = 1
MAX_N_ESTIMATORS = 500
DEFAULT_N_ESTIMATORS = 100
MIN_RANDOM_STATE = 0
MAX_RANDOM_STATE = 2**32 - 1
DEFAULT_RANDOM_STATE = 42
MIN_TRAIN_FRACTION = 0.5
MAX_TRAIN_FRACTION = 0.95
DEFAULT_TRAIN_FRACTION = 0.8
MIN_TELEMETRY_EVENTS = 3


def _default_run_id(now: datetime) -> str:
    """Return a unique dashboard-style run ID using a UTC timestamp."""
    return "cli-" + now.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def format_model_run_summary(
    stored_run: StoredModelRun,
    *,
    train_fraction: float,
) -> str:
    """Format the stored model-run summary printed by the CLI."""
    if not isinstance(stored_run, StoredModelRun):
        raise TypeError("stored_run must be a StoredModelRun")
    if (
        isinstance(train_fraction, bool)
        or not isinstance(train_fraction, (int, float))
        or not math.isfinite(float(train_fraction))
    ):
        raise ValueError("train_fraction must be a finite number")
    return "\n".join(
        [
            f"Model run: {stored_run.run_id}",
            f"Created at: {stored_run.created_at}",
            f"Model type: {stored_run.model_type}",
            f"Trees (n_estimators): {stored_run.n_estimators}",
            f"Random state: {stored_run.random_state}",
            f"max_samples: {stored_run.max_samples}",
            f"contamination: {stored_run.contamination}",
            f"Training split fraction: {float(train_fraction):g}",
            f"Training rows: {stored_run.training_row_count}",
            f"Predictions: {stored_run.prediction_count}",
            f"Predicted anomalies: {stored_run.predicted_anomaly_count}",
        ]
    )


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description=(
            "Train and store an Isolation Forest model run from stored "
            "SentinelLens telemetry without reading evaluation labels."
        )
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DATABASE_PATH,
        help=f"Existing SQLite database path (default: {DEFAULT_DATABASE_PATH})",
    )
    parser.add_argument(
        "--run-id",
        default=None,
        help="Run ID to store (default: a unique cli-<UTC timestamp> ID)",
    )
    parser.add_argument(
        "--created-at",
        default=None,
        help="Optional ISO 8601 run timestamp for reproducible replays",
    )
    parser.add_argument(
        "--n-estimators",
        "--trees",
        dest="n_estimators",
        type=int,
        default=DEFAULT_N_ESTIMATORS,
        metavar="N",
        help=(
            f"Isolation Forest trees, {MIN_N_ESTIMATORS}-{MAX_N_ESTIMATORS} "
            f"(default: {DEFAULT_N_ESTIMATORS})"
        ),
    )
    parser.add_argument(
        "--random-state",
        type=int,
        default=DEFAULT_RANDOM_STATE,
        metavar="N",
        help=(
            f"Random state, {MIN_RANDOM_STATE}-{MAX_RANDOM_STATE} "
            f"(default: {DEFAULT_RANDOM_STATE})"
        ),
    )
    parser.add_argument(
        "--train-fraction",
        type=float,
        default=DEFAULT_TRAIN_FRACTION,
        metavar="F",
        help=(
            f"Chronological training split fraction, "
            f"{MIN_TRAIN_FRACTION:.2f}-{MAX_TRAIN_FRACTION:.2f} "
            f"(default: {DEFAULT_TRAIN_FRACTION:.2f})"
        ),
    )
    return parser


def _validate_configuration(
    parser: argparse.ArgumentParser,
    args: argparse.Namespace,
) -> None:
    """Reject configuration outside the dashboard-supported bounds."""
    if not MIN_N_ESTIMATORS <= args.n_estimators <= MAX_N_ESTIMATORS:
        parser.error(
            f"--n-estimators must be between {MIN_N_ESTIMATORS} and "
            f"{MAX_N_ESTIMATORS}"
        )
    if not MIN_RANDOM_STATE <= args.random_state <= MAX_RANDOM_STATE:
        parser.error(
            f"--random-state must be between {MIN_RANDOM_STATE} and "
            f"{MAX_RANDOM_STATE}"
        )
    fraction = args.train_fraction
    if not math.isfinite(fraction) or not (
        MIN_TRAIN_FRACTION <= fraction <= MAX_TRAIN_FRACTION
    ):
        parser.error(
            f"--train-fraction must be between {MIN_TRAIN_FRACTION:.2f} and "
            f"{MAX_TRAIN_FRACTION:.2f}"
        )


def main(argv: Sequence[str] | None = None) -> int:
    """Run the database-backed model pipeline from the command line."""
    parser = build_parser()
    args = parser.parse_args(argv)
    _validate_configuration(parser, args)

    if not args.db.exists():
        parser.error(f"database file not found: {args.db}")
    if not args.db.is_file():
        parser.error(f"database path is not a file: {args.db}")

    now = datetime.now(timezone.utc)
    run_id = args.run_id if args.run_id is not None else _default_run_id(now)
    created_at = args.created_at if args.created_at is not None else now
    try:
        database = TelemetryDatabase(args.db)
        if database.count_events() < MIN_TELEMETRY_EVENTS:
            parser.error(
                f"at least {MIN_TELEMETRY_EVENTS} stored telemetry events "
                "are required"
            )
        config = IsolationForestConfig(
            n_estimators=args.n_estimators,
            random_state=args.random_state,
        )
        result = run_isolation_forest_pipeline(
            database,
            run_id=run_id,
            config=config,
            train_fraction=args.train_fraction,
            created_at=created_at,
        )
    except (TypeError, ValueError, sqlite3.Error, OSError) as exc:
        parser.error(f"model run failed: {exc}")

    print(
        format_model_run_summary(
            result.stored_run,
            train_fraction=args.train_fraction,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "DEFAULT_N_ESTIMATORS",
    "DEFAULT_RANDOM_STATE",
    "DEFAULT_TRAIN_FRACTION",
    "MAX_N_ESTIMATORS",
    "MAX_RANDOM_STATE",
    "MAX_TRAIN_FRACTION",
    "MIN_N_ESTIMATORS",
    "MIN_RANDOM_STATE",
    "MIN_TELEMETRY_EVENTS",
    "MIN_TRAIN_FRACTION",
    "build_parser",
    "format_model_run_summary",
    "main",
]
