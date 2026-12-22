"""Read and validate SentinelLens telemetry and evaluation-label CSV files."""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Generic, TextIO, TypeVar

from src.data.generate import (
    LABEL_COLUMNS,
    TELEMETRY_COLUMNS,
    GroundTruthLabel,
    TelemetryEvent,
)

T = TypeVar("T")


class CsvSchemaError(ValueError):
    """Raised when a CSV header does not match the expected schema."""


@dataclass(frozen=True, slots=True)
class RowIssue:
    """A problem found on one CSV data row."""

    row_number: int | None
    event_id: str | None
    message: str


@dataclass(slots=True)
class IngestionResult(Generic[T]):
    """Valid records plus any row-level problems found during ingestion."""

    records: list[T]
    issues: list[RowIssue]
    total_rows: int

    @property
    def valid_count(self) -> int:
        """Number of records that passed validation."""
        return len(self.records)

    @property
    def issue_count(self) -> int:
        """Number of rows that were skipped or flagged."""
        return len(self.issues)


def _reader_for_columns(
    csv_file: TextIO, expected_columns: tuple[str, ...], path: Path
) -> csv.DictReader:
    """Create a DictReader after validating the CSV header."""
    reader = csv.DictReader(csv_file)
    if reader.fieldnames is None:
        raise CsvSchemaError(f"{path} is empty or has no header row")

    headers = tuple(reader.fieldnames)
    if len(headers) != len(expected_columns) or set(headers) != set(
        expected_columns
    ):
        missing = sorted(set(expected_columns) - set(headers))
        unexpected = sorted(set(headers) - set(expected_columns))
        details = []
        if missing:
            details.append(f"missing columns: {', '.join(missing)}")
        if unexpected:
            details.append(f"unexpected columns: {', '.join(unexpected)}")
        if not details:
            details.append("duplicate or misordered column names")
        raise CsvSchemaError(f"Invalid CSV header in {path}: {'; '.join(details)}")
    return reader


def _row_has_wrong_field_count(row: dict[str | None, str | None]) -> bool:
    """Return True when a row has missing or extra fields."""
    return None in row or any(value is None for value in row.values())


def _safe_event_id(row: dict[str | None, str | None]) -> str | None:
    """Extract an event ID for issue reporting without raising errors."""
    value = row.get("event_id")
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _require_text(row: dict[str | None, str | None], column: str) -> str:
    value = row.get(column)
    if value is None:
        raise ValueError(f"{column} is missing")
    text = value.strip()
    if not text:
        raise ValueError(f"{column} must not be empty")
    return text


def _parse_int(row: dict[str | None, str | None], column: str) -> int:
    text = _require_text(row, column)
    try:
        return int(text)
    except ValueError as exc:
        raise ValueError(f"{column} must be an integer") from exc


def _parse_float(row: dict[str | None, str | None], column: str) -> float:
    text = _require_text(row, column)
    try:
        number = float(text)
    except ValueError as exc:
        raise ValueError(f"{column} must be a number") from exc
    if not math.isfinite(number):
        raise ValueError(f"{column} must be finite")
    return number


def _parse_timestamp(row: dict[str | None, str | None]) -> str:
    text = _require_text(row, "timestamp")
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("timestamp must be ISO 8601") from exc
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include a timezone")
    return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_telemetry_row(row: dict[str | None, str | None]) -> TelemetryEvent:
    event_id = _require_text(row, "event_id")
    timestamp = _parse_timestamp(row)

    response_time_ms = _parse_float(row, "response_time_ms")
    if response_time_ms <= 0:
        raise ValueError("response_time_ms must be greater than 0")

    error_count = _parse_int(row, "error_count")
    if error_count < 0:
        raise ValueError("error_count must be at least 0")

    request_volume = _parse_int(row, "request_volume")
    if request_volume < 0:
        raise ValueError("request_volume must be at least 0")

    cpu_pct = _parse_float(row, "cpu_utilization_pct")
    if not 0.0 <= cpu_pct <= 100.0:
        raise ValueError("cpu_utilization_pct must be between 0 and 100")

    memory_pct = _parse_float(row, "memory_utilization_pct")
    if not 0.0 <= memory_pct <= 100.0:
        raise ValueError("memory_utilization_pct must be between 0 and 100")

    return TelemetryEvent(
        event_id=event_id,
        timestamp=timestamp,
        response_time_ms=response_time_ms,
        error_count=error_count,
        request_volume=request_volume,
        cpu_utilization_pct=cpu_pct,
        memory_utilization_pct=memory_pct,
    )


def read_telemetry_csv(path: str | Path) -> IngestionResult[TelemetryEvent]:
    """Read telemetry rows from a CSV file.

    The header must match ``TELEMETRY_COLUMNS`` exactly as a set. Malformed
    rows and duplicate event IDs are skipped and reported in ``issues`` rather
    than aborting the whole import. Evaluation labels are never read here.

    Raises:
        FileNotFoundError: If ``path`` does not exist.
        CsvSchemaError: If the file is empty or its header is invalid.
    """
    path = Path(path)
    records: list[TelemetryEvent] = []
    issues: list[RowIssue] = []
    seen_event_ids: dict[str, int] = {}
    total_rows = 0

    with path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = _reader_for_columns(csv_file, TELEMETRY_COLUMNS, path)
        for row_number, row in enumerate(reader, start=2):
            total_rows += 1
            event_id = _safe_event_id(row)
            if _row_has_wrong_field_count(row):
                issues.append(
                    RowIssue(
                        row_number,
                        event_id,
                        "row has missing or extra fields",
                    )
                )
                continue
            try:
                event = _parse_telemetry_row(row)
            except ValueError as exc:
                issues.append(RowIssue(row_number, event_id, str(exc)))
                continue

            if event.event_id in seen_event_ids:
                first_row = seen_event_ids[event.event_id]
                issues.append(
                    RowIssue(
                        row_number,
                        event.event_id,
                        f"duplicate event_id {event.event_id!r}; "
                        f"first seen on row {first_row}",
                    )
                )
                continue

            seen_event_ids[event.event_id] = row_number
            records.append(event)

    return IngestionResult(
        records=records,
        issues=issues,
        total_rows=total_rows,
    )


def _parse_label_row(row: dict[str | None, str | None]) -> GroundTruthLabel:
    event_id = _require_text(row, "event_id")

    is_anomaly = _parse_int(row, "is_anomaly")
    if is_anomaly not in (0, 1):
        raise ValueError("is_anomaly must be 0 or 1")

    anomaly_type = _require_text(row, "anomaly_type")
    if is_anomaly == 0 and anomaly_type != "none":
        raise ValueError("anomaly_type must be 'none' when is_anomaly is 0")
    if is_anomaly == 1 and anomaly_type == "none":
        raise ValueError("anomaly_type must not be 'none' when is_anomaly is 1")

    return GroundTruthLabel(
        event_id=event_id,
        is_anomaly=is_anomaly,
        anomaly_type=anomaly_type,
    )


def read_labels_csv(path: str | Path) -> IngestionResult[GroundTruthLabel]:
    """Read evaluation labels from a CSV file.

    Labels are validated separately from telemetry so they can be stored for
    evaluation without becoming model input features. Malformed rows and
    duplicate event IDs are skipped and reported in ``issues``.
    """
    path = Path(path)
    records: list[GroundTruthLabel] = []
    issues: list[RowIssue] = []
    seen_event_ids: dict[str, int] = {}
    total_rows = 0

    with path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = _reader_for_columns(csv_file, LABEL_COLUMNS, path)
        for row_number, row in enumerate(reader, start=2):
            total_rows += 1
            event_id = _safe_event_id(row)
            if _row_has_wrong_field_count(row):
                issues.append(
                    RowIssue(
                        row_number,
                        event_id,
                        "row has missing or extra fields",
                    )
                )
                continue
            try:
                label = _parse_label_row(row)
            except ValueError as exc:
                issues.append(RowIssue(row_number, event_id, str(exc)))
                continue

            if label.event_id in seen_event_ids:
                first_row = seen_event_ids[label.event_id]
                issues.append(
                    RowIssue(
                        row_number,
                        label.event_id,
                        f"duplicate event_id {label.event_id!r}; "
                        f"first seen on row {first_row}",
                    )
                )
                continue

            seen_event_ids[label.event_id] = row_number
            records.append(label)

    return IngestionResult(
        records=records,
        issues=issues,
        total_rows=total_rows,
    )
