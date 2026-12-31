"""Delivery engine for fetch, acknowledgement, and retry handling.

Fetching is read only: messages stay pending until a consumer
acknowledges them or exhausts the attempt ceiling through negative
acknowledgements, at which point they move to the dead letter queue.
"""

from __future__ import annotations

from dataclasses import dataclass

from broker.messages import Message
from broker.routing import Router
from broker.storage import MessageLog
from broker.topics import TopicRegistry


@dataclass
class DeliveryEngine:
    """Fetch and acknowledgement behaviour over the message log."""

    log: MessageLog
    registry: TopicRegistry
    router: Router
    max_attempts: int = 3

    def fetch(self, tenant: str, pattern: str,
              limit: int | None = None) -> list[Message]:
        """Return pending messages on topics the pattern reaches."""
        topics = self.router.reachable_topics(tenant, pattern, self.registry.topics())
        pending = self.log.pending_on(topics)
        if limit is not None and limit >= 0:
            pending = pending[:limit]
        for topic in topics:
            delivered = sum(1 for message in pending if message.topic == topic)
            if delivered:
                self.router.note_delivery(topic, delivered)
        return pending

    def ack(self, seq: int) -> Message:
        """Acknowledge one message and update topic counters."""
        message = self.log.acknowledge(seq)
        self.registry.record_ack(message.topic)
        return message

    def nack(self, seq: int) -> tuple[Message, bool]:
        """Record one failed delivery, dead lettering at the ceiling."""
        message, dead = self.log.record_failure(seq, self.max_attempts)
        if dead:
            self.registry.record_dead_letter(message.topic)
        return message, dead

    def ack_many(self, seqs: list[int]) -> list[Message]:
        """Acknowledge a batch, stopping at the first unknown sequence."""
        return [self.ack(seq) for seq in seqs]

    def pending_count(self, tenant: str, pattern: str) -> int:
        """Return how many messages one subscription could fetch now."""
        topics = self.router.reachable_topics(tenant, pattern, self.registry.topics())
        return len(self.log.pending_on(topics))

    def dead_letters(self, limit: int = 100) -> list[Message]:
        """Return recent dead lettered messages, oldest first."""
        if limit <= 0:
            return []
        return self.log.dead_letters[-limit:]
