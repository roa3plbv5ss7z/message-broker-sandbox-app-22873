"""Deterministic synthetic seed for the broker patching task.

Running this module rewrites ``topics.json`` and ``messages.jsonl``
next to it with byte identical content: 3 tenants, 42 topics and 900
messages from fixed seed 22873 with virtual timestamps.
"""

from __future__ import annotations

import json
import pathlib
import random

SEED = 22873
TENANTS = ["tenant-a", "tenant-b", "tenant-c"]
STREAMS = [
    "orders.created",
    "orders.shipped",
    "orders-archive.created",
    "payments.authorized",
    "payments.refunded",
    "payments-archive.authorized",
    "shipping.labelled",
    "shipping.delivered",
    "inventory.reserved",
    "inventory.released",
    "returns.requested",
    "returns.inspected",
    "invoices.issued",
    "invoices.paid",
]
MESSAGE_COUNT = 900


def build_topics() -> list[str]:
    """Return the 42 synthetic topic names in sorted order."""
    return sorted(f"{tenant}.{stream}" for tenant in TENANTS for stream in STREAMS)


def build_messages() -> list[dict[str, object]]:
    """Return 900 deterministic synthetic messages across all topics."""
    rng = random.Random(SEED)
    topics = build_topics()
    messages: list[dict[str, object]] = []
    for seq in range(1, MESSAGE_COUNT + 1):
        topic = topics[(seq - 1) % len(topics)]
        tenant = topic.split(".", 1)[0]
        messages.append(
            {
                "seq": seq,
                "topic": topic,
                "tenant": tenant,
                "payload": f"synthetic-order-{rng.randrange(100000, 999999)}",
                "virtual_ts": 1700000000 + seq * 7,
            }
        )
    return messages


def main() -> int:
    """Write the seed files next to this script and report their sizes."""
    here = pathlib.Path(__file__).resolve().parent
    topics = build_topics()
    messages = build_messages()
    (here / "topics.json").write_text(
        json.dumps({"seed": SEED, "tenants": TENANTS, "topics": topics}, indent=2) + "\n",
        encoding="utf-8",
    )
    lines = [json.dumps(message, sort_keys=True) for message in messages]
    (here / "messages.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"topics={len(topics)} messages={len(messages)} seed={SEED}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
