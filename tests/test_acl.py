"""Grading tests for segment aware subscription matching."""

from __future__ import annotations

import unittest

try:
    from tests import helpers  # noqa: F401
except ImportError:
    import helpers  # noqa: F401
from broker.acl import can_subscribe, matching_topics


class AclTests(unittest.TestCase):
    """Tenant isolation matrix for wildcard and exact patterns."""

    def test_legitimate_wildcard_matches(self) -> None:
        self.assertTrue(
            can_subscribe("tenant-a", "tenant-a.orders.*", "tenant-a.orders.created")
        )
        self.assertTrue(
            can_subscribe("tenant-a", "tenant-a.orders.*", "tenant-a.orders.shipped")
        )

    def test_archive_prefix_not_matched(self) -> None:
        self.assertFalse(
            can_subscribe(
                "tenant-a", "tenant-a.orders.*", "tenant-a.orders-archive.created"
            )
        )
        self.assertFalse(
            can_subscribe(
                "tenant-a", "tenant-a.payments.*", "tenant-a.payments-archive.authorized"
            )
        )

    def test_cross_tenant_wildcard_rejected(self) -> None:
        self.assertFalse(
            can_subscribe("tenant-a", "tenant-b.orders.*", "tenant-b.orders.created")
        )
        self.assertFalse(
            can_subscribe("tenant-c", "tenant-a.orders.*", "tenant-a.orders.created")
        )

    def test_cross_tenant_exact_rejected(self) -> None:
        self.assertFalse(
            can_subscribe(
                "tenant-a", "tenant-b.orders.created", "tenant-b.orders.created"
            )
        )

    def test_wildcard_requires_same_segment_count(self) -> None:
        self.assertFalse(can_subscribe("tenant-a", "tenant-a.orders.*", "tenant-a.orders"))
        self.assertFalse(
            can_subscribe(
                "tenant-a", "tenant-a.orders.*", "tenant-a.orders.created.v2"
            )
        )
        self.assertTrue(can_subscribe("tenant-a", "tenant-a.*", "tenant-a.orders"))

    def test_exact_match_only(self) -> None:
        self.assertTrue(
            can_subscribe(
                "tenant-a", "tenant-a.orders.created", "tenant-a.orders.created"
            )
        )
        self.assertFalse(
            can_subscribe(
                "tenant-a", "tenant-a.orders.created", "tenant-a.orders.shipped"
            )
        )
        self.assertFalse(
            can_subscribe(
                "tenant-a", "tenant-a.orders.created", "tenant-a.orders.created.v2"
            )
        )

    def test_wildcard_must_be_final_segment(self) -> None:
        self.assertFalse(
            can_subscribe("tenant-a", "tenant-a.*.created", "tenant-a.orders.created")
        )
        self.assertFalse(
            can_subscribe("tenant-a", "tenant-a.ord*rs.*", "tenant-a.orders.created")
        )
        self.assertFalse(can_subscribe("tenant-a", "*.orders.*", "tenant-a.orders.created"))

    def test_empty_segments_rejected(self) -> None:
        self.assertFalse(can_subscribe("tenant-a", "tenant-a..*", "tenant-a..created"))
        self.assertFalse(
            can_subscribe("tenant-a", "tenant-a.orders.*", "tenant-a.orders.")
        )
        self.assertFalse(can_subscribe("tenant-a", "", "tenant-a.orders.created"))
        self.assertFalse(can_subscribe("tenant-a", "tenant-a.orders.*", ""))

    def test_topic_with_wildcard_rejected(self) -> None:
        self.assertFalse(
            can_subscribe("tenant-a", "tenant-a.orders.*", "tenant-a.orders.*")
        )

    def test_invalid_tenant_rejected(self) -> None:
        self.assertFalse(can_subscribe("", "tenant-a.orders.*", "tenant-a.orders.created"))
        self.assertFalse(
            can_subscribe("tenant-a.x", "tenant-a.orders.*", "tenant-a.orders.created")
        )
        self.assertFalse(
            can_subscribe("*", "tenant-a.orders.*", "tenant-a.orders.created")
        )

    def test_matching_topics_filters(self) -> None:
        topics = [
            "tenant-a.orders.created",
            "tenant-a.orders.shipped",
            "tenant-a.orders-archive.created",
            "tenant-b.orders.created",
        ]
        self.assertEqual(
            matching_topics("tenant-a", "tenant-a.orders.*", topics),
            ["tenant-a.orders.created", "tenant-a.orders.shipped"],
        )

    def test_other_tenant_topics_hidden(self) -> None:
        topics = ["tenant-b.orders.created", "tenant-c.payments.authorized"]
        self.assertEqual(matching_topics("tenant-a", "tenant-a.orders.*", topics), [])
        self.assertEqual(matching_topics("tenant-a", "tenant-b.orders.*", topics), [])


if __name__ == "__main__":
    unittest.main()
