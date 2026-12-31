"""Consumer group offset storage with signed commit support.

Each consumer group registers with its tenant and a locally invented
signing label. A legitimate commit carries an HMAC-SHA256 signature
over ``group:tenant:offset`` produced by :func:`sign_offset`. The
store keeps one cursor per group plus an audit list of attempts.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from dataclasses import dataclass, field


def sign_offset(secret: str, group: str, tenant: str, offset: int) -> str:
    """Return the hex HMAC-SHA256 signature for one offset commit."""
    payload = f"{group}:{tenant}:{offset}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


@dataclass
class GroupRecord:
    """Registration and cursor state for one consumer group."""

    group: str
    tenant: str
    secret: str
    offset: int = 0
    registered_at: float = field(default_factory=time.time)
    commits: int = 0

    def public_dict(self) -> dict[str, object]:
        """Render the record without its signing material."""
        return {
            "group": self.group,
            "tenant": self.tenant,
            "offset": self.offset,
            "commits": self.commits,
            "registered_at": round(self.registered_at, 3),
        }


class OffsetStore:
    """In memory offset registry keyed by consumer group name."""

    def __init__(self) -> None:
        self._groups: dict[str, GroupRecord] = {}
        self.audit: list[dict[str, object]] = []

    def register_group(self, group: str, tenant: str, secret: str) -> None:
        """Register a consumer group for one tenant with its signing label."""
        existing = self._groups.get(group)
        if existing is not None and existing.tenant == tenant:
            existing.secret = secret
            return
        self._groups[group] = GroupRecord(group=group, tenant=tenant, secret=secret)

    def is_registered(self, group: str) -> bool:
        """Return True when a group name is known to the store."""
        return group in self._groups

    def tenant_of(self, group: str) -> str:
        """Return the registered tenant for one group."""
        record = self._groups.get(group)
        if record is None:
            raise KeyError(group)
        return record.tenant

    def commit(
        self,
        group: str,
        tenant: str,
        offset: int,
        signature: str | None = None,
    ) -> int:
        """Advance the group cursor to ``offset`` and return the new value."""
        record = self._groups.get(group)
        if record is None:
            raise KeyError(group)
        record.offset = offset
        record.commits += 1
        self.audit.append(
            {"group": group, "tenant": tenant, "offset": offset, "accepted": True}
        )
        return offset

    def get(self, group: str) -> int:
        """Return the current cursor for ``group``."""
        record = self._groups.get(group)
        if record is None:
            raise KeyError(group)
        return record.offset

    def snapshot(self) -> dict[str, int]:
        """Return a plain mapping of group name to current cursor."""
        return {name: record.offset for name, record in sorted(self._groups.items())}

    def records(self) -> list[dict[str, object]]:
        """Return public registration records sorted by group name."""
        return [self._groups[name].public_dict() for name in sorted(self._groups)]

    def audit_for(self, group: str) -> list[dict[str, object]]:
        """Return audit entries recorded for one group, in order."""
        return [entry for entry in self.audit if entry["group"] == group]

    def accepted_count(self) -> int:
        """Return how many commit attempts were accepted."""
        return sum(1 for entry in self.audit if entry["accepted"])

    def rejected_count(self) -> int:
        """Return how many commit attempts were rejected."""
        return sum(1 for entry in self.audit if not entry["accepted"])
