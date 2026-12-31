"""Operational counters for the broker service.

Counters are plain integers guarded by the single process event flow.
The snapshot shape is stable so dashboards and tests can rely on the
same field names across releases.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass
class Metrics:
    """Named counters plus a small latency summary."""

    counters: dict[str, int] = field(default_factory=dict)
    started_at: float = field(default_factory=time.time)
    _latency_total_ms: float = 0.0
    _latency_samples: int = 0
    _latency_max_ms: float = 0.0

    def increment(self, name: str, amount: int = 1) -> int:
        """Add to one counter and return its new value."""
        self.counters[name] = self.counters.get(name, 0) + amount
        return self.counters[name]

    def observe_latency(self, elapsed_ms: float) -> None:
        """Fold one request latency sample into the summary."""
        self._latency_total_ms += elapsed_ms
        self._latency_samples += 1
        self._latency_max_ms = max(self._latency_max_ms, elapsed_ms)

    def counter(self, name: str) -> int:
        """Return one counter value, defaulting to zero."""
        return self.counters.get(name, 0)

    def snapshot(self) -> dict[str, object]:
        """Return counters, uptime, and latency as one mapping."""
        mean = 0.0
        if self._latency_samples:
            mean = self._latency_total_ms / self._latency_samples
        return {
            "counters": dict(sorted(self.counters.items())),
            "uptime_seconds": round(time.time() - self.started_at, 3),
            "latency_samples": self._latency_samples,
            "latency_mean_ms": round(mean, 3),
            "latency_max_ms": round(self._latency_max_ms, 3),
        }
