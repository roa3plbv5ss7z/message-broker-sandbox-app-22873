"""Subscription matching for segmented broker topics.

Topic names are dot separated, for example ``tenant-a.orders.created``.
The first segment names the owning tenant. A subscription pattern may
end with a wildcard segment, for example ``tenant-a.orders.*``.
"""

from __future__ import annotations


def split_segments(name: str) -> list[str]:
    """Split a topic or pattern name into its dot separated segments."""
    if not name:
        return []
    return name.split(".")


def can_subscribe(tenant: str, pattern: str, topic: str) -> bool:
    """Return True when ``tenant`` may subscribe to ``topic`` via ``pattern``."""
    if not tenant or not pattern or not topic:
        return False
    if pattern.endswith(".*"):
        return topic.startswith(pattern[:-2])
    return pattern == topic


def matching_topics(tenant: str, pattern: str, topics: list[str]) -> list[str]:
    """Return the topics from ``topics`` that the pattern subscribes to."""
    return [topic for topic in topics if can_subscribe(tenant, pattern, topic)]
