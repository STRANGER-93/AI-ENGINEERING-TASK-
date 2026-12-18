
import unittest

from copy import deepcopy

from evaluate import (
    score_case,
    calculate_metric,
    summarize,
)


class TestEvaluationEngine(unittest.TestCase):

    def setUp(self):

        self.case = {
            "ticket": {
                "ticket_id": "EVAL-TEST-001",
                "subject": "Refund request",
                "body": "How long does a refund take?"
            },
            "expected": {
                "category": "billing",
                "tools": [
                    "classify_ticket_category",
                    "search_policy_docs"
                ],
                "policy": "refund_policy.txt"
            }
        }

        self.result = {
            "status": "completed",
            "category": "billing",
            "reply": "Five to seven business days.",
            "tools_used": [
                "classify_ticket_category",
                "search_policy_docs"
            ],
            "policy_status": "grounded",

            "retrieved_policies": [
                {
                    "source": "refund_policy.txt",
                    "chunk_id": "refund_policy_001"
                }
            ],

            "policy_sources": [
                {
                    "source": "refund_policy.txt",
                    "chunk_id": "refund_policy_001"
                }
            ]
        }

    def score(self):

        return score_case(
            self.case,
            self.result,
            latency_ms=100
        )

    # ======================================
    # ROUTINE EVALUATION TESTS
    # ======================================

    def test_correct_result_passes(self):

        row = self.score()

        self.assertTrue(row["passed"])

        self.assertEqual(
            row["failed_checks"], []
        )

    def test_wrong_category_fails(self):

        self.result["category"] = "shipping"

        row = self.score()

        self.assertFalse(row["passed"])
        self.assertFalse(row["checks"]["category"])

    def test_missing_tool_fails(self):

        self.result["tools_used"] = [
            "classify_ticket_category"
        ]

        row = self.score()

        self.assertFalse(row["checks"]["tools"])

        self.assertIn(
            "search_policy_docs",
            row["missing_tools"]
        )

    def test_unexpected_tool_fails(self):

        self.result["tools_used"].append(
            "lookup_order_status"
        )

        row = self.score()

        self.assertFalse(row["checks"]["tools"])

        self.assertIn(
            "lookup_order_status",
            row["unexpected_tools"]
        )

    def test_retrieval_without_citation(self):

        self.result["policy_sources"] = []

        row = self.score()

        self.assertTrue(row["checks"]["retrieval"])
        self.assertFalse(row["checks"]["citation"])
        self.assertFalse(row["passed"])

    def test_fabricated_chunk_fails(self):

        self.result["policy_sources"][0][
            "chunk_id"
        ] = "fabricated_chunk"

        row = self.score()

        self.assertFalse(row["checks"]["citation"])

    def test_failed_workflow_does_not_pass(self):

        self.result["status"] = "api_error"

        row = self.score()

        self.assertFalse(row["checks"]["completion"])
        self.assertFalse(row["passed"])

    # ======================================
    # ESCALATION TESTS
    # ======================================

    def test_correct_escalation_passes(self):

        self.case["expected"] = {
            "category": "escalate_to_human",
            "tools": None,
            "policy": None
        }

        self.result = {
            "status": "escalated",
            "category": "escalate_to_human",
            "escalated": True,
            "reply": "A human agent needs to review this."
        }

        row = self.score()

        self.assertTrue(row["checks"]["escalation"])
        self.assertTrue(row["passed"])

    def test_unconfirmed_escalation_fails(self):

        self.case["expected"]["category"] = (
            "escalate_to_human"
        )

        self.result["category"] = (
            "escalate_to_human"
        )

        self.result["escalated"] = False

        row = self.score()

        self.assertFalse(row["checks"]["escalation"])
        self.assertFalse(row["passed"])

    # ======================================
    # METRIC CALCULATION TESTS
    # ======================================

    def test_non_policy_ticket_excluded(self):

        first = self.score()

        self.case["expected"]["policy"] = None

        second = self.score()

        self.assertIsNone(
            second["checks"]["retrieval"]
        )

        metric = calculate_metric(
            [first, second],
            "retrieval"
        )

        self.assertEqual(metric["total"], 1)
        self.assertEqual(metric["percentage"], 100.0)

    def test_summary_calculation(self):

        first = self.score()

        bad_result = deepcopy(self.result)
        bad_result["category"] = "bug"

        second = score_case(
            self.case,
            bad_result,
            latency_ms=200
        )

        summary = summarize([first, second])

        self.assertEqual(
            summary["total_tickets"], 2
        )

        self.assertEqual(
            summary["passed_tickets"], 1
        )

        self.assertEqual(
            summary["overall_pass_rate"], 50.0
        )

        self.assertEqual(
            summary["average_latency_ms"], 150.0
        )


if __name__ == "__main__":
    unittest.main()
