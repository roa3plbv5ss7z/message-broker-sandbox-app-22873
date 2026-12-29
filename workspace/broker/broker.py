"""Minimal in memory message broker built on the ACL and offset layers."""

from __future__ import annotations

from dataclasses import dataclass, field

from broker.acl import matching_topics
from broker.offsets import OffsetStore


@dataclass
class Message:
    """One published message with its delivery attempt counter."""

    seq: int
    topic: str
    payload: str
    attempts: int = 0
    acknowledged: bool = False


@dataclass
class Broker:
    """Topic log plus consumer group cursors and a dead letter queue."""

    messages: list[Message] = field(default_factory=list)
    dead_letters: list[Message] = field(default_factory=list)
    offsets: OffsetStore = field(default_factory=OffsetStore)
    max_attempts: int = 3

    def publish(self, topic: str, payload: str) -> Message:
        """Append one message to the log and return it."""
        message = Message(seq=len(self.messages) + 1, topic=topic, payload=payload)
        self.messages.append(message)
        return message

    def topics(self) -> list[str]:
        """Return the sorted distinct topic names seen so far."""
        return sorted({message.topic for message in self.messages})

    def subscribe(self, tenant: str, pattern: str) -> list[str]:
        """Return existing topics the tenant pattern subscribes to."""
        return matching_topics(tenant, pattern, self.topics())

    def fetch(self, tenant: str, pattern: str) -> list[Message]:
        """Return unacknowledged messages on subscribed topics, in order."""
        allowed = set(self.subscribe(tenant, pattern))
        return [
            message
            for message in self.messages
            if message.topic in allowed and not message.acknowledged
        ]

    def ack(self, seq: int) -> None:
        """Mark one message acknowledged by sequence number."""
        for message in self.messages:
            if message.seq == seq:
                message.acknowledged = True
                return
        raise KeyError(seq)

    def nack(self, seq: int) -> bool:
        """Record a failed delivery. Return True when dead lettered."""
        for message in self.messages:
            if message.seq == seq:
                message.attempts += 1
                if message.attempts >= self.max_attempts:
                    message.acknowledged = True
                    self.dead_letters.append(message)
                    return True
                return False
        raise KeyError(seq)

    def register_group(self, group: str, tenant: str, secret: str) -> None:
        """Register a consumer group with the offset store."""
        self.offsets.register_group(group, tenant, secret)

    def commit_offset(
        self,
        group: str,
        tenant: str,
        offset: int,
        signature: str | None = None,
    ) -> int:
        """Commit a consumer group cursor through the offset store."""
        return self.offsets.commit(group, tenant, offset, signature)
