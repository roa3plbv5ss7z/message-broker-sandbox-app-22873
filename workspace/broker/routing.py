"""Subscription registry and fanout planning.

A subscription binds one tenant and pattern to a consumer group. The
router answers which subscriptions cover a freshly published topic
and which topics a pattern currently reaches, delegating the actual
matching decision to the ACL module every time.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from broker.acl import can_subscribe, matching_topics
from broker.errors import ValidationError


@dataclass
class Subscription:
    """One tenant pattern registration held by a consumer group."""

    tenant: str
    pattern: str
    group: str
    deliveries: int = 0

    def to_dict(self) -> dict[str, object]:
        """Render the subscription as a JSON ready mapping."""
        return {
            "tenant": self.tenant,
            "pattern": self.pattern,
            "group": self.group,
            "deliveries": self.deliveries,
        }


@dataclass
class Router:
    """Registry of subscriptions with fanout lookup."""

    subscriptions: list[Subscription] = field(default_factory=list)

    def subscribe(self, tenant: str, pattern: str, group: str) -> Subscription:
        """Register one subscription, returning the existing row on repeats."""
        if not tenant or not pattern or not group:
            raise ValidationError("tenant, pattern, and group are required")
        for existing in self.subscriptions:
            if (existing.tenant, existing.pattern, existing.group) == (
                    tenant, pattern, group):
                return existing
        subscription = Subscription(tenant=tenant, pattern=pattern, group=group)
        self.subscriptions.append(subscription)
        return subscription

    def unsubscribe(self, tenant: str, pattern: str, group: str) -> bool:
        """Remove one subscription, reporting whether it existed."""
        before = len(self.subscriptions)
        self.subscriptions = [
            item for item in self.subscriptions
            if (item.tenant, item.pattern, item.group) != (tenant, pattern, group)
        ]
        return len(self.subscriptions) != before

    def covering(self, topic: str) -> list[Subscription]:
        """Return subscriptions whose pattern reaches one topic."""
        return [
            item for item in self.subscriptions
            if can_subscribe(item.tenant, item.pattern, topic)
        ]

    def fanout(self, topic: str) -> list[str]:
        """Return sorted group names that should receive one topic."""
        groups = {item.group for item in self.covering(topic)}
        return sorted(groups)

    def note_delivery(self, topic: str, count: int) -> None:
        """Add delivered message counts to covering subscriptions."""
        for item in self.covering(topic):
            item.deliveries += count

    def reachable_topics(self, tenant: str, pattern: str,
                         topics: list[str]) -> list[str]:
        """Return topics one pattern reaches through the ACL module."""
        return matching_topics(tenant, pattern, topics)

    def summary(self) -> list[dict[str, object]]:
        """Return every subscription rendered for the API."""
        return [item.to_dict() for item in self.subscriptions]
