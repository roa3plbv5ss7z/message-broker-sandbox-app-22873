"""Message records and their wire representation.

A message is immutable apart from its delivery bookkeeping. Headers
carry small string metadata from publishers, and the serialised form
is what the HTTP adapter and the Redis mirror both store.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from broker.errors import PayloadTooLargeError, ValidationError


@dataclass
class Message:
    """One published message with its delivery attempt counter."""

    seq: int
    topic: str
    payload: str
    attempts: int = 0
    acknowledged: bool = False
    headers: dict[str, str] = field(default_factory=dict)
    dead_lettered: bool = False

    @property
    def tenant(self) -> str:
        """Return the owning tenant segment of the topic."""
        return self.topic.split(".", 1)[0]

    @property
    def payload_bytes(self) -> int:
        """Return the UTF-8 size of the payload."""
        return len(self.payload.encode("utf-8"))

    def to_dict(self) -> dict[str, object]:
        """Render the message as a JSON ready mapping."""
        return {
            "seq": self.seq,
            "topic": self.topic,
            "payload": self.payload,
            "attempts": self.attempts,
            "acknowledged": self.acknowledged,
            "headers": dict(self.headers),
            "dead_lettered": self.dead_lettered,
        }

    def to_json(self) -> str:
        """Serialise the message for the mirror store."""
        return json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "Message":
        """Rebuild a message from its serialised mapping."""
        headers = data.get("headers") or {}
        return cls(
            seq=int(data["seq"]),  # type: ignore[arg-type]
            topic=str(data["topic"]),
            payload=str(data["payload"]),
            attempts=int(data.get("attempts", 0)),  # type: ignore[arg-type]
            acknowledged=bool(data.get("acknowledged", False)),
            headers={str(k): str(v) for k, v in dict(headers).items()},  # type: ignore[arg-type]
            dead_lettered=bool(data.get("dead_lettered", False)),
        )


def validate_payload(payload: object, max_bytes: int) -> str:
    """Return a payload string that satisfies the size ceiling."""
    if not isinstance(payload, str):
        raise ValidationError("payload must be a string")
    if len(payload.encode("utf-8")) > max_bytes:
        raise PayloadTooLargeError("payload exceeds the configured ceiling")
    return payload


def validate_headers(headers: object) -> dict[str, str]:
    """Return a clean string header mapping from caller input."""
    if headers is None:
        return {}
    if not isinstance(headers, dict):
        raise ValidationError("headers must be an object")
    clean: dict[str, str] = {}
    for key, value in headers.items():
        if not isinstance(key, str) or not key or len(key) > 64:
            raise ValidationError("header names must be short strings")
        if not isinstance(value, str) or len(value) > 256:
            raise ValidationError("header values must be short strings")
        clean[key] = value
    if len(clean) > 16:
        raise ValidationError("too many headers")
    return clean
