"""Consumer group registry metadata.

The offset store owns cursors and signing material. This registry
keeps the operational view around it: which tenant owns a group, when
it registered, how many members it claims, and how far behind the
log tail its cursor sits.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from broker.errors import DuplicateGroupError, ValidationError


@dataclass
class ConsumerGroup:
    """Operational record for one consumer group."""

    name: str
    tenant: str
    members: int = 1
    registered_at: float = field(default_factory=time.time)
    last_commit_at: float | None = None

    def to_dict(self, cursor: int, log_tail: int) -> dict[str, object]:
        """Render the group with its cursor and lag."""
        return {
            "group": self.name,
            "tenant": self.tenant,
            "members": self.members,
            "cursor": cursor,
            "lag": max(0, log_tail - cursor),
            "registered_at": round(self.registered_at, 3),
            "last_commit_at": (
                round(self.last_commit_at, 3) if self.last_commit_at else None
            ),
        }


@dataclass
class GroupRegistry:
    """Registry of consumer groups keyed by name."""

    groups: dict[str, ConsumerGroup] = field(default_factory=dict)

    def register(self, name: str, tenant: str, members: int = 1) -> ConsumerGroup:
        """Register one group, rejecting ownership changes."""
        if not name or not tenant:
            raise ValidationError("group and tenant are required")
        if members < 1:
            raise ValidationError("members must be positive")
        existing = self.groups.get(name)
        if existing is not None:
            if existing.tenant != tenant:
                raise DuplicateGroupError(name)
            existing.members = members
            return existing
        group = ConsumerGroup(name=name, tenant=tenant, members=members)
        self.groups[name] = group
        return group

    def note_commit(self, name: str) -> None:
        """Stamp the most recent accepted commit for a group."""
        group = self.groups.get(name)
        if group is not None:
            group.last_commit_at = time.time()

    def names(self) -> list[str]:
        """Return sorted registered group names."""
        return sorted(self.groups)

    def for_tenant(self, tenant: str) -> list[ConsumerGroup]:
        """Return groups owned by one tenant, sorted by name."""
        return [self.groups[name] for name in self.names()
                if self.groups[name].tenant == tenant]

    def summary(self, cursors: dict[str, int], log_tail: int) -> list[dict[str, object]]:
        """Return every group rendered with cursor and lag."""
        return [
            self.groups[name].to_dict(cursors.get(name, 0), log_tail)
            for name in self.names()
        ]
