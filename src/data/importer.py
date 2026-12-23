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
from typing import Sequence, TypeVar

from src.data.generate import GroundTruthLabel, TelemetryEvent
from src.data.ingestion import (
    CsvStream,
    IngestionResult,
    RowIssue,
    read_labels_csv,
    read_labels_csv_stream,
    read_telemetry_csv,
    read_telemetry_csv_stream,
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

ItemT = TypeVar("ItemT")


@dataclass(frozen=True, slots=True)
class ImportSummary:
    """Summary of one CSV-to-SQLite import run."""

    telemetry: IngestionResult[TelemetryEvent]
    labels: IngestionResult[GroundTruthLabel]
    events_inserted: InsertSummary
    labels_inserted: InsertSummary
    label_issues: tuple[RowIssue, ...]


def _empty_ingestion_result() -> IngestionResult[ItemT]:
    """Return an empty ingestion result for an omitted stream."""
    return IngestionResult(records=[], issues=[], total_rows=0)


def _import_parsed_results(
    telemetry_result: IngestionResult[TelemetryEvent],
    label_result: IngestionResult[GroundTruthLabel],
    db_path: str | Path,
) -> ImportSummary:
    """Store already-validated telemetry and labels in SQLite."""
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
    return _import_parsed_results(telemetry_result, label_result, db_path)


def import_csv_streams(
    telemetry_stream: CsvStream | None = None,
    labels_stream: CsvStream | None = None,
    db_path: str | Path = DEFAULT_DATABASE_PATH,
    *,
    telemetry_source_name: str = "<uploaded telemetry CSV>",
    labels_source_name: str = "<uploaded labels CSV>",
) -> ImportSummary:
    """Validate uploaded CSV streams and import them into SQLite.

    Either stream may be supplied independently. Both streams are validated
    before any database writes occur, so an invalid upload does not partially
    import the other file. Evaluation-label CSV rows are always stored only in
    the separate ``evaluation_labels`` table and never as telemetry events.

    Seekable streams are rewound before reading, which makes repeated uploads
    of the same in-memory object safe. Duplicate events and labels are skipped
    via the existing ingestion and SQLite rules, and labels without a matching
    stored telemetry event are reported as label issues.
    """
    if telemetry_stream is None and labels_stream is None:
        raise ValueError("at least one CSV stream must be provided")

    if telemetry_stream is None:
        telemetry_result: IngestionResult[TelemetryEvent] = (
            _empty_ingestion_result()
        )
    else:
        telemetry_result = read_telemetry_csv_stream(
            telemetry_stream, source_name=telemetry_source_name
        )

    if labels_stream is None:
        label_result: IngestionResult[GroundTruthLabel] = (
            _empty_ingestion_result()
        )
    else:
        label_result = read_labels_csv_stream(
            labels_stream, source_name=labels_source_name
        )

    return _import_parsed_results(telemetry_result, label_result, db_path)


def import_telemetry_stream(
    stream: CsvStream,
    db_path: str | Path = DEFAULT_DATABASE_PATH,
    *,
    source_name: str = "<uploaded telemetry CSV>",
) -> ImportSummary:
    """Validate and import telemetry from one stream only.

    No evaluation labels are read or modified by this helper.
    """
    return import_csv_streams(
        telemetry_stream=stream,
        db_path=db_path,
        telemetry_source_name=source_name,
    )


def import_labels_stream(
    stream: CsvStream,
    db_path: str | Path = DEFAULT_DATABASE_PATH,
    *,
    source_name: str = "<uploaded labels CSV>",
) -> ImportSummary:
    """Validate and import evaluation labels from one stream only.

    Labels are matched against already stored telemetry events and are never
    inserted into the telemetry table.
    """
    return import_csv_streams(
        labels_stream=stream,
        db_path=db_path,
        labels_source_name=source_name,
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
