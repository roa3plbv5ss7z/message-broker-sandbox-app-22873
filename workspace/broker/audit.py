"""Broker level audit trail for operator visible events.

Offset commit attempts keep their own audit list inside the offset
store. This trail records the surrounding service events such as
publishes, fetches, registrations, and dead letter transfers.
"""

from __future__ import annotations

import itertools
import time
from dataclasses import dataclass, field


@dataclass
class AuditEntry:
    """One recorded service event."""

    seq: int
    kind: str
    actor: str
    detail: str
    at: float

    def to_dict(self) -> dict[str, object]:
        """Render the entry as a JSON ready mapping."""
        return {
            "seq": self.seq,
            "kind": self.kind,
            "actor": self.actor,
            "detail": self.detail,
            "at": round(self.at, 3),
        }


@dataclass
class AuditTrail:
    """Append only list of service events with a bounded export."""

    entries: list[AuditEntry] = field(default_factory=list)
    _counter: itertools.count = field(default_factory=lambda: itertools.count(1))

    def record(self, kind: str, actor: str, detail: str) -> AuditEntry:
        """Append one event and return the stored entry."""
        entry = AuditEntry(
            seq=next(self._counter),
            kind=kind,
            actor=actor,
            detail=detail,
            at=time.time(),
        )
        self.entries.append(entry)
        return entry

    def by_kind(self, kind: str) -> list[AuditEntry]:
        """Return entries of one kind in recording order."""
        return [entry for entry in self.entries if entry.kind == kind]

    def export(self, limit: int = 100) -> list[dict[str, object]]:
        """Return the most recent entries as JSON ready mappings."""
        if limit <= 0:
            return []
        return [entry.to_dict() for entry in self.entries[-limit:]]

    def counts(self) -> dict[str, int]:
        """Return how many entries exist per kind."""
        result: dict[str, int] = {}
        for entry in self.entries:
            result[entry.kind] = result.get(entry.kind, 0) + 1
        return dict(sorted(result.items()))
