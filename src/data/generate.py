"""Generate reproducible synthetic application telemetry for SentinelLens.

The generator writes two CSV files:

* ``telemetry.csv`` contains observable event data suitable for modeling.
* ``labels.csv`` contains ground-truth anomaly labels for evaluation only.

Keeping labels in a separate file makes accidental training leakage less likely.
"""

from __future__ import annotations

import argparse
import csv
import math
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Sequence

DEFAULT_N_EVENTS = 5_000
DEFAULT_ANOMALY_RATE = 0.05
DEFAULT_SEED = 42
DEFAULT_START_TIME = datetime(2026, 1, 1, tzinfo=timezone.utc)
DEFAULT_INTERVAL = timedelta(minutes=5)
DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parents[2] / "data" / "raw"

FEATURE_COLUMNS = (
    "response_time_ms",
    "error_count",
    "request_volume",
    "cpu_utilization_pct",
    "memory_utilization_pct",
)
TELEMETRY_COLUMNS = ("event_id", "timestamp", *FEATURE_COLUMNS)
LABEL_COLUMNS = ("event_id", "is_anomaly", "anomaly_type")

ANOMALY_TYPES = (
    "latency_spike",
    "error_burst",
    "traffic_surge",
    "resource_pressure",
)

# Normal-operation distribution parameters.
RESPONSE_MEDIAN_MS = 180.0
RESPONSE_LOG_SIGMA = 0.35
REQUEST_MEAN = 500.0
REQUEST_STDDEV = 70.0
ERROR_MEAN = 1.5
CPU_MEAN = 45.0
CPU_STDDEV = 10.0
MEMORY_MEAN = 55.0
MEMORY_STDDEV = 12.0


@dataclass(frozen=True, slots=True)
class TelemetryEvent:
    """One observable application telemetry event."""

    event_id: str
    timestamp: str
    response_time_ms: float
    error_count: int
    request_volume: int
    cpu_utilization_pct: float
    memory_utilization_pct: float

    def to_row(self) -> dict[str, str | int | float]:
        """Return the event as a CSV-row dictionary."""
        return {
            "event_id": self.event_id,
            "timestamp": self.timestamp,
            "response_time_ms": self.response_time_ms,
            "error_count": self.error_count,
            "request_volume": self.request_volume,
            "cpu_utilization_pct": self.cpu_utilization_pct,
            "memory_utilization_pct": self.memory_utilization_pct,
        }


@dataclass(frozen=True, slots=True)
class GroundTruthLabel:
    """Evaluation-only label for a synthetic telemetry event."""

    event_id: str
    is_anomaly: int
    anomaly_type: str

    def to_row(self) -> dict[str, str | int]:
        """Return the label as a CSV-row dictionary."""
        return {
            "event_id": self.event_id,
            "is_anomaly": self.is_anomaly,
            "anomaly_type": self.anomaly_type,
        }


def _sample_poisson(rng: random.Random, mean: float) -> int:
    """Draw a non-negative integer from a Poisson distribution.

    This uses Knuth's algorithm because the standard library has no Poisson
    sampler. It is efficient here because all means used are small.
    """
    if mean <= 0:
        return 0
    limit = math.exp(-mean)
    product = 1.0
    count = 0
    while product > limit:
        count += 1
        product *= rng.random()
    return count - 1


def _clip_percentage(value: float) -> float:
    """Clamp a percentage to the valid 0-100 range and round to two decimals."""
    return round(min(100.0, max(0.0, value)), 2)


def _normal_values(rng: random.Random) -> tuple[float, int, int, float, float]:
    """Sample normal-operation values for one event."""
    response_time_ms = round(
        rng.lognormvariate(math.log(RESPONSE_MEDIAN_MS), RESPONSE_LOG_SIGMA), 2
    )
    error_count = _sample_poisson(rng, ERROR_MEAN)
    request_volume = max(0, round(rng.gauss(REQUEST_MEAN, REQUEST_STDDEV)))
    cpu_pct = _clip_percentage(rng.gauss(CPU_MEAN, CPU_STDDEV))
    memory_pct = _clip_percentage(rng.gauss(MEMORY_MEAN, MEMORY_STDDEV))
    return response_time_ms, error_count, request_volume, cpu_pct, memory_pct


def _inject_anomaly(
    rng: random.Random,
    anomaly_type: str,
    response_time_ms: float,
    error_count: int,
    request_volume: int,
    cpu_pct: float,
    memory_pct: float,
) -> tuple[float, int, int, float, float]:
    """Apply one anomaly scenario to a copy of the normal values."""
    if anomaly_type == "latency_spike":
        response_time_ms = round(response_time_ms * rng.uniform(3.0, 7.0), 2)
    elif anomaly_type == "error_burst":
        error_count = _sample_poisson(rng, 15.0)
    elif anomaly_type == "traffic_surge":
        request_volume = max(0, round(rng.gauss(900.0, 100.0)))
    elif anomaly_type == "resource_pressure":
        cpu_pct = _clip_percentage(rng.gauss(88.0, 6.0))
        memory_pct = _clip_percentage(rng.gauss(85.0, 7.0))
    else:  # Defensive guard if a new anomaly type is added without handling it.
        raise ValueError(f"Unknown anomaly type: {anomaly_type}")
    return response_time_ms, error_count, request_volume, cpu_pct, memory_pct


def generate_dataset(
    n_events: int = DEFAULT_N_EVENTS,
    anomaly_rate: float = DEFAULT_ANOMALY_RATE,
    seed: int = DEFAULT_SEED,
    start_time: datetime = DEFAULT_START_TIME,
    interval: timedelta = DEFAULT_INTERVAL,
) -> tuple[list[TelemetryEvent], list[GroundTruthLabel]]:
    """Generate synthetic telemetry and matching evaluation labels.

    Args:
        n_events: Number of events to generate. Must be at least one.
        anomaly_rate: Fraction of events that receive an injected anomaly,
            between 0 and 1 inclusive.
        seed: Seed controlling every random draw for reproducibility.
        start_time: Timestamp of the first event.
        interval: Time between consecutive events.

    Returns:
        A tuple ``(events, labels)`` with one label per event.

    Raises:
        ValueError: If ``n_events`` or ``anomaly_rate`` is invalid.
    """
    if isinstance(n_events, bool) or not isinstance(n_events, int) or n_events < 1:
        raise ValueError("n_events must be an integer greater than or equal to 1")
    if (
        isinstance(anomaly_rate, bool)
        or not isinstance(anomaly_rate, (int, float))
        or not math.isfinite(anomaly_rate)
        or not 0.0 <= anomaly_rate <= 1.0
    ):
        raise ValueError("anomaly_rate must be a finite number between 0 and 1")

    rng = random.Random(seed)
    n_anomalies = round(n_events * anomaly_rate)

    anomaly_indices = set(rng.sample(range(n_events), n_anomalies))
    anomaly_types = {
        index: rng.choice(ANOMALY_TYPES) for index in sorted(anomaly_indices)
    }

    events: list[TelemetryEvent] = []
    labels: list[GroundTruthLabel] = []

    for index in range(n_events):
        event_id = f"EVT-{index + 1:06d}"
        timestamp = (start_time + interval * index).strftime("%Y-%m-%dT%H:%M:%SZ")

        values = _normal_values(rng)
        anomaly_type = anomaly_types.get(index, "none")
        if anomaly_type != "none":
            values = _inject_anomaly(rng, anomaly_type, *values)

        response_time_ms, error_count, request_volume, cpu_pct, memory_pct = values
        events.append(
            TelemetryEvent(
                event_id=event_id,
                timestamp=timestamp,
                response_time_ms=response_time_ms,
                error_count=error_count,
                request_volume=request_volume,
                cpu_utilization_pct=cpu_pct,
                memory_utilization_pct=memory_pct,
            )
        )
        labels.append(
            GroundTruthLabel(
                event_id=event_id,
                is_anomaly=int(anomaly_type != "none"),
                anomaly_type=anomaly_type,
            )
        )

    return events, labels


def _write_rows(
    path: Path, fieldnames: Sequence[str], rows: Sequence[dict[str, object]]
) -> None:
    """Write dictionaries to a CSV file with a header row."""
    with path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_dataset(
    events: Sequence[TelemetryEvent],
    labels: Sequence[GroundTruthLabel],
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> tuple[Path, Path]:
    """Write telemetry and labels to separate CSV files.

    Returns:
        Paths to ``(telemetry.csv, labels.csv)``.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    telemetry_path = output_dir / "telemetry.csv"
    labels_path = output_dir / "labels.csv"
    _write_rows(telemetry_path, TELEMETRY_COLUMNS, [e.to_row() for e in events])
    _write_rows(labels_path, LABEL_COLUMNS, [label.to_row() for label in labels])
    return telemetry_path, labels_path


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Generate synthetic SentinelLens telemetry and labels."
    )
    parser.add_argument(
        "--events",
        type=int,
        default=DEFAULT_N_EVENTS,
        help=f"Number of events to generate (default: {DEFAULT_N_EVENTS})",
    )
    parser.add_argument(
        "--anomaly-rate",
        type=float,
        default=DEFAULT_ANOMALY_RATE,
        help=f"Fraction of events with injected anomalies (default: {DEFAULT_ANOMALY_RATE})",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help=f"Random seed for reproducibility (default: {DEFAULT_SEED})",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Directory for telemetry.csv and labels.csv (default: {DEFAULT_OUTPUT_DIR})",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the generator from the command line."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        events, labels = generate_dataset(
            n_events=args.events,
            anomaly_rate=args.anomaly_rate,
            seed=args.seed,
        )
    except ValueError as exc:
        parser.error(str(exc))

    telemetry_path, labels_path = write_dataset(events, labels, args.output_dir)
    anomaly_count = sum(label.is_anomaly for label in labels)
    print(
        f"Generated {len(events)} events "
        f"({anomaly_count} anomalies, {len(events) - anomaly_count} normal)."
    )
    print(f"Telemetry: {telemetry_path}")
    print(f"Labels:    {labels_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
