"""Topic registry and naming bookkeeping.

Topics are dot separated names whose first segment is the owning
tenant. The registry tracks which topics exist, how much traffic each
one carried, and which tenants are present. Subscription decisions
live in the ACL module, not here.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from broker.errors import ValidationError


def validate_topic(topic: object, max_segments: int = 8) -> str:
    """Return a topic name that is safe to publish to."""
    if not isinstance(topic, str) or not topic:
        raise ValidationError("topic must be a non empty string")
    if "*" in topic:
        raise ValidationError("published topics must not contain a wildcard")
    segments = topic.split(".")
    if len(segments) > max_segments:
        raise ValidationError("topic has too many segments")
    for segment in segments:
        if not segment:
            raise ValidationError("topic segments must not be empty")
        if segment.strip() != segment or " " in segment:
            raise ValidationError("topic segments must not contain spaces")
    return topic


def tenant_of(topic: str) -> str:
    """Return the owning tenant segment of a topic name."""
    return topic.split(".", 1)[0]


def family_of(topic: str) -> str:
    """Return the topic name without its final segment."""
    head, _, _ = topic.rpartition(".")
    return head or topic


@dataclass
class TopicStats:
    """Traffic counters for one topic."""

    topic: str
    published: int = 0
    acknowledged: int = 0
    dead_lettered: int = 0
    payload_bytes: int = 0

    def to_dict(self) -> dict[str, object]:
        """Render the counters as a JSON ready mapping."""
        return {
            "topic": self.topic,
            "tenant": tenant_of(self.topic),
            "published": self.published,
            "acknowledged": self.acknowledged,
            "dead_lettered": self.dead_lettered,
            "payload_bytes": self.payload_bytes,
        }


@dataclass
class TopicRegistry:
    """Registry of known topics with per topic traffic counters."""

    stats: dict[str, TopicStats] = field(default_factory=dict)

    def record_publish(self, topic: str, payload_bytes: int) -> TopicStats:
        """Note one published message and return the topic counters."""
        entry = self.stats.setdefault(topic, TopicStats(topic=topic))
        entry.published += 1
        entry.payload_bytes += payload_bytes
        return entry

    def record_ack(self, topic: str) -> None:
        """Note one acknowledgement against a topic."""
        entry = self.stats.get(topic)
        if entry is not None:
            entry.acknowledged += 1

    def record_dead_letter(self, topic: str) -> None:
        """Note one dead letter transfer against a topic."""
        entry = self.stats.get(topic)
        if entry is not None:
            entry.dead_lettered += 1

    def topics(self) -> list[str]:
        """Return the sorted distinct topic names seen so far."""
        return sorted(self.stats)

    def tenants(self) -> list[str]:
        """Return the sorted distinct tenants with known topics."""
        return sorted({tenant_of(topic) for topic in self.stats})

    def topics_for_tenant(self, tenant: str) -> list[str]:
        """Return sorted topics owned by one tenant."""
        return [t for t in self.topics() if tenant_of(t) == tenant]

    def families(self) -> dict[str, list[str]]:
        """Group known topics by their parent family name."""
        grouped: dict[str, list[str]] = {}
        for topic in self.topics():
            grouped.setdefault(family_of(topic), []).append(topic)
        return grouped

    def summary(self) -> list[dict[str, object]]:
        """Return per topic counters sorted by topic name."""
        return [self.stats[topic].to_dict() for topic in self.topics()]
