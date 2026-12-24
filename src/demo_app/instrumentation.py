"""Privacy-safe in-memory request instrumentation for the local demo app.

Only a fixed route label, HTTP method, status code, processing duration, and
UTC timestamp are recorded. Raw paths, query strings, form data, headers,
cookies, session tokens, usernames, passwords, profile text, and search terms
are never accepted or stored. Nothing here writes to the SentinelLens database;
later milestones can subscribe an observer to these observations.
"""

from __future__ import annotations

import math
import threading
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

ALLOWED_ROUTE_LABELS = frozenset(
    {
        "home",
        "login",
        "logout",
        "dashboard",
        "profile",
        "search",
        "not_found",
        "method_not_allowed",
        "server_error",
    }
)
ALLOWED_METHODS = frozenset(
    {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"}
)
DEFAULT_MAX_OBSERVATIONS = 500


def utc_now_iso() -> str:
    """Return the current UTC time as an ISO 8601 string."""
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


@dataclass(frozen=True, slots=True)
class RequestObservation:
    """One bounded, non-sensitive request-processing observation."""

    observed_at: str
    route: str
    method: str
    status_code: int
    duration_ms: float

    def __post_init__(self) -> None:
        if not isinstance(self.observed_at, str) or not self.observed_at:
            raise ValueError("observed_at must be a UTC ISO 8601 timestamp")
        try:
            parsed = datetime.fromisoformat(self.observed_at.replace("Z", "+00:00"))
        except ValueError as error:
            raise ValueError("observed_at must be a UTC ISO 8601 timestamp") from error
        if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(None):
            raise ValueError("observed_at must use UTC")
        if self.route not in ALLOWED_ROUTE_LABELS:
            raise ValueError("route must be an allowed route label")
        if self.method not in ALLOWED_METHODS:
            raise ValueError("method must be an allowed uppercase HTTP method")
        if (
            isinstance(self.status_code, bool)
            or not isinstance(self.status_code, int)
            or not 100 <= self.status_code <= 599
        ):
            raise ValueError("status_code must be an integer HTTP status")
        if (
            isinstance(self.duration_ms, bool)
            or not isinstance(self.duration_ms, (int, float))
            or not math.isfinite(self.duration_ms)
            or self.duration_ms < 0
        ):
            raise ValueError("duration_ms must be a finite non-negative number")


Observer = Callable[[RequestObservation], None]


class RequestInstrumentation:
    """Bounded, thread-safe store and subscriber hub for safe observations."""

    def __init__(
        self,
        *,
        max_observations: int = DEFAULT_MAX_OBSERVATIONS,
        clock: Callable[[], str] = utc_now_iso,
    ) -> None:
        if (
            isinstance(max_observations, bool)
            or not isinstance(max_observations, int)
            or max_observations <= 0
        ):
            raise ValueError("max_observations must be a positive integer")
        if not callable(clock):
            raise TypeError("clock must be callable")
        self._observations: deque[RequestObservation] = deque(
            maxlen=max_observations
        )
        self._observers: list[Observer] = []
        self._lock = threading.RLock()
        self._clock = clock

    def record(
        self,
        *,
        route: str,
        method: str,
        status_code: int,
        duration_ms: float,
    ) -> RequestObservation:
        """Validate and store one safe observation, then notify subscribers."""
        if isinstance(duration_ms, bool) or not isinstance(duration_ms, (int, float)):
            raise ValueError("duration_ms must be a finite non-negative number")
        observation = RequestObservation(
            observed_at=self._clock(),
            route=route,
            method=method,
            status_code=status_code,
            duration_ms=float(duration_ms),
        )
        with self._lock:
            self._observations.append(observation)
            observers = tuple(self._observers)
        for observer in observers:
            try:
                observer(observation)
            except Exception:
                # Instrumentation must never break a demo request.
                continue
        return observation

    def subscribe(self, observer: Observer) -> Callable[[], None]:
        """Register a callback and return an idempotent unsubscribe function."""
        if not callable(observer):
            raise TypeError("observer must be callable")
        with self._lock:
            self._observers.append(observer)

        def unsubscribe() -> None:
            with self._lock:
                if observer in self._observers:
                    self._observers.remove(observer)

        return unsubscribe

    def observations(self) -> tuple[RequestObservation, ...]:
        with self._lock:
            return tuple(self._observations)

    def clear(self) -> None:
        with self._lock:
            self._observations.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._observations)


__all__ = [
    "ALLOWED_METHODS",
    "ALLOWED_ROUTE_LABELS",
    "DEFAULT_MAX_OBSERVATIONS",
    "RequestInstrumentation",
    "RequestObservation",
    "utc_now_iso",
]
