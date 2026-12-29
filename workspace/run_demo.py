"""Legitimate traffic demo that must pass before and after the patch."""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from broker.broker import Broker
from broker.offsets import sign_offset


def main() -> int:
    """Publish, fetch through a wildcard subscription and commit signed."""
    broker = Broker()
    broker.publish("tenant-a.orders.created", "synthetic-order-1001")
    broker.publish("tenant-a.orders.shipped", "synthetic-order-1002")
    broker.publish("tenant-b.orders.created", "synthetic-order-2001")

    fetched = broker.fetch("tenant-a", "tenant-a.orders.*")
    print(f"fetched={len(fetched)} topics={broker.subscribe('tenant-a', 'tenant-a.orders.*')}")
    for message in fetched:
        broker.ack(message.seq)

    broker.register_group("orders-reader", "tenant-a", "synthetic-label-a")
    signature = sign_offset("synthetic-label-a", "orders-reader", "tenant-a", 2)
    cursor = broker.commit_offset("orders-reader", "tenant-a", 2, signature)
    print(f"cursor={cursor} dead_letters={len(broker.dead_letters)}")
    return 0 if len(fetched) == 2 and cursor == 2 else 1


if __name__ == "__main__":
    raise SystemExit(main())
