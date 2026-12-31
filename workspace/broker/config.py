"""Runtime configuration for the broker service.

Values come from environment variables in the container and from
explicit arguments in tests. Every limit is validated at startup so a
misconfigured deployment fails loudly instead of degrading quietly.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from broker.errors import ValidationError


@dataclass(frozen=True)
class BrokerConfig:
    """Validated settings shared by the broker and its HTTP adapter."""

    host: str = "0.0.0.0"
    port: int = 3200
    max_attempts: int = 3
    max_payload_bytes: int = 65536
    max_topic_segments: int = 8
    redis_url: str | None = None
    mirror_prefix: str = "broker"

    def validate(self) -> "BrokerConfig":
        """Check every field and return self for chaining."""
        if not 1 <= self.port <= 65535:
            raise ValidationError("port out of range")
        if self.max_attempts < 1:
            raise ValidationError("max_attempts must be positive")
        if self.max_payload_bytes < 64:
            raise ValidationError("max_payload_bytes too small")
        if self.max_topic_segments < 2:
            raise ValidationError("max_topic_segments too small")
        if not self.mirror_prefix or ":" in self.mirror_prefix:
            raise ValidationError("mirror_prefix must be a plain label")
        return self

    @classmethod
    def from_env(cls, environ: dict[str, str] | None = None) -> "BrokerConfig":
        """Build a configuration from process environment values."""
        env = os.environ if environ is None else environ

        def integer(name: str, fallback: int) -> int:
            raw = env.get(name)
            if raw is None or raw.strip() == "":
                return fallback
            try:
                return int(raw)
            except ValueError as error:
                raise ValidationError(name + " must be an integer") from error

        return cls(
            host=env.get("HOST", "0.0.0.0"),
            port=integer("PORT", 3200),
            max_attempts=integer("MAX_ATTEMPTS", 3),
            max_payload_bytes=integer("MAX_PAYLOAD_BYTES", 65536),
            max_topic_segments=integer("MAX_TOPIC_SEGMENTS", 8),
            redis_url=env.get("REDIS_URL") or None,
            mirror_prefix=env.get("MIRROR_PREFIX", "broker"),
        ).validate()

    def public_summary(self) -> dict[str, object]:
        """Return the non sensitive settings shown on the health route."""
        return {
            "port": self.port,
            "max_attempts": self.max_attempts,
            "max_payload_bytes": self.max_payload_bytes,
            "max_topic_segments": self.max_topic_segments,
            "redis_configured": self.redis_url is not None,
        }
