"""Live container tests against the HTTP service and Redis mirror.

Skipped unless REQUIRE_LIVE_INFRA=1, which the Compose verify
profile sets. The checks exercise the patched behaviour end to end:
tenant isolation on fetch, signed offset commits, and the Redis
mirror recording both.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import unittest
import urllib.error
import urllib.request
import uuid

try:
    from tests import helpers  # noqa: F401
except ImportError:
    import helpers  # noqa: F401

REQUIRE_LIVE = os.environ.get("REQUIRE_LIVE_INFRA") == "1"
API = os.environ.get("API_BASE_URL", "http://api:3200")


def call(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    """Call the broker HTTP API and return status plus JSON body."""
    raw = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        API + path, data=raw, method=method,
        headers={"content-type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read().decode("utf-8"))


def signature(secret: str, group: str, tenant: str, offset: int) -> str:
    """Compute the contract signature for one commit."""
    payload = f"{group}:{tenant}:{offset}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


@unittest.skipUnless(REQUIRE_LIVE, "live infra not required in this run")
class LiveIntegrationTests(unittest.TestCase):
    """End to end tenant isolation and signed commits over HTTP."""

    def test_health_reports_redis(self) -> None:
        code, body = call("GET", "/health")
        self.assertEqual(code, 200, body)
        self.assertTrue(body["ok"])
        self.assertEqual(body["redis"]["mode"], "redis")
        self.assertTrue(body["redis"]["ok"])

    def test_fetch_isolation_and_signed_commit(self) -> None:
        marker = uuid.uuid4().hex[:8]
        for topic in ("tenant-a.orders.created",
                      "tenant-a.orders-archive.created",
                      "tenant-b.orders.created"):
            code, body = call("POST", "/publish",
                              {"topic": topic, "payload": "live-" + marker})
            self.assertEqual(code, 201, body)
        code, body = call(
            "GET", "/fetch?tenant=tenant-a&pattern=tenant-a.orders.*")
        self.assertEqual(code, 200, body)
        topics = {item["topic"] for item in body["items"]
                  if item["payload"] == "live-" + marker}
        self.assertEqual(topics, {"tenant-a.orders.created"})
        code, body = call(
            "GET", "/fetch?tenant=tenant-a&pattern=tenant-b.orders.*")
        self.assertEqual(code, 200, body)
        leaked = [item for item in body["items"]
                  if item["payload"] == "live-" + marker]
        self.assertEqual(leaked, [])

        group = "live-reader-" + marker
        code, body = call("POST", "/groups", {
            "group": group, "tenant": "tenant-a", "secret": "live-label"})
        self.assertEqual(code, 201, body)
        code, body = call("POST", "/commit", {
            "group": group, "tenant": "tenant-b", "offset": 900,
            "signature": None})
        self.assertEqual(code, 403, body)
        code, body = call("POST", "/commit", {
            "group": group, "tenant": "tenant-a", "offset": 3,
            "signature": signature("live-label", group, "tenant-a", 3)})
        self.assertEqual(code, 200, body)
        self.assertEqual(body["offset"], 3)

        import redis

        client = redis.Redis.from_url(os.environ["REDIS_URL"],
                                      decode_responses=True)
        self.assertTrue(client.ping())
        self.assertEqual(client.hget("broker:offsets", group), "3")
        self.assertGreater(client.llen("broker:log"), 0)


if __name__ == "__main__":
    unittest.main()
