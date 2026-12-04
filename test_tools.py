
import unittest
from tools import lookup_order_status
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


if __name__ == "__main__":
    unittest.main()
