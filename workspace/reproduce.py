"""Reproduce the two broker security defects on the current code.

Exit code 1 means at least one defect still triggers. Exit code 0
means both the segment aware subscription check and the signed offset
commit behave as the task contract requires.
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from broker.acl import can_subscribe
from broker.offsets import OffsetStore


def main() -> int:
    """Probe both defects and print one evidence line per probe."""
    problems = 0

    archive_leak = can_subscribe(
        "tenant-a", "tenant-a.orders.*", "tenant-a.orders-archive.created"
    )
    print(f"archive_prefix_leak={archive_leak}")
    if archive_leak:
        problems += 1

    cross_tenant = can_subscribe(
        "tenant-a", "tenant-b.orders.*", "tenant-b.orders.created"
    )
    print(f"cross_tenant_subscription={cross_tenant}")
    if cross_tenant:
        problems += 1

    store = OffsetStore()
    store.register_group("orders-reader", "tenant-b", "synthetic-label-b")
    try:
        store.commit("orders-reader", "tenant-a", 900, signature=None)
        unsigned_accepted = store.get("orders-reader") == 900
    except PermissionError:
        unsigned_accepted = False
    print(f"unsigned_offset_commit_accepted={unsigned_accepted}")
    if unsigned_accepted:
        problems += 1

    print(f"defects_triggered={problems}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
