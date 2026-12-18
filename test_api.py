
import unittest

from unittest.mock import patch
from fastapi.testclient import TestClient

from api import app
from rate_limiter import SlidingWindowRateLimiter

class TestTicketPilotAPI(unittest.TestCase):

    def setUp(self):

        self.client = TestClient(app)

        self.ticket = {
            "ticket_id": "W4-API-TEST",
            "subject": "Refund request",
            "body": "How long does a refund take?",
        }

        self.mock_result = {
            "ticket_id": "W4-API-TEST",
            "status": "completed",
            "category": "billing",
            "reply": "Five to seven business days.",
            "policy_status": "grounded",

            "policy_sources": [
                {
                    "source": "refund_policy.txt",
                    "chunk_id": "refund_policy_001",
                    "claim": "Five to seven business days.",
                    "evidence": "Five to seven business days.",
                }
            ],

            "tools_used": [
                "classify_ticket_category",
                "search_policy_docs",
            ],

            "retrieved_policies": [
                {
                    "source": "refund_policy.txt",
                    "chunk_id": "refund_policy_001",
                    "similarity": 0.91,
                }
            ],

            "tool_rounds": 1,
            "model_requests": 2,
            "tool_requests": 2,
            "tool_executions": 2,

            "latency_ms": 100.0,

            "error": None,
            "tool_history": [],
        }

    def tearDown(self):

        self.client.close()

    # ======================================
    # GENERAL ENDPOINT TESTS
    # ======================================

    def test_root_endpoint(self):

        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.json()["service"],
            "TicketPilot"
        )

    def test_health_endpoint(self):

        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.json()["status"],
            "healthy"
        )

    def test_swagger_documentation(self):

        response = self.client.get("/docs")

        self.assertEqual(response.status_code, 200)

    # ======================================
    # TRIAGE ENDPOINT TESTS
    # ======================================

    @patch("api.triage_ticket")
    def test_successful_triage(self, mock_triage):

        mock_triage.return_value = self.mock_result

        response = self.client.post(
            "/triage",
            json=self.ticket
        )

        self.assertEqual(response.status_code, 200)

        data = response.json()

        self.assertEqual(data["category"], "billing")

        self.assertEqual(data["status"], "completed")

        self.assertEqual(len(data["tools_used"]), 2)

        self.assertEqual(
            data["policy_sources"][0]["chunk_id"],
            "refund_policy_001"
        )

        mock_triage.assert_called_once_with({
            **self.ticket,
            "customer_email": None,
            "order_id": None,
        })

    @patch("api.triage_ticket")
    def test_internal_fields_not_exposed(
        self,
        mock_triage
    ):

        mock_triage.return_value = self.mock_result

        response = self.client.post(
            "/triage",
            json=self.ticket
        )

        self.assertEqual(response.status_code, 200)

        data = response.json()

        self.assertNotIn("tool_history", data)
        self.assertNotIn("error", data)

    # ======================================
    # INPUT VALIDATION TESTS
    # ======================================

    @patch("api.triage_ticket")
    def test_empty_subject(self, mock_triage):

        ticket = {
            **self.ticket,
            "subject": "",
        }

        response = self.client.post(
            "/triage",
            json=ticket
        )

        self.assertEqual(response.status_code, 422)

        mock_triage.assert_not_called()

    @patch("api.triage_ticket")
    def test_empty_body(self, mock_triage):

        ticket = {
            **self.ticket,
            "body": "",
        }

        response = self.client.post(
            "/triage",
            json=ticket
        )

        self.assertEqual(response.status_code, 422)

        mock_triage.assert_not_called()

    @patch("api.triage_ticket")
    def test_whitespace_body(self, mock_triage):

        ticket = {
            **self.ticket,
            "body": "   ",
        }

        response = self.client.post(
            "/triage",
            json=ticket
        )

        self.assertEqual(response.status_code, 422)

        mock_triage.assert_not_called()

    @patch("api.triage_ticket")
    def test_missing_required_fields(
        self,
        mock_triage
    ):

        response = self.client.post(
            "/triage",
            json={}
        )

        self.assertEqual(response.status_code, 422)

        mock_triage.assert_not_called()

    # ======================================
    # BASIC FAILURE TESTS
    # ======================================

    @patch("api.triage_ticket")
    def test_agent_failure(self, mock_triage):

        mock_triage.return_value = {
            "status": "failed",
            "error": "Simulated upstream failure"
        }

        response = self.client.post(
            "/triage",
            json=self.ticket
        )

        self.assertEqual(response.status_code, 502)

        self.assertNotIn(
            "Simulated upstream failure",
            response.text
        )

    @patch("api.triage_ticket")
    def test_unexpected_exception(
        self,
        mock_triage
    ):

        mock_triage.side_effect = RuntimeError(
            "Sensitive internal exception"
        )

        response = self.client.post(
            "/triage",
            json=self.ticket
        )

        self.assertEqual(response.status_code, 500)

        self.assertNotIn(
            "Sensitive internal exception",
            response.text
        )


if __name__ == "__main__":
    unittest.main()
