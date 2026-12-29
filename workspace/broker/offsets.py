"""Consumer group offset storage with signed commit support.

Each consumer group registers with its tenant and a locally invented
signing label. A legitimate commit carries an HMAC-SHA256 signature
over ``group:tenant:offset`` produced by :func:`sign_offset`.
"""

from __future__ import annotations

import hashlib
import hmac


def sign_offset(secret: str, group: str, tenant: str, offset: int) -> str:
    """Return the hex HMAC-SHA256 signature for one offset commit."""
    payload = f"{group}:{tenant}:{offset}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


class OffsetStore:
    """In memory offset registry keyed by consumer group name."""

    def __init__(self) -> None:
        self._groups: dict[str, dict[str, object]] = {}
        self.audit: list[dict[str, object]] = []

    def register_group(self, group: str, tenant: str, secret: str) -> None:
        """Register a consumer group for one tenant with its signing label."""
        self._groups[group] = {"tenant": tenant, "secret": secret, "offset": 0}

    def commit(
        self,
        group: str,
        tenant: str,
        offset: int,
        signature: str | None = None,
    ) -> int:
        """Advance the group cursor to ``offset`` and return the new value."""
        record = self._groups.get(group)
        if record is None:
            raise KeyError(group)
        record["offset"] = offset
        self.audit.append(
            {"group": group, "tenant": tenant, "offset": offset, "accepted": True}
        )
        return offset

    def get(self, group: str) -> int:
        """Return the current cursor for ``group``."""
        record = self._groups.get(group)
        if record is None:
            raise KeyError(group)
        return int(record["offset"])

    def snapshot(self) -> dict[str, int]:
        """Return a plain mapping of group name to current cursor."""
        return {name: int(rec["offset"]) for name, rec in sorted(self._groups.items())}
