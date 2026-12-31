"""Multi tenant message broker assembled from the service modules.

The broker owns the message log, topic registry, subscription
router, delivery engine, consumer group registry, offset store,
metrics, and audit trail. Publishers append to topics, consumers
fetch through tenant patterns, and cursors advance through the
offset store. An optional Redis mirror records events externally.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from broker.acl import PatternBook
from broker.audit import AuditTrail
from broker.config import BrokerConfig
from broker.delivery import DeliveryEngine
from broker.groups import GroupRegistry
from broker.messages import Message, validate_headers, validate_payload
from broker.metrics import Metrics
from broker.offsets import OffsetStore
from broker.redis_store import RedisMirror
from broker.routing import Router
from broker.storage import MessageLog
from broker.topics import TopicRegistry, tenant_of, validate_topic

__all__ = ["Broker", "Message"]


@dataclass
class Broker:
    """Topic log plus consumer group cursors and a dead letter queue."""

    config: BrokerConfig = field(default_factory=BrokerConfig)
    log: MessageLog = field(default_factory=MessageLog)
    registry: TopicRegistry = field(default_factory=TopicRegistry)
    router: Router = field(default_factory=Router)
    offsets: OffsetStore = field(default_factory=OffsetStore)
    groups: GroupRegistry = field(default_factory=GroupRegistry)
    metrics: Metrics = field(default_factory=Metrics)
    audit_trail: AuditTrail = field(default_factory=AuditTrail)
    pattern_book: PatternBook = field(default_factory=PatternBook)
    mirror: RedisMirror | None = None

    def __post_init__(self) -> None:
        """Wire the delivery engine and mirror from the configuration."""
        self.config.validate()
        self.delivery = DeliveryEngine(
            log=self.log,
            registry=self.registry,
            router=self.router,
            max_attempts=self.config.max_attempts,
        )
        if self.mirror is None and self.config.redis_url:
            self.mirror = RedisMirror(
                url=self.config.redis_url, prefix=self.config.mirror_prefix)

    @property
    def messages(self) -> list[Message]:
        """Return every message in the log, in sequence order."""
        return self.log.messages

    @property
    def dead_letters(self) -> list[Message]:
        """Return messages transferred to the dead letter queue."""
        return self.log.dead_letters

    @property
    def max_attempts(self) -> int:
        """Return the delivery attempt ceiling before dead lettering."""
        return self.config.max_attempts

    def publish(self, topic: str, payload: str,
                headers: dict[str, str] | None = None) -> Message:
        """Append one message to the log and return it."""
        clean_topic = validate_topic(topic, self.config.max_topic_segments)
        clean_payload = validate_payload(payload, self.config.max_payload_bytes)
        clean_headers = validate_headers(headers)
        message = self.log.append(clean_topic, clean_payload, clean_headers)
        self.registry.record_publish(clean_topic, message.payload_bytes)
        self.metrics.increment("published")
        self.audit_trail.record("publish", tenant_of(clean_topic), clean_topic)
        if self.mirror is not None:
            self.mirror.mirror_publish(message)
        return message

    def topics(self) -> list[str]:
        """Return the sorted distinct topic names seen so far."""
        return self.registry.topics()

    def subscribe(self, tenant: str, pattern: str) -> list[str]:
        """Return existing topics the tenant pattern subscribes to."""
        return self.pattern_book.observe(tenant, pattern, self.topics())

    def register_subscription(self, tenant: str, pattern: str,
                              group: str) -> dict[str, object]:
        """Register one standing subscription for a consumer group."""
        subscription = self.router.subscribe(tenant, pattern, group)
        self.metrics.increment("subscriptions")
        self.audit_trail.record("subscribe", tenant, pattern)
        return subscription.to_dict()

    def fetch(self, tenant: str, pattern: str,
              limit: int | None = None) -> list[Message]:
        """Return unacknowledged messages on subscribed topics, in order."""
        fetched = self.delivery.fetch(tenant, pattern, limit)
        self.metrics.increment("fetched", len(fetched))
        self.audit_trail.record("fetch", tenant, pattern)
        return fetched

    def ack(self, seq: int) -> None:
        """Mark one message acknowledged by sequence number."""
        self.delivery.ack(seq)
        self.metrics.increment("acknowledged")

    def nack(self, seq: int) -> bool:
        """Record a failed delivery. Return True when dead lettered."""
        _, dead = self.delivery.nack(seq)
        self.metrics.increment("nacked")
        if dead:
            self.metrics.increment("dead_lettered")
            self.audit_trail.record("dead_letter", "broker", str(seq))
        return dead

    def register_group(self, group: str, tenant: str, secret: str) -> None:
        """Register a consumer group with the offset store."""
        self.offsets.register_group(group, tenant, secret)
        self.groups.register(group, tenant)
        self.metrics.increment("groups_registered")
        self.audit_trail.record("register_group", tenant, group)

    def commit_offset(
        self,
        group: str,
        tenant: str,
        offset: int,
        signature: str | None = None,
    ) -> int:
        """Commit a consumer group cursor through the offset store."""
        try:
            cursor = self.offsets.commit(group, tenant, offset, signature)
        except Exception:
            self.metrics.increment("commits_rejected")
            raise
        self.groups.note_commit(group)
        self.metrics.increment("commits_accepted")
        self.audit_trail.record("commit", tenant, group)
        if self.mirror is not None:
            self.mirror.mirror_commit(group, tenant, cursor)
        return cursor

    def health(self) -> dict[str, object]:
        """Return service health including mirror reachability."""
        mirror = {"mode": "off", "ok": True, "log_length": 0}
        if self.mirror is not None:
            mirror = self.mirror.health()
        return {
            "ok": bool(mirror["ok"]),
            "messages": len(self.log.messages),
            "backlog": self.log.backlog(),
            "topics": len(self.registry.topics()),
            "tenants": self.registry.tenants(),
            "groups": self.groups.names(),
            "dead_letters": len(self.log.dead_letters),
            "redis": mirror,
            "config": self.config.public_summary(),
        }

    def snapshot(self) -> dict[str, object]:
        """Return the full operator view of broker state."""
        tail = self.log.messages[-1].seq if self.log.messages else 0
        return {
            "health": self.health(),
            "topics": self.registry.summary(),
            "subscriptions": self.router.summary(),
            "patterns": self.pattern_book.summary(),
            "groups": self.groups.summary(self.offsets.snapshot(), tail),
            "offsets": self.offsets.snapshot(),
            "log": self.log.stats(),
            "metrics": self.metrics.snapshot(),
            "audit_counts": self.audit_trail.counts(),
        }
