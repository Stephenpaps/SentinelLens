"""Canonical CSV export for stored SentinelLens telemetry and labels.

Exports use the same headers and row formats accepted by the CSV ingestion and
import layers, so an exported file can be re-imported into a fresh database.
Telemetry and evaluation labels are always exported to separate files, and
collected request metadata (endpoint, HTTP method, response status, test-run
ID) is intentionally excluded from canonical CSV exports. The SQLite database
is only read and is never modified by export.
"""

from __future__ import annotations

import argparse
import csv
import io
import os
import sqlite3
import tempfile
from collections.abc import Iterable, Sequence
from pathlib import Path

from src.data.generate import (
    LABEL_COLUMNS,
    TELEMETRY_COLUMNS,
    GroundTruthLabel,
    TelemetryEvent,
)
from src.data.storage import DEFAULT_DATABASE_PATH, TelemetryDatabase

TELEMETRY_EXPORT_FILENAME = "sentinel_telemetry.csv"
LABELS_EXPORT_FILENAME = "sentinel_labels.csv"


def _render_rows(
    fieldnames: Sequence[str], rows: Sequence[dict[str, object]]
) -> str:
    """Render row dictionaries as canonical CSV text with a header row."""
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def render_telemetry_csv(events: Iterable[TelemetryEvent]) -> str:
    """Return telemetry events as canonical import-compatible CSV text.

    Only the canonical ``TELEMETRY_COLUMNS`` are written. Evaluation labels and
    collected request metadata are never included.
    """
    rows: list[dict[str, object]] = []
    for index, event in enumerate(events):
        if not isinstance(event, TelemetryEvent):
            raise TypeError(f"events[{index}] must be a TelemetryEvent")
        rows.append(event.to_row())
    return _render_rows(TELEMETRY_COLUMNS, rows)


def render_labels_csv(labels: Iterable[GroundTruthLabel]) -> str:
    """Return evaluation labels as canonical import-compatible CSV text."""
    rows: list[dict[str, object]] = []
    for index, label in enumerate(labels):
        if not isinstance(label, GroundTruthLabel):
            raise TypeError(f"labels[{index}] must be a GroundTruthLabel")
        rows.append(label.to_row())
    return _render_rows(LABEL_COLUMNS, rows)


def _write_text_atomically(path: str | os.PathLike[str], text: str) -> None:
    """Write UTF-8 CSV text to ``path`` via a temporary file and replace."""
    target = Path(path)
    if target.exists() and target.is_dir():
        raise IsADirectoryError(f"Export path is a directory: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=target.parent,
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary_path = Path(handle.name)
            handle.write(text)
        os.replace(temporary_path, target)
    except BaseException:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise


def export_telemetry_csv(
    database: TelemetryDatabase,
    path: str | os.PathLike[str],
) -> int:
    """Export stored telemetry events to ``path`` and return the row count.

    The file is written atomically and contains only canonical telemetry
    columns in deterministic timestamp/event-ID order.
    """
    if not isinstance(database, TelemetryDatabase):
        raise TypeError("database must be a TelemetryDatabase")
    events = database.fetch_events()
    _write_text_atomically(path, render_telemetry_csv(events))
    return len(events)


def export_labels_csv(
    database: TelemetryDatabase,
    path: str | os.PathLike[str],
) -> int:
    """Export stored evaluation labels to ``path`` and return the row count.

    Labels are exported only to their own canonical CSV file, separate from
    telemetry, in deterministic event-ID order.
    """
    if not isinstance(database, TelemetryDatabase):
        raise TypeError("database must be a TelemetryDatabase")
    labels = database.fetch_labels()
    _write_text_atomically(path, render_labels_csv(labels))
    return len(labels)


def build_telemetry_csv_export(database: TelemetryDatabase) -> str:
    """Return all stored telemetry events as canonical CSV text (read-only)."""
    if not isinstance(database, TelemetryDatabase):
        raise TypeError("database must be a TelemetryDatabase")
    return render_telemetry_csv(database.fetch_events())


def build_labels_csv_export(database: TelemetryDatabase) -> str:
    """Return all stored evaluation labels as canonical CSV text (read-only)."""
    if not isinstance(database, TelemetryDatabase):
        raise TypeError("database must be a TelemetryDatabase")
    return render_labels_csv(database.fetch_labels())


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description=(
            "Export stored SentinelLens telemetry and evaluation labels as "
            "canonical CSV files."
        )
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DATABASE_PATH,
        help=f"SQLite database path (default: {DEFAULT_DATABASE_PATH})",
    )
    parser.add_argument(
        "--telemetry-out",
        type=Path,
        default=None,
        help="Optional path for the canonical telemetry CSV export",
    )
    parser.add_argument(
        "--labels-out",
        type=Path,
        default=None,
        help="Optional path for the canonical evaluation-label CSV export",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the SQLite-to-CSV export from the command line."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.telemetry_out is None and args.labels_out is None:
        parser.error(
            "at least one of --telemetry-out or --labels-out is required"
        )
    if not args.db.exists():
        parser.error(f"database file not found: {args.db}")
    if args.db.is_dir():
        parser.error(f"database path is a directory: {args.db}")

    try:
        database = TelemetryDatabase(args.db)
        if args.telemetry_out is not None:
            telemetry_count = export_telemetry_csv(
                database, args.telemetry_out
            )
            print(f"Telemetry rows exported: {telemetry_count}")
            print(f"Telemetry CSV: {args.telemetry_out}")
        if args.labels_out is not None:
            label_count = export_labels_csv(database, args.labels_out)
            print(f"Evaluation label rows exported: {label_count}")
            print(f"Labels CSV: {args.labels_out}")
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "LABELS_EXPORT_FILENAME",
    "TELEMETRY_EXPORT_FILENAME",
    "build_labels_csv_export",
    "build_parser",
    "build_telemetry_csv_export",
    "export_labels_csv",
    "export_telemetry_csv",
    "main",
    "render_labels_csv",
    "render_telemetry_csv",
]
