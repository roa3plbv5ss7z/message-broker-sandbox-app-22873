"""Append only message log with topic indexing.

The log keeps every published message in sequence order and indexes
positions by topic so a fetch only scans the streams a subscription
covers. Acknowledged and dead lettered messages stay in the log for
audit until an operator compacts them away.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from broker.errors import UnknownMessageError
from broker.messages import Message


@dataclass
class MessageLog:
    """Sequence ordered message storage with a per topic index."""

    messages: list[Message] = field(default_factory=list)
    dead_letters: list[Message] = field(default_factory=list)
    _by_topic: dict[str, list[int]] = field(default_factory=dict)
    _by_seq: dict[int, Message] = field(default_factory=dict)

    def append(self, topic: str, payload: str,
               headers: dict[str, str] | None = None) -> Message:
        """Append one message and return the stored record."""
        message = Message(
            seq=len(self.messages) + 1,
            topic=topic,
            payload=payload,
            headers=dict(headers or {}),
        )
        self.messages.append(message)
        self._by_seq[message.seq] = message
        self._by_topic.setdefault(topic, []).append(message.seq)
        return message

    def get(self, seq: int) -> Message:
        """Return one message by sequence number."""
        message = self._by_seq.get(seq)
        if message is None:
            raise UnknownMessageError(seq)
        return message

    def pending_on(self, topics: list[str]) -> list[Message]:
        """Return unacknowledged messages on the given topics, in order."""
        wanted = set(topics)
        seqs: list[int] = []
        for topic in wanted:
            seqs.extend(self._by_topic.get(topic, []))
        pending = []
        for seq in sorted(seqs):
            message = self._by_seq[seq]
            if not message.acknowledged:
                pending.append(message)
        return pending

    def acknowledge(self, seq: int) -> Message:
        """Mark one message acknowledged and return it."""
        message = self.get(seq)
        message.acknowledged = True
        return message

    def record_failure(self, seq: int, max_attempts: int) -> tuple[Message, bool]:
        """Count one failed delivery, dead lettering at the ceiling."""
        message = self.get(seq)
        message.attempts += 1
        if message.attempts >= max_attempts and not message.dead_lettered:
            message.acknowledged = True
            message.dead_lettered = True
            self.dead_letters.append(message)
            return message, True
        return message, False

    def backlog(self) -> int:
        """Return how many messages still await acknowledgement."""
        return sum(1 for message in self.messages if not message.acknowledged)

    def tail(self, count: int) -> list[Message]:
        """Return the most recent messages, oldest first."""
        if count <= 0:
            return []
        return self.messages[-count:]

    def compact(self) -> int:
        """Drop acknowledged non dead letter records from the index.

        Sequence numbers are preserved on the surviving records so
        consumer cursors keep their meaning. Returns the drop count.
        """
        survivors = [
            message for message in self.messages
            if not message.acknowledged or message.dead_lettered
        ]
        dropped = len(self.messages) - len(survivors)
        self.messages = survivors
        self._by_seq = {message.seq: message for message in survivors}
        self._by_topic = {}
        for message in survivors:
            self._by_topic.setdefault(message.topic, []).append(message.seq)
        return dropped

    def stats(self) -> dict[str, object]:
        """Return log size counters for the metrics route."""
        return {
            "messages": len(self.messages),
            "backlog": self.backlog(),
            "dead_letters": len(self.dead_letters),
            "indexed_topics": len(self._by_topic),
            "next_seq": (self.messages[-1].seq + 1) if self.messages else 1,
        }
