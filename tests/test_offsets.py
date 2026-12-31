"""Grading tests for signed consumer group offset commits."""

from __future__ import annotations

import unittest

try:
    from tests import helpers  # noqa: F401
except ImportError:
    import helpers  # noqa: F401
from broker.offsets import OffsetStore, sign_offset

SECRET_A = "synthetic-label-a"
SECRET_B = "synthetic-label-b"


def signed(group: str, tenant: str, offset: int, secret: str = SECRET_A) -> str:
    """Return a valid signature for one commit under the task contract."""
    return sign_offset(secret, group, tenant, offset)


class OffsetTests(unittest.TestCase):
    """Cursor advance rules for signed, unsigned and foreign commits."""

    def setUp(self) -> None:
        self.store = OffsetStore()
        self.store.register_group("orders-reader", "tenant-a", SECRET_A)
        self.store.register_group("billing-reader", "tenant-b", SECRET_B)

    def test_signed_commit_advances(self) -> None:
        result = self.store.commit(
            "orders-reader", "tenant-a", 42, signed("orders-reader", "tenant-a", 42)
        )
        self.assertEqual(result, 42)
        self.assertEqual(self.store.get("orders-reader"), 42)

    def test_unsigned_commit_rejected(self) -> None:
        with self.assertRaises(PermissionError):
            self.store.commit("orders-reader", "tenant-a", 900, signature=None)
        self.assertEqual(self.store.get("orders-reader"), 0)

    def test_wrong_signature_rejected(self) -> None:
        forged = signed("orders-reader", "tenant-a", 900, secret="guessed-label")
        with self.assertRaises(PermissionError):
            self.store.commit("orders-reader", "tenant-a", 900, forged)
        self.assertEqual(self.store.get("orders-reader"), 0)

    def test_cross_tenant_commit_rejected(self) -> None:
        foreign = sign_offset(SECRET_B, "orders-reader", "tenant-b", 900)
        with self.assertRaises(PermissionError):
            self.store.commit("orders-reader", "tenant-b", 900, foreign)
        self.assertEqual(self.store.get("orders-reader"), 0)

    def test_signature_binds_offset_value(self) -> None:
        replayed = signed("orders-reader", "tenant-a", 10)
        with self.assertRaises(PermissionError):
            self.store.commit("orders-reader", "tenant-a", 900, replayed)
        self.assertEqual(self.store.get("orders-reader"), 0)

    def test_backward_commit_rejected(self) -> None:
        self.store.commit(
            "orders-reader", "tenant-a", 50, signed("orders-reader", "tenant-a", 50)
        )
        with self.assertRaises(ValueError):
            self.store.commit(
                "orders-reader", "tenant-a", 49, signed("orders-reader", "tenant-a", 49)
            )
        self.assertEqual(self.store.get("orders-reader"), 50)

    def test_idempotent_equal_commit(self) -> None:
        self.store.commit(
            "orders-reader", "tenant-a", 7, signed("orders-reader", "tenant-a", 7)
        )
        again = self.store.commit(
            "orders-reader", "tenant-a", 7, signed("orders-reader", "tenant-a", 7)
        )
        self.assertEqual(again, 7)

    def test_unknown_group_raises(self) -> None:
        with self.assertRaises(KeyError):
            self.store.commit("ghost-group", "tenant-a", 1, signed("ghost-group", "tenant-a", 1))
        with self.assertRaises(KeyError):
            self.store.get("ghost-group")

    def test_non_integer_offset_rejected(self) -> None:
        for bad in (True, 3.5, "12", None):
            with self.assertRaises(ValueError):
                self.store.commit(
                    "orders-reader",
                    "tenant-a",
                    bad,  # type: ignore[arg-type]
                    signed("orders-reader", "tenant-a", bad),  # type: ignore[arg-type]
                )
        self.assertEqual(self.store.get("orders-reader"), 0)

    def test_rejected_attempts_audited(self) -> None:
        with self.assertRaises(PermissionError):
            self.store.commit("orders-reader", "tenant-b", 900, signature=None)
        self.store.commit(
            "orders-reader", "tenant-a", 5, signed("orders-reader", "tenant-a", 5)
        )
        accepted = [entry["accepted"] for entry in self.store.audit]
        self.assertEqual(accepted, [False, True])

    def test_groups_are_independent(self) -> None:
        self.store.commit(
            "orders-reader", "tenant-a", 30, signed("orders-reader", "tenant-a", 30)
        )
        self.store.commit(
            "billing-reader",
            "tenant-b",
            12,
            sign_offset(SECRET_B, "billing-reader", "tenant-b", 12),
        )
        self.assertEqual(
            self.store.snapshot(), {"billing-reader": 12, "orders-reader": 30}
        )


if __name__ == "__main__":
    unittest.main()
