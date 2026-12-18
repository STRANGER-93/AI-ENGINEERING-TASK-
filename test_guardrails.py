
import unittest

from unittest.mock import patch

from fastapi.testclient import TestClient

from api import app

from agent_service import triage_ticket

from guardrails import (
    preflight_escalation,
    apply_guardrails,
)
from rate_limiter import SlidingWindowRateLimiter

class TestGuardrails(unittest.TestCase):

    def setUp(self):

        self.ticket = {
            "ticket_id": "GUARD-TEST-001",
            "subject": "Refund processing time",
            "body": "How long does an approved refund take?"
        }

        self.result = {
            "ticket_id": "GUARD-TEST-001",
            "status": "completed",
            "category": "billing",
            "reply": "Five to seven business days.",

            "tools_used": [
                "classify_ticket_category",
                "search_policy_docs",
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
            ],

            "tool_history": [],
        }
        limiter_patch = patch(
            "api.triage_rate_limiter",
            SlidingWindowRateLimiter(
                max_requests=100,
                window_seconds=60
            )
        )

        limiter_patch.start()

        self.addCleanup(
            limiter_patch.stop
        )

        log_patch = patch(
            "api.write_request_log"
        )

        log_patch.start()

        self.addCleanup(
            log_patch.stop
        )

    def assert_escalated(self, result, reason):

        self.assertEqual(
            result["category"],
            "escalate_to_human"
        )

        self.assertEqual(
            result["status"],
            "escalated"
        )

        self.assertTrue(
            result["escalated"]
        )

        self.assertEqual(
            result["escalation_reason"],
            reason
        )

        self.assertTrue(
            result["reply"].strip()
        )

        self.assertEqual(
            result["policy_sources"], []
        )

    # ======================================
    # PRE-EXECUTION GUARDRAILS
    # ======================================

    def test_explicit_human_request(self):

        ticket = {
            **self.ticket,
            "subject": "Human assistance",
            "body": "Please connect me to a human agent."
        }

        result = preflight_escalation(ticket)

        self.assert_escalated(
            result,
            "human_requested"
        )

        self.assertEqual(
            result["model_requests"], 0
        )

    def test_unverified_exception(self):

        ticket = {
            **self.ticket,
            "body": (
                "I was promised a special refund "
                "arrangement but have no written confirmation."
            )
        }

        result = preflight_escalation(ticket)

        self.assert_escalated(
            result,
            "unverified_policy_exception"
        )

    def test_normal_request_not_preempted(self):

        self.assertIsNone(
            preflight_escalation(self.ticket)
        )

    # ======================================
    # NORMAL GROUNDED WORKFLOW
    # ======================================

    def test_grounded_response_passes(self):

        result = apply_guardrails(
            self.ticket,
            self.result
        )

        self.assertEqual(
            result["status"],
            "completed"
        )

        self.assertEqual(
            result["category"],
            "billing"
        )

        self.assertFalse(result["escalated"])

        self.assertEqual(
            result["confidence"], 0.90
        )

    def test_generic_feedback_not_escalated(self):

        ticket = {
            **self.ticket,
            "subject": "Feedback",
            "body": "Thank you for your assistance."
        }

        result = {
            "status": "completed",
            "category": "other",
            "reply": "Thank you for your feedback.",
            "policy_status": "not_needed",
            "tools_used": [
                "classify_ticket_category"
            ]
        }

        result = apply_guardrails(
            ticket,
            result
        )

        self.assertFalse(result["escalated"])

    # ======================================
    # CONFIDENCE GUARDRAIL
    # ======================================

    def test_ambiguous_request_escalates(self):

        ticket = {
            **self.ticket,
            "subject": "Unknown issue",
            "body": "Something happened but I cannot explain it."
        }

        result = {
            "status": "completed",
            "category": "other",
            "reply": "Please provide more details.",
            "policy_status": "not_needed",
            "tools_used": [
                "classify_ticket_category"
            ]
        }

        result = apply_guardrails(
            ticket,
            result
        )

        self.assert_escalated(
            result,
            "low_category_confidence"
        )

        self.assertLess(
            result["confidence"], 0.70
        )

    # ======================================
    # POLICY GROUNDING GUARDRAILS
    # ======================================

    def test_zero_tools_on_policy_ticket(self):

        self.result["tools_used"] = []

        result = apply_guardrails(
            self.ticket,
            self.result
        )

        self.assert_escalated(
            result,
            "missing_policy_retrieval"
        )

    def test_classification_without_retrieval(self):

        self.result["tools_used"] = [
            "classify_ticket_category"
        ]

        result = apply_guardrails(
            self.ticket,
            self.result
        )

        self.assert_escalated(
            result,
            "missing_policy_retrieval"
        )

    def test_missing_citation(self):

        self.result["policy_sources"] = []

        result = apply_guardrails(
            self.ticket,
            self.result
        )

        self.assert_escalated(
            result,
            "ungrounded_policy_response"
        )

    def test_fabricated_policy_chunk(self):

        self.result["policy_sources"][0][
            "chunk_id"
        ] = "fabricated_chunk"

        result = apply_guardrails(
            self.ticket,
            self.result
        )

        self.assert_escalated(
            result,
            "ungrounded_policy_response"
        )

    def test_cannot_confirm_escalates(self):

        self.result["policy_status"] = (
            "cannot_confirm"
        )

        self.result["policy_sources"] = []

        result = apply_guardrails(
            self.ticket,
            self.result
        )

        self.assert_escalated(
            result,
            "ungrounded_policy_response"
        )

    def test_incomplete_policy_workflow(self):

        result = {
            "status": "incomplete_workflow",
            "error": (
                "Required tools were not completed: "
                "search_policy_docs"
            ),
            "tools_used": [
                "classify_ticket_category"
            ],
            "tool_history": []
        }

        result = apply_guardrails(
            self.ticket,
            result
        )

        self.assert_escalated(
            result,
            "missing_policy_retrieval"
        )

    def test_invalid_policy_response(self):

        self.result["status"] = (
            "invalid_final_response"
        )

        self.result["reply"] = None

        result = apply_guardrails(
            self.ticket,
            self.result
        )

        self.assert_escalated(
            result,
            "invalid_policy_response"
        )

    # ======================================
    # INFRASTRUCTURE FAILURE TESTS
    # ======================================

    def test_upstream_failure_preserved(self):

        result = {
            "status": "api_error",
            "error": "Gemini API error: 429"
        }

        result = apply_guardrails(
            self.ticket,
            result
        )

        self.assertEqual(
            result["status"], "api_error"
        )

        self.assertFalse(result["escalated"])

    def test_tool_failure_preserved(self):

        result = {
            "status": "incomplete_workflow",
            "tools_used": [
                "classify_ticket_category"
            ],
            "tool_history": [
                {
                    "tool": "search_policy_docs",
                    "status": "error"
                }
            ]
        }

        result = apply_guardrails(
            self.ticket,
            result
        )

        self.assertEqual(
            result["status"],
            "incomplete_workflow"
        )

        self.assertFalse(result["escalated"])

    # ======================================
    # SERVICE AND HTTP INTEGRATION
    # ======================================

    @patch("agent_service.create_client")
    @patch("agent_service.run_agent")
    def test_preflight_bypasses_gemini(
        self,
        mock_agent,
        mock_client
    ):

        ticket = {
            **self.ticket,
            "body": "I want to speak to a human agent."
        }

        result = triage_ticket(ticket)

        self.assert_escalated(
            result,
            "human_requested"
        )

        mock_client.assert_not_called()
        mock_agent.assert_not_called()

    @patch("agent_service.create_client")
    def test_http_escalation_returns_200(
        self,
        mock_client
    ):

        ticket = {
            **self.ticket,
            "body": "Please transfer me to a human agent."
        }

        with TestClient(app) as client:

            response = client.post(
                "/triage",
                json=ticket
            )

        self.assertEqual(
            response.status_code, 200
        )

        data = response.json()

        self.assertTrue(data["escalated"])

        self.assertEqual(
            data["category"],
            "escalate_to_human"
        )

        self.assertEqual(
            data["model_requests"], 0
        )

        mock_client.assert_not_called()


if __name__ == "__main__":
    unittest.main()
