
import unittest
from tools import (
    lookup_order_status,
    classify_ticket_category,
    check_refund_eligibility,
    REFUND_DATA
)

from unittest.mock import patch
import types

print("\n========== RUNNING TESTS ========\n")
class TestOrderLookup(unittest.TestCase):

    # Test whether a known order returns correct information
    def test_existing_order(self):
        result = lookup_order_status("A123")

        self.assertEqual(result["order_id"], "A123")
        self.assertEqual(result["status"], "Shipped")
        self.assertEqual(result["customer"], "Saksham")

    # Test whether an unknown order returns "not found"
    def test_unknown_order(self):
        result = lookup_order_status("A999")

        self.assertEqual(result["order_id"], "A999")
        self.assertEqual(result["status"], "not found")

    # Test another known order from the fake database
    def test_another_existing_order(self):
        result = lookup_order_status("A124")

        self.assertEqual(result["order_id"], "A124")
        self.assertIn("status", result)
        self.assertIn("customer", result)

### checking ticket classification based on keywords
class TestTicketClassification(unittest.TestCase):

    def test_billing(self):
        result = classify_ticket_category(
            "I want a refund."
        )
        self.assertEqual(result, "billing")

    def test_shipping(self):
        result = classify_ticket_category(
            "Where is my package?"
        )
        self.assertEqual(result, "shipping")

    def test_bug(self):
        result = classify_ticket_category(
            "The application keeps crashing."
        )
        self.assertEqual(result, "bug")

    def test_other(self):
        result = classify_ticket_category(
            "What are your business hours?"
        )
        self.assertEqual(result, "other")

    def test_case_insensitivity(self):
        result = classify_ticket_category(
            "I WANT A REFUND."
        )
        self.assertEqual(result, "billing")

    def test_multiple_categories(self):
        result = classify_ticket_category(
            "My shipment is late and I want a refund."
        )
        self.assertEqual(result, "billing")

    def test_empty_text(self):
        result = classify_ticket_category("")
        self.assertEqual(result, "other")

    def test_invalid_input(self):
        with self.assertRaises(TypeError):
            classify_ticket_category(None)

### checking refund eligibility based on order status and additional rules
class TestRefundEligibility(unittest.TestCase):

    def test_shipped_order(self):
        result = check_refund_eligibility("A123")
        self.assertIs(result["eligible"], False)

    def test_processing_order(self):
        result = check_refund_eligibility("A124")
        self.assertIs(result["eligible"], True)

    def test_delivered_order(self):
        result = check_refund_eligibility("A125")
        self.assertIs(result["eligible"], True)

    def test_cancelled_order(self):
        result = check_refund_eligibility("A126")
        self.assertIs(result["eligible"], True)

    def test_unpaid_order(self):
        result = check_refund_eligibility("A127")
        self.assertIs(result["eligible"], False)

    def test_unknown_order(self):
        result = check_refund_eligibility("A999")
        self.assertIsNone(result["eligible"])

    def test_missing_order_id(self):
        result = check_refund_eligibility("")
        self.assertIsNone(result["eligible"])

    def test_order_id_normalization(self):
        result = check_refund_eligibility(" a125 ")
        self.assertIs(result["eligible"], True)

    def test_already_refunded(self):

        modified_order = {
            **REFUND_DATA["A125"],
            "already_refunded": True
        }

        with patch.dict(
            REFUND_DATA,
            {"A125": modified_order}
        ):
            result = check_refund_eligibility("A125")
            self.assertIs(result["eligible"], False)

    def test_refund_window_boundary(self):

        modified_order = {
            **REFUND_DATA["A125"],
            "days_since_delivery": 30
        }

        with patch.dict(
            REFUND_DATA,
            {"A125": modified_order}
        ):
            result = check_refund_eligibility("A125")
            self.assertIs(result["eligible"], True)

    def test_expired_refund_window(self):

        modified_order = {
            **REFUND_DATA["A125"],
            "days_since_delivery": 31
        }

        with patch.dict(
            REFUND_DATA,
            {"A125": modified_order}
        ):
            result = check_refund_eligibility("A125")
            self.assertIs(result["eligible"], False)

    def test_missing_delivery_information(self):

        modified_order = {
            **REFUND_DATA["A125"],
            "days_since_delivery": None
        }

        with patch.dict(
            REFUND_DATA,
            {"A125": modified_order}
        ):
            result = check_refund_eligibility("A125")
            self.assertIsNone(result["eligible"])

if __name__ == "__main__":
    unittest.main()
