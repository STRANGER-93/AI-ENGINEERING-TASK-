
import unittest

from unittest.mock import Mock, patch

from main import run_agent

from tool_config import (
    SUPPORT_TOOLS,
    TOOL_REGISTRY,
    validate_tool_arguments,
    execute_tool,
)

from agent_safety import validate_ticket_tool_call

from test_agent import (
    REFUND_TICKET,
    BUG_TICKET,
    make_tool_response,
    make_final_response,
    make_mock_client,
    classification_call,
)
import json
from test_agent import make_text_response

# ==========================================
# SAMPLE POLICY TICKET
# ==========================================

POLICY_TICKET = {
    "ticket_id": "RAG001",
    "subject": "Refund processing time",
    "body": "How long does an approved refund take?",
    "customer_email": "test@example.com",
    "order_id": None,
}


# ==========================================
# MOCK POLICY RETRIEVAL RESPONSE
# ==========================================

MOCK_POLICY_RESULT = {
    "query": "Refund processing time",
    "top_k": 3,
    "results_count": 1,
    "results": [
        {
            "chunk_id": "refund_policy_001",
            "source": "refund_policy.txt",
            "text": (
                "Approved refunds are normally processed "
                "within 5-7 business days."
            ),
            "word_count": 9,
            "similarity": 0.91,
        }
    ]
}


def make_grounded_response(ticket):
    """Create a valid grounded mock Gemini response."""

    chunk = MOCK_POLICY_RESULT["results"][0]
    evidence = chunk["text"]

    return make_text_response(
        json.dumps({
            "ticket_id": ticket["ticket_id"],
            "category": "billing",
            "reply": evidence,
            "policy_status": "grounded",
            "policy_sources": [
                {
                    "source": chunk["source"],
                    "chunk_id": chunk["chunk_id"],
                    "claim": evidence,
                    "evidence": evidence,
                }
            ],
        })
    )




def retrieval_call():
    """Create a simulated retrieval tool request."""

    return (
        "search_policy_docs",
        {
            "query": "Refund processing time"
        }
    )


# ==========================================
# TOOL CONFIGURATION TESTS
# ==========================================

class TestRetrievalToolConfiguration(unittest.TestCase):

    def test_tool_registered(self):

        self.assertIn(
            "search_policy_docs",
            TOOL_REGISTRY
        )

        names = [
            declaration.name
            for declaration
            in SUPPORT_TOOLS.function_declarations
        ]

        self.assertIn(
            "search_policy_docs",
            names
        )


    def test_default_top_k(self):

        result = validate_tool_arguments(
            "search_policy_docs",
            {
                "query": "  Refund   processing time  "
            }
        )

        self.assertEqual(result, {
            "query": "Refund processing time",
            "top_k": 3,
        })


    def test_custom_top_k(self):

        result = validate_tool_arguments(
            "search_policy_docs",
            {
                "query": "Refund policy",
                "top_k": 1,
            }
        )

        self.assertEqual(result["top_k"], 1)


    def test_invalid_arguments(self):

        invalid_arguments = [
            {},
            {"query": ""},
            {"query": "   "},
            {"query": 123},
            {"query": "Refund", "top_k": 0},
            {"query": "Refund", "top_k": 7},
            {"query": "Refund", "top_k": True},
            {"query": "Refund", "top_k": 2.5},
            {"query": "Refund", "top_k": "3"},
            {"query": "Refund", "unexpected": True},
        ]

        for arguments in invalid_arguments:

            with self.subTest(arguments=arguments):

                with self.assertRaises(
                    (ValueError, TypeError)
                ):

                    validate_tool_arguments(
                        "search_policy_docs",
                        arguments
                    )


    def test_retrieval_without_order_id(self):

        result = validate_ticket_tool_call(
            "search_policy_docs",
            {
                "query": "Refund processing time"
            },
            POLICY_TICKET
        )

        self.assertEqual(
            result["top_k"],
            3
        )


    def test_registry_execution(self):

        mock_search = Mock(
            return_value=MOCK_POLICY_RESULT
        )

        with patch.dict(
            TOOL_REGISTRY,
            {"search_policy_docs": mock_search}
        ):

            result = execute_tool(
                "search_policy_docs",
                {
                    "query": "Refund processing time"
                }
            )

        mock_search.assert_called_once_with(
            query="Refund processing time",
            top_k=3
        )

        self.assertEqual(
            result,
            MOCK_POLICY_RESULT
        )


# ==========================================
# AGENT INTEGRATION TESTS
# ==========================================

class TestAgenticRAG(unittest.TestCase):

    def test_policy_retrieval_in_agent_loop(self):

        mock_search = Mock(
            return_value=MOCK_POLICY_RESULT
        )

        client = make_mock_client([
            make_tool_response(
                classification_call(POLICY_TICKET),
                retrieval_call()
            ),

            make_grounded_response(POLICY_TICKET)
        ])

        with patch.dict(
            TOOL_REGISTRY,
            {"search_policy_docs": mock_search}
        ):

            result = run_agent(
                client,
                POLICY_TICKET
            )

        self.assertEqual(
            result["status"],
            "completed"
        )

        self.assertEqual(
            result["tool_executions"],
            2
        )

        mock_search.assert_called_once_with(
            query="Refund processing time",
            top_k=3
        )

        retrieval_entry = next(
            entry
            for entry in result["tool_history"]
            if entry["tool"] == "search_policy_docs"
        )

        self.assertEqual(
            retrieval_entry["status"],
            "success"
        )

        self.assertEqual(
            retrieval_entry["result"],
            MOCK_POLICY_RESULT
        )

        # Verify retrieval evidence was returned to Gemini
        second_request = (
            client.models.generate_content
            .call_args_list[1]
        )

        history = second_request.kwargs["contents"]

        policy_response = next(
            part.function_response
            for part in history[2].parts
            if part.function_response.name
            == "search_policy_docs"
        )

        self.assertEqual(
            policy_response.response,
            MOCK_POLICY_RESULT
        )


    def test_all_four_tools(self):

        mock_search = Mock(
            return_value=MOCK_POLICY_RESULT
        )

        client = make_mock_client([
            make_tool_response(

                classification_call(REFUND_TICKET),

                (
                    "lookup_order_status",
                    {"order_id": "A125"}
                ),

                (
                    "check_refund_eligibility",
                    {"order_id": "A125"}
                ),

                retrieval_call()
            ),

            make_grounded_response(REFUND_TICKET)
        ])

        with patch.dict(
            TOOL_REGISTRY,
            {"search_policy_docs": mock_search}
        ):

            result = run_agent(
                client,
                REFUND_TICKET
            )

        self.assertEqual(
            result["status"],
            "completed"
        )

        executed_tools = {
            entry["tool"]
            for entry in result["tool_history"]
            if entry["status"] == "success"
        }

        self.assertEqual(executed_tools, {
            "classify_ticket_category",
            "lookup_order_status",
            "check_refund_eligibility",
            "search_policy_docs",
        })

        self.assertEqual(
            result["tool_executions"],
            4
        )

        mock_search.assert_called_once()


    def test_bug_without_retrieval(self):

        mock_search = Mock()

        client = make_mock_client([
            make_tool_response(
                classification_call(BUG_TICKET)
            ),

            make_final_response(
                BUG_TICKET,
                "bug",
                "We are sorry about the application issue. "
                "Please contact technical support."
            )
        ])

        with patch.dict(
            TOOL_REGISTRY,
            {"search_policy_docs": mock_search}
        ):

            result = run_agent(
                client,
                BUG_TICKET
            )

        self.assertEqual(
            result["status"],
            "completed"
        )

        mock_search.assert_not_called()


    def test_duplicate_retrieval_calls(self):

        mock_search = Mock(
            return_value=MOCK_POLICY_RESULT
        )

        client = make_mock_client([
            make_tool_response(
                classification_call(POLICY_TICKET),
                retrieval_call()
            ),

            make_tool_response(
                (
                    "search_policy_docs",
                    {
                        "query": "Refund processing time",
                        "top_k": 3,
                    }
                )
            ),

            make_grounded_response(POLICY_TICKET)
        ])

        with patch.dict(
            TOOL_REGISTRY,
            {"search_policy_docs": mock_search}
        ):

            result = run_agent(
                client,
                POLICY_TICKET
            )

        self.assertEqual(
            result["status"],
            "completed"
        )

        mock_search.assert_called_once()

        retrieval_statuses = [
            entry["status"]
            for entry in result["tool_history"]
            if entry["tool"] == "search_policy_docs"
        ]

        self.assertEqual(
            retrieval_statuses,
            ["success", "cached"]
        )


    def test_retrieval_failure(self):

        mock_search = Mock(
            side_effect=RuntimeError(
                "Simulated embedding API failure"
            )
        )

        client = make_mock_client([
            make_tool_response(
                classification_call(POLICY_TICKET),
                retrieval_call()
            ),

            make_final_response(
                POLICY_TICKET,
                "billing",
                "I cannot currently confirm the refund timeline."
            )
        ])

        with patch.dict(
            TOOL_REGISTRY,
            {"search_policy_docs": mock_search}
        ):

            result = run_agent(
                client,
                POLICY_TICKET
            )

        retrieval_entry = next(
            entry
            for entry in result["tool_history"]
            if entry["tool"] == "search_policy_docs"
        )

        self.assertEqual(
            retrieval_entry["status"],
            "error"
        )

        self.assertIn(
            "error",
            retrieval_entry["result"]
        )
        
        self.assertEqual(
            result["status"],
            "incomplete_workflow"
        )

        self.assertIsNone(result["reply"])

        self.assertEqual(
            result["policy_sources"],
            []
        )


if __name__ == "__main__":

    unittest.main()
