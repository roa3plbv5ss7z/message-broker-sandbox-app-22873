"""Grading tests for broker behaviour that must not regress."""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import time
import unittest

try:
    from tests import helpers  # noqa: F401
except ImportError:
    import helpers  # noqa: F401
from broker.broker import Broker
from broker.offsets import sign_offset

ROOT = helpers.ROOT
WORKSPACE = helpers.WORKSPACE


class RegressionTests(unittest.TestCase):
    """Legitimate traffic, retry handling, seed integrity and pressure."""

    def test_publish_and_fetch_legitimate(self) -> None:
        broker = Broker()
        broker.publish("tenant-a.orders.created", "synthetic-order-1")
        broker.publish("tenant-a.orders.shipped", "synthetic-order-2")
        fetched = broker.fetch("tenant-a", "tenant-a.orders.*")
        self.assertEqual([message.seq for message in fetched], [1, 2])

    def test_fetch_hides_archive_and_other_tenant(self) -> None:
        broker = Broker()
        broker.publish("tenant-a.orders.created", "synthetic-order-1")
        broker.publish("tenant-a.orders-archive.created", "synthetic-order-2")
        broker.publish("tenant-b.orders.created", "synthetic-order-3")
        fetched = broker.fetch("tenant-a", "tenant-a.orders.*")
        self.assertEqual([message.payload for message in fetched], ["synthetic-order-1"])
        self.assertEqual(broker.fetch("tenant-a", "tenant-b.orders.*"), [])

    def test_ack_and_signed_commit_flow(self) -> None:
        broker = Broker()
        broker.publish("tenant-a.orders.created", "synthetic-order-1")
        broker.register_group("orders-reader", "tenant-a", "synthetic-label-a")
        fetched = broker.fetch("tenant-a", "tenant-a.orders.*")
        broker.ack(fetched[0].seq)
        signature = sign_offset("synthetic-label-a", "orders-reader", "tenant-a", 1)
        self.assertEqual(
            broker.commit_offset("orders-reader", "tenant-a", 1, signature), 1
        )
        self.assertEqual(broker.fetch("tenant-a", "tenant-a.orders.*"), [])

    def test_nack_retries_then_dead_letters(self) -> None:
        broker = Broker()
        message = broker.publish("tenant-a.orders.created", "synthetic-order-1")
        self.assertFalse(broker.nack(message.seq))
        self.assertFalse(broker.nack(message.seq))
        self.assertEqual(len(broker.fetch("tenant-a", "tenant-a.orders.*")), 1)
        self.assertTrue(broker.nack(message.seq))
        self.assertEqual(len(broker.dead_letters), 1)
        self.assertEqual(broker.fetch("tenant-a", "tenant-a.orders.*"), [])

    def test_seed_counts(self) -> None:
        seed_dir = WORKSPACE / "seed"
        topics_doc = json.loads((seed_dir / "topics.json").read_text(encoding="utf-8"))
        lines = (seed_dir / "messages.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(topics_doc["tenants"]), 3)
        self.assertEqual(len(topics_doc["topics"]), 42)
        self.assertEqual(len(lines), 900)

    def test_seed_topics_cover_three_tenants(self) -> None:
        seed_dir = WORKSPACE / "seed"
        topics_doc = json.loads((seed_dir / "topics.json").read_text(encoding="utf-8"))
        owners = {topic.split(".", 1)[0] for topic in topics_doc["topics"]}
        self.assertEqual(owners, {"tenant-a", "tenant-b", "tenant-c"})
        for tenant in owners:
            owned = [t for t in topics_doc["topics"] if t.startswith(tenant + ".")]
            self.assertEqual(len(owned), 14)

    def test_reproduce_script_clean_after_patch(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-B", str(WORKSPACE / "reproduce.py")],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("defects_triggered=0", proc.stdout)

    def test_demo_still_passes(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-B", str(WORKSPACE / "run_demo.py")],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_pressure_sample_completes(self) -> None:
        broker = Broker()
        started = time.perf_counter()
        for seq in range(5000):
            broker.publish("tenant-a.orders.created", f"synthetic-order-{seq}")
        fetched = broker.fetch("tenant-a", "tenant-a.orders.*")
        self.assertEqual(len(fetched), 5000)
        for index in range(200):
            group = f"reader-{index}"
            broker.register_group(group, "tenant-a", "synthetic-label-a")
            signature = sign_offset("synthetic-label-a", group, "tenant-a", 5000)
            broker.commit_offset(group, "tenant-a", 5000, signature)
        elapsed = time.perf_counter() - started
        self.assertLess(elapsed, 5.0)

    def test_broker_topics_sorted(self) -> None:
        broker = Broker()
        broker.publish("tenant-b.orders.created", "synthetic-order-1")
        broker.publish("tenant-a.orders.created", "synthetic-order-2")
        broker.publish("tenant-a.orders.created", "synthetic-order-3")
        self.assertEqual(
            broker.topics(),
            ["tenant-a.orders.created", "tenant-b.orders.created"],
        )


if __name__ == "__main__":
    unittest.main()
