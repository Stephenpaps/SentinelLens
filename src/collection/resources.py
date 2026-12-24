"""Privacy-safe local process resource sampling for collected telemetry.

Resource numbers are best-effort local measurements used only to populate the
existing bounded 0-100 CPU/memory telemetry columns. When a platform does not
expose the needed counters, sampling returns ``0.0`` and never raises. No
process arguments, environment variables, file paths, or user data are read.
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from pathlib import Path

try:  # pragma: no cover - platform availability is exercised via defaults
    import resource
except ImportError:  # pragma: no cover
    resource = None  # type: ignore[assignment]

_PROC_SELF_STATUS = Path("/proc/self/status")
_PROC_MEMINFO = Path("/proc/meminfo")


def _default_monotonic() -> float:
    return time.monotonic()


def _default_cpu_seconds() -> float | None:
    if resource is None:
        return None
    try:
        usage = resource.getrusage(resource.RUSAGE_SELF)
    except (AttributeError, OSError, ValueError):
        return None
    return float(usage.ru_utime) + float(usage.ru_system)


def _default_memory_pct() -> float | None:
    rss_kb: float | None = None
    total_kb: float | None = None
    try:
        for line in _PROC_SELF_STATUS.read_text(encoding="utf-8").splitlines():
            if line.startswith("VmRSS:"):
                parts = line.split()
                if len(parts) >= 2:
                    rss_kb = float(parts[1])
                break
    except (OSError, ValueError):
        rss_kb = None
    try:
        for line in _PROC_MEMINFO.read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                parts = line.split()
                if len(parts) >= 2:
                    total_kb = float(parts[1])
                break
    except (OSError, ValueError):
        total_kb = None
    if rss_kb is None or total_kb is None or total_kb <= 0.0:
        return None
    return (rss_kb / total_kb) * 100.0


class ProcessResourceSampler:
    """Thread-safe sampler returning ``(cpu_pct, memory_pct)`` in 0..100.

    CPU percentage is the delta of this process's CPU seconds divided by wall
    time since the previous sample, clamped to 0..100. The first sample has no
    prior baseline and returns ``0.0``. Memory percentage is current resident
    set size divided by total system memory, clamped to 0..100. Callables can
    be injected for deterministic tests.
    """

    def __init__(
        self,
        *,
        monotonic: Callable[[], float] = _default_monotonic,
        cpu_seconds: Callable[[], float | None] = _default_cpu_seconds,
        memory_pct: Callable[[], float | None] = _default_memory_pct,
    ) -> None:
        for name, callback in (
            ("monotonic", monotonic),
            ("cpu_seconds", cpu_seconds),
            ("memory_pct", memory_pct),
        ):
            if not callable(callback):
                raise TypeError(f"{name} must be callable")
        self._monotonic = monotonic
        self._cpu_seconds = cpu_seconds
        self._memory_pct = memory_pct
        self._lock = threading.Lock()
        self._last_wall: float | None = None
        self._last_cpu: float | None = None

    def sample(self) -> tuple[float, float]:
        """Return clamped ``(cpu_utilization_pct, memory_utilization_pct)``."""
        with self._lock:
            now = self._safe_number(self._monotonic)
            cpu_now = self._safe_number(self._cpu_seconds)
            cpu_pct = 0.0
            if now is not None and cpu_now is not None:
                if self._last_wall is not None and self._last_cpu is not None:
                    elapsed = now - self._last_wall
                    cpu_delta = cpu_now - self._last_cpu
                    if elapsed > 0.0 and cpu_delta >= 0.0:
                        cpu_pct = (cpu_delta / elapsed) * 100.0
                self._last_wall = now
                self._last_cpu = cpu_now
            memory = self._safe_number(self._memory_pct)
            memory_pct = 0.0 if memory is None else memory
            return (
                round(min(100.0, max(0.0, cpu_pct)), 4),
                round(min(100.0, max(0.0, memory_pct)), 4),
            )

    @staticmethod
    def _safe_number(callback: Callable[[], float | None]) -> float | None:
        try:
            value = callback()
        except Exception:
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        number = float(value)
        if number != number or number in (float("inf"), float("-inf")):
            return None
        return number


__all__ = ["ProcessResourceSampler"]
