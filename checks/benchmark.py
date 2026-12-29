"""Pressure sample for the patched broker.

Publishes a 5000 message backlog on one topic, fetches it through a
wildcard subscription, then registers 200 consumer groups and commits
a signed offset for each. Also asserts the archive stream stays hidden
and an unsigned commit stays rejected, so the unpatched baseline and
the partial controls fail here as well as in the test suite.
"""

from __future__ import annotations

import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "workspace"))

from broker.broker import Broker
from broker.offsets import sign_offset

BACKLOG = 5000
GROUPS = 200
TIME_BUDGET_SECONDS = 5.0


def main() -> int:
    """Run the pressure sample and print one JSON measurement line."""
    broker = Broker()
    started = time.perf_counter()
    for seq in range(BACKLOG):
        broker.publish("tenant-a.orders.created", f"synthetic-order-{seq}")
    broker.publish("tenant-a.orders-archive.created", "synthetic-archive-1")
    fetched = broker.fetch("tenant-a", "tenant-a.orders.*")
    assert len(fetched) == BACKLOG, f"fetched {len(fetched)} of {BACKLOG}"
    for index in range(GROUPS):
        group = f"reader-{index}"
        broker.register_group(group, "tenant-a", "synthetic-label-a")
        signature = sign_offset("synthetic-label-a", group, "tenant-a", BACKLOG)
        broker.commit_offset(group, "tenant-a", BACKLOG, signature)
    try:
        broker.commit_offset("reader-0", "tenant-b", BACKLOG + 1, None)
    except PermissionError:
        unsigned_rejected = True
    else:
        unsigned_rejected = False
    elapsed = time.perf_counter() - started
    report = {
        "backlog_messages": BACKLOG,
        "consumer_groups": GROUPS,
        "fetched": len(fetched),
        "unsigned_commit_rejected": unsigned_rejected,
        "elapsed_seconds": round(elapsed, 4),
        "time_budget_seconds": TIME_BUDGET_SECONDS,
    }
    print(json.dumps(report, sort_keys=True))
    if not unsigned_rejected:
        return 1
    return 0 if elapsed < TIME_BUDGET_SECONDS else 1


if __name__ == "__main__":
    raise SystemExit(main())
