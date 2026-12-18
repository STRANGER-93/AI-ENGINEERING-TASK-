
import unittest

from unittest.mock import Mock, patch

from agent_service import (
    normalize_ticket,
    extract_tools_used,
    extract_retrieved_policies,
    normalize_result,
    triage_ticket,
)


class TestAgentService(unittest.TestCase):

    def setUp(self):

        self.ticket = {
            "ticket_id": "W4-TEST-001",
            "subject": "Refund request",
            "body": "I would like a refund.",
        }

        self.tool_history = [
            {
                "tool": "classify_ticket_category",
                "status": "success",
                "result": {
                    "category": "billing"
                },
            },
            {
                "tool": "search_policy_docs",
                "status": "success",
                "result": {
                    "results": [
                        {
                            "source": "refund_policy.txt",
                            "chunk_id": "refund_policy_001",
                            "text": "Refund policy content.",
                            "similarity": 0.91,
                        }
                    ]
                },
            },
        ]

        self.agent_result = {
            "ticket_id": "W4-TEST-001",
            "status": "completed",
            "category": "billing",
            "reply": "Refund policy content.",
            "error": None,
            "policy_status": "grounded",
            "policy_sources": [
            {
                "source": "refund_policy.txt",
                "chunk_id": "refund_policy_001",
                "claim": "Refund policy content.",
                "evidence": "Refund policy content.",
            }],
            "tool_history": self.tool_history,
        }

    # ======================================
    # TICKET NORMALIZATION TESTS
    # ======================================

    def test_normalize_valid_ticket(self):

        result = normalize_ticket(self.ticket)

        self.assertEqual(
            result["ticket_id"],
            "W4-TEST-001"
        )

        self.assertIsNone(result["order_id"])
        self.assertIsNone(result["customer_email"])

    def test_empty_subject_rejected(self):

        ticket = {
            **self.ticket,
            "subject": "",
        }

        with self.assertRaises(ValueError):
            normalize_ticket(ticket)

    def test_whitespace_body_rejected(self):

        ticket = {
            **self.ticket,
            "body": "   ",
        }

        with self.assertRaises(ValueError):
            normalize_ticket(ticket)

    def test_missing_ticket_id_rejected(self):

        ticket = self.ticket.copy()
        del ticket["ticket_id"]

        with self.assertRaises(ValueError):
            normalize_ticket(ticket)

    def test_order_id_normalized(self):

        ticket = {
            **self.ticket,
            "order_id": " a125 ",
        }

        result = normalize_ticket(ticket)

        self.assertEqual(
            result["order_id"],
            "A125"
        )

    # ======================================
    # TOOL TRACE TESTS
    # ======================================

    def test_extract_tools_used(self):

        result = extract_tools_used(
            self.tool_history
        )

        self.assertEqual(
            result,
            [
                "classify_ticket_category",
                "search_policy_docs",
            ]
        )

    def test_failed_tools_not_counted(self):

        history = [
            {
                "tool": "lookup_order_status",
                "status": "error",
            }
        ]

        self.assertEqual(
            extract_tools_used(history),
            []
        )

    def test_duplicate_tools_not_counted_twice(self):

        history = [
            {
                "tool": "search_policy_docs",
                "status": "success",
            },
            {
                "tool": "search_policy_docs",
                "status": "cached",
            },
        ]

        self.assertEqual(
            extract_tools_used(history),
            ["search_policy_docs"]
        )

    # ======================================
    # POLICY RETRIEVAL TESTS
    # ======================================

    def test_extract_retrieved_policies(self):

        policies = extract_retrieved_policies(
            self.tool_history
        )

        self.assertEqual(len(policies), 1)

        self.assertEqual(
            policies[0]["chunk_id"],
            "refund_policy_001"
        )

        self.assertEqual(
            policies[0]["source"],
            "refund_policy.txt"
        )

    def test_failed_retrieval_not_counted(self):

        history = [
            {
                "tool": "search_policy_docs",
                "status": "error",
                "result": {
                    "error": "Retrieval failed."
                },
            }
        ]

        self.assertEqual(
            extract_retrieved_policies(history),
            []
        )

    # ======================================
    # SERVICE INTEGRATION TESTS
    # ======================================

    def test_normalize_result(self):

        result = normalize_result(
            self.agent_result,
            latency_ms=100.456
        )

        self.assertEqual(
            result["category"],
            "billing"
        )

        self.assertEqual(
            result["latency_ms"],
            100.46
        )

        self.assertEqual(
            len(result["tools_used"]),
            2
        )

        self.assertEqual(
            len(result["retrieved_policies"]),
            1
        )

    @patch("agent_service.run_agent")
    def test_triage_ticket(self, mock_run_agent):

        mock_run_agent.return_value = (
            self.agent_result
        )

        client = Mock()

        result = triage_ticket(
            self.ticket,
            client=client
        )

        mock_run_agent.assert_called_once_with(
            client=client,
            ticket=normalize_ticket(self.ticket)
        )

        self.assertEqual(
            result["status"],
            "completed"
        )

        self.assertEqual(
            result["category"],
            "billing"
        )

        client.close.assert_not_called()

    @patch("agent_service.run_agent")
    @patch("agent_service.create_client")
    def test_owned_client_is_closed(
        self,
        mock_create_client,
        mock_run_agent
    ):

        client = Mock()

        mock_create_client.return_value = client
        mock_run_agent.return_value = self.agent_result

        triage_ticket(self.ticket)

        client.close.assert_called_once()

    @patch("agent_service.run_agent")
    @patch("agent_service.create_client")
    def test_client_closed_on_failure(
        self,
        mock_create_client,
        mock_run_agent
    ):

        client = Mock()

        mock_create_client.return_value = client

        mock_run_agent.side_effect = RuntimeError(
            "Simulated agent failure"
        )

        with self.assertRaises(RuntimeError):
            triage_ticket(self.ticket)

        client.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
