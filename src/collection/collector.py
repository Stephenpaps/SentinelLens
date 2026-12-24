"""Automatic privacy-safe telemetry collection from the local demo app.

A :class:`DemoTelemetryCollector` subscribes to the demo application's
:class:`RequestInstrumentation` observations and stores bounded request
metadata (fixed route label, HTTP method, status, duration, timestamp, local
resource percentages) into SentinelLens SQLite telemetry rows. It never reads
request bodies, paths, query strings, headers, cookies, credentials, tokens,
usernames, profile text, or search terms.
"""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from src.collection.resources import ProcessResourceSampler
from src.data.storage import (
    CollectedTelemetryEvent,
    InsertSummary,
    TelemetryDatabase,
)
from src.demo_app.instrumentation import (
    RequestInstrumentation,
    RequestObservation,
)

DEFAULT_BATCH_SIZE = 50
MIN_RESPONSE_TIME_MS = 0.001

EventIdFactory = Callable[[RequestObservation], str]


def _default_event_id(observation: RequestObservation) -> str:
    return f"demo-{uuid.uuid4().hex}"


class DemoTelemetryCollector:
    """Buffer and persist privacy-safe demo request observations to SQLite.

    The collector subscribes to an instrumentation hub when provided. Every
    observation becomes one telemetry row with ``request_volume=1``,
    ``error_count=1`` for HTTP status codes of 400 or above, and the sampled
    local process resource percentages. A minimum positive response-time floor
    of 0.001 ms preserves the existing canonical telemetry constraint while the
    original observation remains available through instrumentation.
    """

    def __init__(
        self,
        database: TelemetryDatabase,
        *,
        instrumentation: RequestInstrumentation | None = None,
        sampler: ProcessResourceSampler | None = None,
        batch_size: int = DEFAULT_BATCH_SIZE,
        event_id_factory: EventIdFactory | None = None,
    ) -> None:
        if not isinstance(database, TelemetryDatabase):
            raise TypeError("database must be a TelemetryDatabase")
        if instrumentation is not None and not isinstance(
            instrumentation, RequestInstrumentation
        ):
            raise TypeError(
                "instrumentation must be a RequestInstrumentation or None"
            )
        if sampler is not None and not callable(getattr(sampler, "sample", None)):
            raise TypeError("sampler must provide a callable sample() method")
        if (
            isinstance(batch_size, bool)
            or not isinstance(batch_size, int)
            or batch_size < 1
        ):
            raise ValueError("batch_size must be a positive integer")
        if event_id_factory is not None and not callable(event_id_factory):
            raise TypeError("event_id_factory must be callable or None")

        self.database = database
        self.batch_size = batch_size
        self._sampler = sampler if sampler is not None else ProcessResourceSampler()
        self._event_id_factory = (
            event_id_factory if event_id_factory is not None else _default_event_id
        )
        self._lock = threading.RLock()
        self._pending: list[CollectedTelemetryEvent] = []
        self._active_test_run_id: str | None = None
        self._flush_count = 0
        self._unsubscribe: Callable[[], None] | None = None
        if instrumentation is not None:
            self._unsubscribe = instrumentation.subscribe(self.handle_observation)

    @property
    def active_test_run_id(self) -> str | None:
        """Return the run ID applied to newly collected observations."""
        with self._lock:
            return self._active_test_run_id

    @property
    def flush_count(self) -> int:
        """Return how many successful flushes have occurred."""
        with self._lock:
            return self._flush_count

    def set_active_test_run(self, test_run_id: str | None) -> None:
        """Associate subsequent observations with an existing test run.

        Passing ``None`` stops associating new observations with a test run.
        The referenced run must already exist in SQLite so collected rows
        cannot reference an unknown QA run ID.
        """
        if test_run_id is not None:
            if not isinstance(test_run_id, str) or not test_run_id.strip():
                raise ValueError("test_run_id must be a non-empty string or None")
            normalized = test_run_id.strip()
            if self.database.get_test_run(normalized) is None:
                raise ValueError(f"test run {normalized!r} does not exist")
        else:
            normalized = None
        with self._lock:
            self._active_test_run_id = normalized

    @contextmanager
    def collect_for_test_run(self, test_run_id: str) -> Iterator[DemoTelemetryCollector]:
        """Temporarily associate observations with ``test_run_id``."""
        with self._lock:
            previous = self._active_test_run_id
        self.set_active_test_run(test_run_id)
        try:
            yield self
        finally:
            with self._lock:
                self._active_test_run_id = previous

    def handle_observation(self, observation: RequestObservation) -> None:
        """Convert one safe observation into a pending telemetry row.

        If the batch threshold is reached, pending rows are flushed to SQLite
        automatically. Database errors propagate to a direct caller; when used
        as an instrumentation subscriber, the instrumentation hub isolates the
        failure so the demo request still completes normally.
        """
        if not isinstance(observation, RequestObservation):
            raise TypeError("observation must be a RequestObservation")
        try:
            cpu_pct, memory_pct = self._sampler.sample()
        except Exception:
            cpu_pct, memory_pct = 0.0, 0.0
        event_id = self._event_id_factory(observation)
        with self._lock:
            record = CollectedTelemetryEvent(
                event_id=event_id,
                timestamp=observation.observed_at,
                endpoint=observation.route,
                http_method=observation.method,
                response_status=observation.status_code,
                response_time_ms=max(float(observation.duration_ms), MIN_RESPONSE_TIME_MS),
                error_count=1 if observation.status_code >= 400 else 0,
                request_volume=1,
                cpu_utilization_pct=float(cpu_pct),
                memory_utilization_pct=float(memory_pct),
                test_run_id=self._active_test_run_id,
            )
            self._pending.append(record)
            if len(self._pending) >= self.batch_size:
                self._flush_locked()

    def pending_count(self) -> int:
        """Return the number of observations waiting to be flushed."""
        with self._lock:
            return len(self._pending)

    def flush(self) -> InsertSummary:
        """Persist all pending observations to SQLite and clear the buffer."""
        with self._lock:
            return self._flush_locked()

    def _flush_locked(self) -> InsertSummary:
        if not self._pending:
            return InsertSummary(inserted=0, skipped=0)
        records = tuple(self._pending)
        summary = self.database.insert_collected_events(records)
        self._pending.clear()
        self._flush_count += 1
        return summary

    def close(self) -> InsertSummary:
        """Unsubscribe and flush remaining observations; safe to call twice."""
        with self._lock:
            unsubscribe = self._unsubscribe
            self._unsubscribe = None
        if unsubscribe is not None:
            unsubscribe()
        return self.flush()

    def __enter__(self) -> DemoTelemetryCollector:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()


__all__ = [
    "DEFAULT_BATCH_SIZE",
    "DemoTelemetryCollector",
    "MIN_RESPONSE_TIME_MS",
]
