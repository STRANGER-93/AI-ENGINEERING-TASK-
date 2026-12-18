
import json
import unittest

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from api import app

from rate_limiter import SlidingWindowRateLimiter

from request_logging import write_request_log


# ==========================================
# RATE LIMITER TESTS
# ==========================================

class TestRateLimiter(unittest.TestCase):

    def test_window_expiration(self):

        current_time = [0.0]

        limiter = SlidingWindowRateLimiter(
            max_requests=2,
            window_seconds=60,
            clock=lambda: current_time[0]
        )

        self.assertIsNone(
            limiter.try_acquire()
        )

        self.assertIsNone(
            limiter.try_acquire()
        )

        self.assertEqual(
            limiter.try_acquire(), 60
        )

        current_time[0] = 59.1

        self.assertEqual(
            limiter.try_acquire(), 1
        )

        current_time[0] = 60.0

        self.assertIsNone(
            limiter.try_acquire()
        )


    def test_concurrent_request_admission(self):

        limiter = SlidingWindowRateLimiter(
            max_requests=5,
            window_seconds=60,
            clock=lambda: 0.0
        )

        with ThreadPoolExecutor(
            max_workers=10
        ) as executor:

            results = list(
                executor.map(
                    lambda _: limiter.try_acquire(),
                    range(30)
                )
            )

        accepted = sum(
            result is None
            for result in results
        )

        self.assertEqual(accepted, 5)


# ==========================================
# STRUCTURED LOGGING TESTS
# ==========================================

class TestRequestLogging(unittest.TestCase):

    def test_jsonl_logging_and_privacy(self):

        with TemporaryDirectory() as directory:

            path = (
                Path(directory) / "triage.jsonl"
            )

            result = {
                "status": "completed",
                "category": "billing",
                "reply": "PRIVATE_CUSTOMER_REPLY",
                "customer_email": "private@example.com",
                "tools_used": [
                    "classify_ticket_category",
                    "search_policy_docs"
                ],
            }

            for _ in range(2):

                success = write_request_log(
                    ticket_id="LOG-001",
                    result=result,
                    http_status=200,
                    latency_ms=120,
                    log_path=path
                )

                self.assertTrue(success)

            contents = path.read_text(
                encoding="utf-8"
            )

            records = [
                json.loads(line)
                for line in contents.splitlines()
            ]

            self.assertEqual(
                len(records), 2
            )

            self.assertEqual(
                records[0]["ticket_id"],
                "LOG-001"
            )

            self.assertEqual(
                records[0]["category"],
                "billing"
            )

            self.assertNotIn(
                "PRIVATE_CUSTOMER_REPLY",
                contents
            )

            self.assertNotIn(
                "private@example.com",
                contents
            )


    def test_citation_failure_diagnostics(self):

        with TemporaryDirectory() as directory:

            path = (
                Path(directory) / "triage.jsonl"
            )

            result = {
                "status": "escalated",
                "category": "escalate_to_human",
                "escalated": True,
                "original_status": (
                    "invalid_final_response"
                ),
                "original_error": (
                    "Cited evidence was not found "
                    "in payment_policy_001."
                ),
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

            write_request_log(
                ticket_id="LOG-002",
                result=result,
                http_status=200,
                latency_ms=200,
                log_path=path
            )

            record = json.loads(
                path.read_text(encoding="utf-8")
            )

            self.assertEqual(
                record["failure_type"],
                "citation_evidence_mismatch"
            )

            self.assertTrue(
                record["escalated"]
            )

            self.assertIn(
                "search_policy_docs",
                record["tools_called"]
            )

            self.assertNotIn(
                "original_error",
                record
            )


    def test_logging_failure_is_safe(self):

        with TemporaryDirectory() as directory:

            invalid_parent = (
                Path(directory) / "existing_file"
            )

            invalid_parent.write_text(
                "test",
                encoding="utf-8"
            )

            with self.assertLogs(
                "ticketpilot.request_log",
                level="WARNING"
            ):

                success = write_request_log(
                    ticket_id="LOG-003",
                    result={},
                    http_status=500,
                    latency_ms=10,
                    log_path=(
                        invalid_parent / "triage.jsonl"
                    )
                )

            self.assertFalse(success)


# ==========================================
# API INTEGRATION TESTS
# ==========================================

class TestObservabilityAPI(unittest.TestCase):

    def setUp(self):

        limiter_patch = patch(
            "api.triage_rate_limiter",
            SlidingWindowRateLimiter(
                max_requests=2,
                window_seconds=60,
                clock=lambda: 0.0
            )
        )

        limiter_patch.start()

        self.addCleanup(
            limiter_patch.stop
        )

        log_patch = patch(
            "api.write_request_log"
        )

        self.mock_log = log_patch.start()

        self.addCleanup(
            log_patch.stop
        )

        self.client = TestClient(app)

        self.addCleanup(
            self.client.close
        )

        self.ticket = {
            "ticket_id": "OBS-001",
            "subject": "General feedback",
            "body": "Thank you for your assistance."
        }

        self.mock_result = {
            "ticket_id": "OBS-001",
            "status": "completed",
            "category": "other",
            "reply": "Thank you for your feedback.",
            "policy_status": "not_needed",
            "policy_sources": [],
            "retrieved_policies": [],
            "tools_used": [
                "classify_ticket_category"
            ],
            "tool_rounds": 1,
            "model_requests": 2,
            "tool_requests": 1,
            "tool_executions": 1,
            "latency_ms": 100.0,
        }


    @patch("api.triage_ticket")
    def test_rate_limit_returns_429(
        self,
        mock_triage
    ):

        mock_triage.return_value = (
            self.mock_result
        )

        for _ in range(2):

            response = self.client.post(
                "/triage",
                json=self.ticket
            )

            self.assertEqual(
                response.status_code, 200
            )

        response = self.client.post(
            "/triage",
            json=self.ticket
        )

        self.assertEqual(
            response.status_code, 429
        )

        self.assertEqual(
            response.headers["Retry-After"],
            "60"
        )

        self.assertEqual(
            response.json()["error"]["code"],
            "RATE_LIMIT_EXCEEDED"
        )

        self.assertEqual(
            mock_triage.call_count, 2
        )


    @patch("api.triage_ticket")
    def test_successful_request_is_logged(
        self,
        mock_triage
    ):

        mock_triage.return_value = (
            self.mock_result
        )

        response = self.client.post(
            "/triage",
            json=self.ticket
        )

        self.assertEqual(
            response.status_code, 200
        )

        event = self.mock_log.call_args.kwargs

        self.assertEqual(
            event["ticket_id"],
            "OBS-001"
        )

        self.assertEqual(
            event["http_status"], 200
        )


    @patch("api.triage_ticket")
    def test_upstream_failure_is_logged(
        self,
        mock_triage
    ):

        mock_triage.return_value = {
            "status": "api_error",
            "error": "Gemini API error: 503"
        }

        response = self.client.post(
            "/triage",
            json=self.ticket
        )

        self.assertEqual(
            response.status_code, 503
        )

        event = self.mock_log.call_args.kwargs

        self.assertEqual(
            event["error_code"],
            "UPSTREAM_UNAVAILABLE"
        )


    @patch("api.triage_ticket")
    def test_invalid_request_is_logged(
        self,
        mock_triage
    ):

        response = self.client.post(
            "/triage",
            json={
                **self.ticket,
                "body": ""
            }
        )

        self.assertEqual(
            response.status_code, 422
        )

        mock_triage.assert_not_called()

        event = self.mock_log.call_args.kwargs

        self.assertIsNone(
            event["ticket_id"]
        )

        self.assertEqual(
            event["http_status"], 422
        )


if __name__ == "__main__":
    unittest.main()
