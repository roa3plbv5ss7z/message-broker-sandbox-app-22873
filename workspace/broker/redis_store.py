"""Redis mirror for broker state.

The in memory log stays authoritative for the task. When a Redis URL
is configured, publishes, accepted offset commits, and audit events
are mirrored into Redis lists and hashes so operators can inspect a
running broker from outside the process. The driver is imported
lazily so offline unit runs need no third party package installed.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from broker.messages import Message


@dataclass
class RedisMirror:
    """Best effort mirror of broker events into Redis structures."""

    url: str
    prefix: str = "broker"
    _client: Any = field(default=None, repr=False)

    def client(self) -> Any:
        """Return the connected Redis client, creating it on first use."""
        if self._client is None:
            import redis

            self._client = redis.Redis.from_url(
                self.url, socket_connect_timeout=3, socket_timeout=3,
                decode_responses=True,
            )
        return self._client

    def _key(self, *parts: str) -> str:
        """Build one namespaced mirror key."""
        return ":".join((self.prefix, *parts))

    def ping(self) -> bool:
        """Return True when Redis answers a ping."""
        try:
            return bool(self.client().ping())
        except Exception:
            return False

    def mirror_publish(self, message: Message) -> None:
        """Append one published message to the mirror log list."""
        self.client().rpush(self._key("log"), message.to_json())
        self.client().hincrby(self._key("topic_counts"), message.topic, 1)

    def mirror_commit(self, group: str, tenant: str, offset: int) -> None:
        """Record one accepted cursor in the mirror hash."""
        self.client().hset(self._key("offsets"), group, offset)
        self.client().rpush(
            self._key("commit_audit"),
            json.dumps({"group": group, "tenant": tenant, "offset": offset},
                       sort_keys=True),
        )

    def mirror_event(self, kind: str, actor: str, detail: str) -> None:
        """Append one service event to the mirror audit list."""
        self.client().rpush(
            self._key("audit"),
            json.dumps({"kind": kind, "actor": actor, "detail": detail},
                       sort_keys=True),
        )

    def offsets(self) -> dict[str, int]:
        """Read the mirrored cursor hash back as integers."""
        raw = self.client().hgetall(self._key("offsets"))
        return {str(name): int(value) for name, value in raw.items()}

    def log_length(self) -> int:
        """Return how many messages the mirror log holds."""
        return int(self.client().llen(self._key("log")))

    def health(self) -> dict[str, object]:
        """Return mirror reachability for the health route."""
        ok = self.ping()
        return {"mode": "redis", "ok": ok,
                "log_length": self.log_length() if ok else 0}
