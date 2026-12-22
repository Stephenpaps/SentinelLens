"""Import SentinelLens CSV telemetry and labels into SQLite.

Run from the project root:

    python -m src.data.importer \
        --telemetry data/raw/telemetry.csv \
        --labels data/raw/labels.csv \
        --db data/sentinel_lens.db
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from src.data.generate import GroundTruthLabel, TelemetryEvent
from src.data.ingestion import (
    IngestionResult,
    RowIssue,
    read_labels_csv,
    read_telemetry_csv,
)
from src.data.storage import (
    DEFAULT_DATABASE_PATH,
    InsertSummary,
    TelemetryDatabase,
)

DEFAULT_TELEMETRY_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "raw" / "telemetry.csv"
)
DEFAULT_LABELS_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "raw" / "labels.csv"
)


@dataclass(frozen=True, slots=True)
class ImportSummary:
    """Summary of one CSV-to-SQLite import run."""

    telemetry: IngestionResult[TelemetryEvent]
    labels: IngestionResult[GroundTruthLabel]
    events_inserted: InsertSummary
    labels_inserted: InsertSummary
    label_issues: tuple[RowIssue, ...]


def import_csv_dataset(
    telemetry_path: str | Path,
    labels_path: str | Path,
    db_path: str | Path = DEFAULT_DATABASE_PATH,
) -> ImportSummary:
    """Validate CSV files and import telemetry and labels into SQLite.

    Telemetry is inserted before labels so foreign-key checks can pass. Labels
    whose event ID is not present in SQLite are skipped and reported as
    label issues. Rows with malformed values or duplicate IDs are skipped by
    the ingestion layer and included in the returned summary.
    """
    telemetry_result = read_telemetry_csv(telemetry_path)
    label_result = read_labels_csv(labels_path)

    database = TelemetryDatabase(db_path)
    events_inserted = database.insert_events(telemetry_result.records)

    stored_ids = database.event_ids()
    valid_labels: list[GroundTruthLabel] = []
    extra_label_issues = list(label_result.issues)
    for label in label_result.records:
        if label.event_id not in stored_ids:
            extra_label_issues.append(
                RowIssue(
                    row_number=None,
                    event_id=label.event_id,
                    message=(
                        "label has no matching stored telemetry event "
                        "and was skipped"
                    ),
                )
            )
            continue
        valid_labels.append(label)

    labels_inserted = database.insert_labels(valid_labels)
    return ImportSummary(
        telemetry=telemetry_result,
        labels=label_result,
        events_inserted=events_inserted,
        labels_inserted=labels_inserted,
        label_issues=tuple(extra_label_issues),
    )


def build_parser() -> argparse.ArgumentParser:
    """Create the importer command-line parser."""
    parser = argparse.ArgumentParser(
        description="Import SentinelLens telemetry CSV files into SQLite."
    )
    parser.add_argument(
        "--telemetry",
        type=Path,
        default=DEFAULT_TELEMETRY_PATH,
        help=f"Telemetry CSV path (default: {DEFAULT_TELEMETRY_PATH})",
    )
    parser.add_argument(
        "--labels",
        type=Path,
        default=DEFAULT_LABELS_PATH,
        help=f"Labels CSV path (default: {DEFAULT_LABELS_PATH})",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DATABASE_PATH,
        help=f"SQLite database path (default: {DEFAULT_DATABASE_PATH})",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CSV-to-SQLite import from the command line."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        summary = import_csv_dataset(args.telemetry, args.labels, args.db)
    except FileNotFoundError as exc:
        parser.error(f"CSV file not found: {exc.filename}")
    except ValueError as exc:
        parser.error(str(exc))

    print(f"Telemetry rows read: {summary.telemetry.total_rows}")
    print(
        "Telemetry inserted: "
        f"{summary.events_inserted.inserted} "
        f"(skipped duplicates: {summary.events_inserted.skipped}, "
        f"invalid rows: {summary.telemetry.issue_count})"
    )
    print(f"Labels read: {summary.labels.total_rows}")
    print(
        "Labels inserted: "
        f"{summary.labels_inserted.inserted} "
        f"(skipped duplicates: {summary.labels_inserted.skipped}, "
        f"issues: {len(summary.label_issues)})"
    )
    print(f"Database: {args.db}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
