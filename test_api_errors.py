
import unittest
import httpx

from unittest.mock import Mock, patch
from fastapi.testclient import TestClient

from api import app
from rate_limiter import SlidingWindowRateLimiter



class TestAPIErrorHandling(unittest.TestCase):

    def setUp(self):
        limiter_patch = patch(
            "api.triage_rate_limiter",
            new=SlidingWindowRateLimiter(
                max_requests=100,
                window_seconds=60
            )
        )

        limiter_patch.start()

        self.addCleanup(limiter_patch.stop)

        self.client = TestClient(app)

        self.ticket = {
            "ticket_id": "W4-ERROR-TEST",
            "subject": "Refund request",
            "body": "How long does a refund take?"
        }

    def tearDown(self):

        self.client.close()

    def assert_error(
        self,
        response,
        expected_status,
        expected_code
    ):

        self.assertEqual(
            response.status_code,
            expected_status
        )

        data = response.json()

        self.assertEqual(
            data["status"],
            "error"
        )

        self.assertEqual(
            data["error"]["code"],
            expected_code
        )

    # ======================================
    # INPUT VALIDATION TESTS
    # ======================================

    @patch("api.triage_ticket")
    def test_subject_too_long(self, mock_triage):

        ticket = {
            **self.ticket,
            "subject": "A" * 201
        }

        response = self.client.post(
            "/triage",
            json=ticket
        )

        self.assert_error(
            response, 422, "VALIDATION_ERROR"
        )

        mock_triage.assert_not_called()

    @patch("api.triage_ticket")
    def test_body_too_long(self, mock_triage):

        ticket = {
            **self.ticket,
            "body": "A" * 5001
        }

        response = self.client.post(
            "/triage",
            json=ticket
        )

        self.assert_error(
            response, 422, "VALIDATION_ERROR"
        )

        mock_triage.assert_not_called()

    @patch("api.triage_ticket")
    def test_incorrect_data_type(self, mock_triage):

        ticket = {
            **self.ticket,
            "body": 12345
        }

        response = self.client.post(
            "/triage",
            json=ticket
        )

        self.assert_error(
            response, 422, "VALIDATION_ERROR"
        )

        mock_triage.assert_not_called()

    @patch("api.triage_ticket")
    def test_unexpected_field(self, mock_triage):

        ticket = {
            **self.ticket,
            "admin": True
        }

        response = self.client.post(
            "/triage",
            json=ticket
        )

        self.assert_error(
            response, 422, "VALIDATION_ERROR"
        )

        mock_triage.assert_not_called()

    @patch("api.triage_ticket")
    def test_malformed_json(self, mock_triage):

        response = self.client.post(
            "/triage",
            content='{"ticket_id":',
            headers={
                "Content-Type": "application/json"
            }
        )

        self.assert_error(
            response, 422, "VALIDATION_ERROR"
        )

        mock_triage.assert_not_called()

    @patch("api.triage_ticket")
    def test_validation_does_not_expose_input(
        self,
        mock_triage
    ):

        sensitive_value = "PRIVATE_TEST_VALUE"

        ticket = {
            **self.ticket,
            "unexpected_field": sensitive_value
        }

        response = self.client.post(
            "/triage",
            json=ticket
        )

        self.assert_error(
            response, 422, "VALIDATION_ERROR"
        )

        self.assertNotIn(
            sensitive_value,
            response.text
        )

        mock_triage.assert_not_called()

    # ======================================
    # UPSTREAM API FAILURE TESTS
    # ======================================

    @patch("api.triage_ticket")
    def test_raised_timeout(self, mock_triage):

        mock_triage.side_effect = httpx.ReadTimeout(
            "Sensitive upstream timeout details"
        )

        response = self.client.post(
            "/triage",
            json=self.ticket
        )

        self.assert_error(
            response, 504, "UPSTREAM_TIMEOUT"
        )

        self.assertNotIn(
            "Sensitive upstream",
            response.text
        )

    @patch("api.triage_ticket")
    def test_returned_timeout(self, mock_triage):

        mock_triage.return_value = {
            "status": "api_error",
            "error": "upstream_timeout",
            "tool_history": []
        }

        response = self.client.post(
            "/triage",
            json=self.ticket
        )

        self.assert_error(
            response, 504, "UPSTREAM_TIMEOUT"
        )

    @patch("api.triage_ticket")
    def test_upstream_rate_limit(self, mock_triage):

        mock_triage.return_value = {
            "status": "api_error",
            "error": "Gemini API error: 429",
            "tool_history": []
        }

        response = self.client.post(
            "/triage",
            json=self.ticket
        )

        self.assert_error(
            response, 503, "UPSTREAM_UNAVAILABLE"
        )

    @patch("api.triage_ticket")
    def test_upstream_unavailable(self, mock_triage):

        mock_triage.return_value = {
            "status": "api_error",
            "error": "Gemini API error: 503",
            "tool_history": []
        }

        response = self.client.post(
            "/triage",
            json=self.ticket
        )

        self.assert_error(
            response, 503, "UPSTREAM_UNAVAILABLE"
        )

    # ======================================
    # TOOL AND INTERNAL FAILURE TESTS
    # ======================================

    @patch("api.triage_ticket")
    def test_tool_failure(self, mock_triage):

        mock_triage.return_value = {
            "status": "incomplete_workflow",
            "error": "Required tool failed.",
            "tool_history": [
                {
                    "tool": "search_policy_docs",
                    "status": "error",
                    "result": {
                        "error": "Private tool details"
                    }
                }
            ]
        }

        response = self.client.post(
            "/triage",
            json=self.ticket
        )

        self.assert_error(
            response, 502, "TOOL_FAILURE"
        )

        self.assertNotIn(
            "Private tool details",
            response.text
        )

    @patch("api.triage_ticket")
    def test_internal_error_is_sanitized(
        self,
        mock_triage
    ):

        mock_triage.side_effect = RuntimeError(
            "SECRET_INTERNAL_ERROR"
        )

        response = self.client.post(
            "/triage",
            json=self.ticket
        )

        self.assert_error(
            response, 500, "INTERNAL_ERROR"
        )

        self.assertNotIn(
            "SECRET_INTERNAL_ERROR",
            response.text
        )

    # ======================================
    # REAL AGENT PATH WITH MOCKED NETWORK
    # ======================================

    @patch("main.generate_with_retry")
    @patch("agent_service.create_client")
    def test_timeout_through_real_agent(
        self,
        mock_create_client,
        mock_generate
    ):

        gemini_client = Mock()

        mock_create_client.return_value = (
            gemini_client
        )

        mock_generate.side_effect = (
            httpx.ReadTimeout(
                "Simulated Gemini timeout"
            )
        )

        response = self.client.post(
            "/triage",
            json=self.ticket
        )

        self.assert_error(
            response, 504, "UPSTREAM_TIMEOUT"
        )

        mock_generate.assert_called_once()

        gemini_client.close.assert_called_once()


if __name__ == "__main__":

    unittest.main()
