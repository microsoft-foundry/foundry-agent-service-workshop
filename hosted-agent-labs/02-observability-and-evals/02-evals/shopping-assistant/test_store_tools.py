import unittest

from store_tools import create_return


class ReturnPreviewTests(unittest.TestCase):
    def test_eligible_return_is_explicitly_an_unsaved_preview(self):
        result = create_return.invoke(
            {
                "order_id": "ORD-1001",
                "reason": "Too small for my laptop",
                "unused_with_tags": True,
            }
        )

        self.assertEqual(result["status"], "prepared")
        self.assertFalse(result["request_saved"])
        self.assertEqual(result["refund_status"], "not_issued")
        self.assertEqual(result["order_id"], "ORD-1001")

    def test_invalid_or_ineligible_returns_do_not_produce_a_preview(self):
        for order_id, reason, unused, status in (
            ("ORD-9999", "Too small", True, "not_found"),
            ("ORD-1001", " ", True, "invalid_request"),
            ("ORD-1002", "Too small", True, "not_eligible"),
            ("ORD-1001", "Too small", False, "not_eligible"),
        ):
            with self.subTest(order_id=order_id, reason=reason, unused=unused):
                result = create_return.invoke(
                    {
                        "order_id": order_id,
                        "reason": reason,
                        "unused_with_tags": unused,
                    }
                )
                self.assertEqual(result["status"], status)
                self.assertNotIn("return_id", result)


if __name__ == "__main__":
    unittest.main()
