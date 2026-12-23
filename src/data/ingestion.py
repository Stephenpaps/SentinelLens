"""Read and validate SentinelLens telemetry and evaluation-label CSV files."""

from __future__ import annotations

import csv
import io
import math
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import BinaryIO, Generic, TextIO, TypeVar

from src.data.generate import (
    LABEL_COLUMNS,
    TELEMETRY_COLUMNS,
    GroundTruthLabel,
    TelemetryEvent,
)

T = TypeVar("T")
CsvStream = BinaryIO | TextIO


class CsvImportError(ValueError):
    """Base error raised when a CSV file or stream cannot be imported."""


class CsvSchemaError(CsvImportError):
    """Raised when a CSV header or file structure is invalid."""


class CsvEncodingError(CsvImportError):
    """Raised when CSV bytes cannot be decoded as UTF-8."""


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
    csv_file: TextIO, expected_columns: tuple[str, ...], source: str
) -> csv.DictReader:
    """Create a strict DictReader after validating the CSV header."""
    reader = csv.DictReader(csv_file, strict=True)
    try:
        fieldnames = reader.fieldnames
    except csv.Error as exc:
        raise CsvImportError(
            f"Malformed CSV content in {source}: {exc}"
        ) from exc
    if fieldnames is None:
        raise CsvSchemaError(f"{source} is empty or has no header row")

    headers = tuple(fieldnames)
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
        raise CsvSchemaError(f"Invalid CSV header in {source}: {'; '.join(details)}")
    return reader


def _iter_csv_rows(
    reader: csv.DictReader, source: str
) -> Iterator[dict[str | None, str | None]]:
    """Yield parsed rows, converting CSV syntax errors to CsvImportError."""
    try:
        for row in reader:
            yield row
    except csv.Error as exc:
        raise CsvImportError(
            f"Malformed CSV content in {source}: {exc}"
        ) from exc


def _stream_to_text(stream: CsvStream, source_name: str) -> io.StringIO:
    """Read a seekable or non-seekable CSV stream into an in-memory buffer.

    Seekable streams are rewound before reading so the same upload object can
    be reused. Binary payloads are decoded as UTF-8 with optional BOM support,
    matching the path-based readers. No temporary file is created.
    """
    read = getattr(stream, "read", None)
    if not callable(read):
        raise TypeError("CSV stream must provide a read() method")

    seek = getattr(stream, "seek", None)
    if callable(seek):
        try:
            seek(0)
        except (OSError, ValueError):
            pass

    try:
        content = read()
    except UnicodeDecodeError as exc:
        raise CsvEncodingError(f"{source_name} must be UTF-8 encoded") from exc

    if isinstance(content, str):
        text = content
    elif isinstance(content, (bytes, bytearray, memoryview)):
        try:
            text = bytes(content).decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise CsvEncodingError(f"{source_name} must be UTF-8 encoded") from exc
    else:
        raise TypeError("CSV stream read() must return str or bytes")

    if text.startswith("\ufeff"):
        text = text[1:]
    return io.StringIO(text, newline="")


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


def _read_telemetry_text(
    csv_file: TextIO, source: str
) -> IngestionResult[TelemetryEvent]:
    """Parse telemetry rows from an already-opened text stream."""
    records: list[TelemetryEvent] = []
    issues: list[RowIssue] = []
    seen_event_ids: dict[str, int] = {}
    total_rows = 0

    reader = _reader_for_columns(csv_file, TELEMETRY_COLUMNS, source)
    for row_number, row in enumerate(_iter_csv_rows(reader, source), start=2):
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


def read_telemetry_csv(path: str | Path) -> IngestionResult[TelemetryEvent]:
    """Read telemetry rows from a CSV file.

    The header must match ``TELEMETRY_COLUMNS`` exactly as a set. Malformed
    rows and duplicate event IDs are skipped and reported in ``issues`` rather
    than aborting the whole import. Evaluation labels are never read here.

    Raises:
        FileNotFoundError: If ``path`` does not exist.
        CsvSchemaError: If the file is empty or its header is invalid.
        CsvEncodingError: If the file is not valid UTF-8.
        CsvImportError: If the CSV syntax cannot be parsed.
    """
    path = Path(path)
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as csv_file:
            return _read_telemetry_text(csv_file, str(path))
    except UnicodeDecodeError as exc:
        raise CsvEncodingError(
            f"CSV file {path} must be UTF-8 encoded"
        ) from exc


def read_telemetry_csv_stream(
    stream: CsvStream,
    *,
    source_name: str = "<telemetry CSV stream>",
) -> IngestionResult[TelemetryEvent]:
    """Read telemetry rows from an in-memory text or binary CSV stream.

    This uses the same header, row, and duplicate validation as
    :func:`read_telemetry_csv` without writing a temporary file. Seekable
    streams are rewound before reading. Evaluation labels are never read here.

    Raises:
        CsvSchemaError: If the stream is empty or its header is invalid.
        CsvEncodingError: If binary content is not valid UTF-8.
        CsvImportError: If the CSV syntax cannot be parsed.
        TypeError: If the object is not a readable text or binary stream.
    """
    with _stream_to_text(stream, source_name) as csv_file:
        return _read_telemetry_text(csv_file, source_name)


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


def _read_labels_text(
    csv_file: TextIO, source: str
) -> IngestionResult[GroundTruthLabel]:
    """Parse evaluation-label rows from an already-opened text stream."""
    records: list[GroundTruthLabel] = []
    issues: list[RowIssue] = []
    seen_event_ids: dict[str, int] = {}
    total_rows = 0

    reader = _reader_for_columns(csv_file, LABEL_COLUMNS, source)
    for row_number, row in enumerate(_iter_csv_rows(reader, source), start=2):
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


def read_labels_csv(path: str | Path) -> IngestionResult[GroundTruthLabel]:
    """Read evaluation labels from a CSV file.

    Labels are validated separately from telemetry so they can be stored for
    evaluation without becoming model input features. Malformed rows and
    duplicate event IDs are skipped and reported in ``issues``.

    Raises:
        FileNotFoundError: If ``path`` does not exist.
        CsvSchemaError: If the file is empty or its header is invalid.
        CsvEncodingError: If the file is not valid UTF-8.
        CsvImportError: If the CSV syntax cannot be parsed.
    """
    path = Path(path)
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as csv_file:
            return _read_labels_text(csv_file, str(path))
    except UnicodeDecodeError as exc:
        raise CsvEncodingError(
            f"CSV file {path} must be UTF-8 encoded"
        ) from exc


def read_labels_csv_stream(
    stream: CsvStream,
    *,
    source_name: str = "<labels CSV stream>",
) -> IngestionResult[GroundTruthLabel]:
    """Read evaluation labels from an in-memory text or binary CSV stream.

    This uses the same validation and duplicate handling as
    :func:`read_labels_csv` without writing a temporary file. Labels remain a
    separate record type and are never parsed as telemetry features. Seekable
    streams are rewound before reading.

    Raises:
        CsvSchemaError: If the stream is empty or its header is invalid.
        CsvEncodingError: If binary content is not valid UTF-8.
        CsvImportError: If the CSV syntax cannot be parsed.
        TypeError: If the object is not a readable text or binary stream.
    """
    with _stream_to_text(stream, source_name) as csv_file:
        return _read_labels_text(csv_file, source_name)
