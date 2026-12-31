"""Synthetic multi tenant message broker used by the patching task.

Importing the package wires every service module, including the HTTP
adapter, so the main entry runtime reaches the full module graph.
"""

from broker import (
    acl,
    audit,
    broker,
    config,
    delivery,
    errors,
    groups,
    http_api,
    messages,
    metrics,
    offsets,
    redis_store,
    routing,
    storage,
    topics,
)
from broker.acl import can_subscribe, matching_topics
from broker.broker import Broker, Message
from broker.config import BrokerConfig
from broker.http_api import dispatch, serve
from broker.offsets import OffsetStore, sign_offset

__all__ = [
    "Broker",
    "BrokerConfig",
    "Message",
    "OffsetStore",
    "acl",
    "audit",
    "broker",
    "can_subscribe",
    "config",
    "delivery",
    "dispatch",
    "errors",
    "groups",
    "http_api",
    "matching_topics",
    "messages",
    "metrics",
    "offsets",
    "redis_store",
    "routing",
    "serve",
    "sign_offset",
    "storage",
    "topics",
]
