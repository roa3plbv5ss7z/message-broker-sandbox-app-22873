"""Subscription matching for segmented broker topics.

Topic names are dot separated, for example ``tenant-a.orders.created``.
The first segment names the owning tenant. A subscription pattern may
end with a wildcard segment, for example ``tenant-a.orders.*``. The
router and the delivery engine both ask this module whether one
tenant pattern reaches one concrete topic.
"""

from __future__ import annotations

from dataclasses import dataclass, field


def split_segments(name: str) -> list[str]:
    """Split a topic or pattern name into its dot separated segments."""
    if not name:
        return []
    return name.split(".")


def is_wildcard_pattern(pattern: str) -> bool:
    """Return True when a pattern carries a trailing wildcard segment."""
    return pattern.endswith(".*") or pattern == "*"


def pattern_family(pattern: str) -> str:
    """Return the literal family a pattern names, without any wildcard."""
    if pattern.endswith(".*"):
        return pattern[:-2]
    return pattern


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


@dataclass
class PatternBook:
    """Bookkeeping of patterns the service has been asked about.

    The book only records usage counts for operator reporting. Every
    matching decision still goes through :func:`can_subscribe` so the
    book can never drift away from the live matcher behaviour.
    """

    counts: dict[str, int] = field(default_factory=dict)
    matches: dict[str, int] = field(default_factory=dict)

    def observe(self, tenant: str, pattern: str, topics: list[str]) -> list[str]:
        """Match one pattern against topics and record the outcome."""
        reached = matching_topics(tenant, pattern, topics)
        key = tenant + " " + pattern
        self.counts[key] = self.counts.get(key, 0) + 1
        self.matches[key] = self.matches.get(key, 0) + len(reached)
        return reached

    def summary(self) -> list[dict[str, object]]:
        """Return per pattern usage counters sorted by pattern key."""
        rows: list[dict[str, object]] = []
        for key in sorted(self.counts):
            tenant, _, pattern = key.partition(" ")
            rows.append({
                "tenant": tenant,
                "pattern": pattern,
                "family": pattern_family(pattern),
                "wildcard": is_wildcard_pattern(pattern),
                "queries": self.counts[key],
                "topics_matched": self.matches.get(key, 0),
            })
        return rows

    def reset(self) -> None:
        """Clear every recorded counter."""
        self.counts.clear()
        self.matches.clear()
