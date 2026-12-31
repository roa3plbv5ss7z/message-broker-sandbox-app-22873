"""Compose healthcheck against the running broker service."""

from __future__ import annotations

import json
import os
import sys
import urllib.request


def main() -> int:
    """Exit zero only when health reports ok and Redis mirrors answer."""
    port = os.environ.get("PORT", "3200")
    url = f"http://127.0.0.1:{port}/health"
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            body = json.loads(response.read().decode("utf-8"))
    except Exception as error:
        print(f"healthcheck failed: {error}")
        return 1
    if not body.get("ok"):
        print(f"healthcheck not ok: {body}")
        return 1
    if os.environ.get("REDIS_URL") and not body.get("redis", {}).get("ok"):
        print(f"healthcheck redis not ok: {body.get('redis')}")
        return 1
    print("healthcheck ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
