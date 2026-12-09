
import json
import unittest

from unittest.mock import Mock

from google.genai import types

from main import run_agent

from agent_safety import (
    validate_ticket_tool_call,
    get_required_tools
)
from unittest.mock import Mock, patch
from tool_config import TOOL_REGISTRY


# ==================================================
# 1. SAMPLE TEST TICKET
# ==================================================

REFUND_TICKET = {
    "ticket_id": "TEST001",
    "subject": "Damaged product refund",
    "body": "My order arrived damaged. I want a refund.",
    "customer_email": "test@example.com",
    "order_id": "A125"
}

BUG_TICKET = {
    "ticket_id": "TEST002",
    "subject": "Application crashes",
    "body": "The application crashes when I open my profile.",
    "customer_email": "test@example.com",
    "order_id": None
}


# ==================================================
# 2. MOCK RESPONSE BUILDERS
# ==================================================

def make_tool_response(*calls):

    """Create a synthetic Gemini function-call response."""

    parts = []

    for index, (name, arguments) in enumerate(calls):

        parts.append(
            types.Part(
                function_call=types.FunctionCall(
                    name=name,
                    args=arguments,
                    id=f"call_{index}"
                )
            )
        )

    return types.GenerateContentResponse(
        candidates=[
            types.Candidate(
                content=types.Content(
                    role="model",
                    parts=parts
                )
            )
        ]
    )


def make_text_response(text):

    """Create a synthetic Gemini text response."""

    return types.GenerateContentResponse(
        candidates=[
            types.Candidate(
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part(text=text)
                    ]
                )
            )
        ]
    )



def make_final_response(
    ticket,
    category,
    reply,
    policy_status="not_needed",
    policy_sources=None
):

    """Create a valid final JSON response."""

    return make_text_response(
        json.dumps({
            "ticket_id": ticket["ticket_id"],
            "category": category,
            "reply": reply,
            "policy_status": policy_status,
            "policy_sources": (
                policy_sources
                if policy_sources is not None
                else []
            )
        })
    )



def classification_call(ticket):

    """Build a classification tool request."""

    return (
        "classify_ticket_category",
        {
            "text": (
                ticket["subject"]
                + "\n"
                + ticket["body"]
            )
        }
    )


def make_mock_client(responses):

    """Create a client returning predetermined responses."""

    client = Mock()

    client.models.generate_content.side_effect = responses

    return client


# ==================================================
# 3. AGENT ORCHESTRATION TESTS
# ==================================================

REFUND_EVIDENCE = (
    "Delivered orders may qualify for refund "
    "consideration within 30 calendar days."
)

REFUND_CITATIONS = [
    {
        "source": "refund_policy.txt",
        "chunk_id": "refund_policy_001",
        "claim": REFUND_EVIDENCE,
        "evidence": REFUND_EVIDENCE,
    }
]

REFUND_SEARCH_CALL = (
    "search_policy_docs",
    {"query": "Refund eligibility policy"}
)


def mock_refund_search(query, top_k=3):

    return {
        "query": query,
        "top_k": top_k,
        "results_count": 1,
        "results": [
            {
                "source": "refund_policy.txt",
                "chunk_id": "refund_policy_001",
                "text": REFUND_EVIDENCE,
                "word_count": len(
                    REFUND_EVIDENCE.split()
                ),
                "similarity": 0.90,
            }
        ],
    }

class TestAgent(unittest.TestCase):

    
    @patch.dict(
        TOOL_REGISTRY,
        {"search_policy_docs": mock_refund_search}
    )
    def test_parallel_tool_calls(self):

        first_response = make_tool_response(
            classification_call(REFUND_TICKET),

            (
                "lookup_order_status",
                {"order_id": "A125"}
            ),

            (
                "check_refund_eligibility",
                {"order_id": "A125"}
            ),

            REFUND_SEARCH_CALL
        )

        client = make_mock_client([
            first_response,

            make_final_response(
                REFUND_TICKET,
                "billing",
                REFUND_EVIDENCE,
                "grounded",
                REFUND_CITATIONS
            )
        ])

        result = run_agent(client, REFUND_TICKET)

        self.assertEqual(
            result["status"], "completed"
        )

        self.assertEqual(result["tool_rounds"], 1)
        self.assertEqual(result["model_requests"], 2)
        self.assertEqual(result["tool_requests"], 4)
        self.assertEqual(result["tool_executions"], 4)

        self.assertEqual(
            result["policy_status"],
            "grounded"
        )

        second_request = (
            client.models.generate_content
            .call_args_list[1]
        )

        history = second_request.kwargs["contents"]

        self.assertEqual(history[0].role, "user")
        self.assertEqual(history[1].role, "model")
        self.assertEqual(history[2].role, "user")

        self.assertEqual(
            history[1],
            first_response.candidates[0].content
        )

        self.assertEqual(
            len(history[2].parts), 4
        )

        for call, part in zip(
            first_response.function_calls,
            history[2].parts
        ):

            self.assertEqual(
                part.function_response.name,
                call.name
            )

            self.assertEqual(
                part.function_response.id,
                call.id
            )


    @patch.dict(
        TOOL_REGISTRY,
        {"search_policy_docs": mock_refund_search}
    )
    def test_sequential_tool_calls(self):

        client = make_mock_client([
            make_tool_response(
                classification_call(REFUND_TICKET)
            ),

            make_tool_response((
                "lookup_order_status",
                {"order_id": "A125"}
            )),

            make_tool_response((
                "check_refund_eligibility",
                {"order_id": "A125"}
            )),

            make_tool_response(
                REFUND_SEARCH_CALL
            ),

            make_final_response(
                REFUND_TICKET,
                "billing",
                REFUND_EVIDENCE,
                "grounded",
                REFUND_CITATIONS
            )
        ])

        result = run_agent(
            client,
            REFUND_TICKET
        )

        self.assertEqual(
            result["status"], "completed"
        )

        self.assertEqual(result["tool_rounds"], 4)
        self.assertEqual(result["model_requests"], 5)
        self.assertEqual(result["tool_executions"], 4)


    def test_safety_cap(self):

        # Force Gemini to request a tool on every turn
        repeated_response = make_tool_response(
            classification_call(REFUND_TICKET)
        )

        client = make_mock_client(
            [repeated_response] * 6
        )

        with self.assertLogs(
            "triage_agent",
            level="WARNING"
        ) as captured_logs:

            result = run_agent(
                client,
                REFUND_TICKET,
                max_tool_rounds=5
            )

        self.assertEqual(
            result["status"],
            "max_rounds_reached"
        )

        self.assertEqual(result["tool_rounds"], 5)
        self.assertEqual(result["model_requests"], 6)
        self.assertEqual(result["tool_requests"], 5)

        # Duplicate calls should use the cache
        self.assertEqual(result["tool_executions"], 1)

        self.assertIsNone(result["reply"])

        self.assertEqual(
            client.models.generate_content.call_count,
            6
        )

        self.assertTrue(
            any(
                "Maximum tool-call rounds (5) reached"
                in message

                for message in captured_logs.output
            )
        )

    def test_final_response_after_five_rounds(self):

        repeated_response = make_tool_response(
            classification_call(BUG_TICKET)
        )

        final_response = make_final_response(
            BUG_TICKET,
            "bug",
            "Please provide your application version."
        )

        client = make_mock_client(
            [repeated_response] * 5
            + [final_response]
        )

        result = run_agent(
            client,
            BUG_TICKET,
            max_tool_rounds=5
        )

        self.assertEqual(
            result["status"],
            "completed"
        )

        self.assertEqual(result["tool_rounds"], 5)
        self.assertEqual(result["model_requests"], 6)

    def test_duplicate_tool_calls(self):

        client = make_mock_client([

            make_tool_response(
                classification_call(BUG_TICKET),
                classification_call(BUG_TICKET)
            ),

            make_final_response(
                BUG_TICKET,
                "bug",
                "Please provide your device information."
            )
        ])

        result = run_agent(
            client,
            BUG_TICKET
        )

        self.assertEqual(
            result["status"],
            "completed"
        )

        self.assertEqual(result["tool_requests"], 2)
        self.assertEqual(result["tool_executions"], 1)

        self.assertEqual(
            result["tool_history"][0]["status"],
            "success"
        )

        self.assertEqual(
            result["tool_history"][1]["status"],
            "cached"
        )

    def test_invalid_arguments(self):

        with self.assertRaises(TypeError):

            validate_ticket_tool_call(
                "lookup_order_status",
                {"order_id": 125},
                REFUND_TICKET
            )

        with self.assertRaises(ValueError):

            validate_ticket_tool_call(
                "lookup_order_status",
                {},
                REFUND_TICKET
            )

        with self.assertRaises(ValueError):

            validate_ticket_tool_call(
                "lookup_order_status",
                {
                    "order_id": "A125",
                    "admin": True
                },
                REFUND_TICKET
            )

    def test_unknown_tool(self):

        with self.assertRaises(ValueError):

            validate_ticket_tool_call(
                "process_refund",
                {"order_id": "A125"},
                REFUND_TICKET
            )

    def test_incorrect_order_id(self):

        client = make_mock_client([

            make_tool_response(
                (
                    "lookup_order_status",
                    {"order_id": "A123"}
                )
            ),

            make_final_response(
                REFUND_TICKET,
                "billing",
                "Please contact customer support."
            )
        ])

        result = run_agent(
            client,
            REFUND_TICKET
        )

        self.assertEqual(
            result["tool_history"][0]["status"],
            "error"
        )

        self.assertEqual(result["tool_executions"], 0)

        self.assertEqual(
            result["status"],
            "incomplete_workflow"
        )

    def test_premature_final_response(self):

        client = make_mock_client([

            make_final_response(
                REFUND_TICKET,
                "billing",
                "Your refund has been processed."
            )
        ])

        result = run_agent(
            client,
            REFUND_TICKET
        )

        self.assertEqual(
            result["status"],
            "incomplete_workflow"
        )

        self.assertIsNone(result["reply"])

    def test_invalid_final_json(self):

        client = make_mock_client([

            make_tool_response(
                classification_call(BUG_TICKET)
            ),

            make_text_response(
                "This is not valid JSON."
            )
        ])

        result = run_agent(
            client,
            BUG_TICKET
        )

        self.assertEqual(
            result["status"],
            "invalid_final_response"
        )

        self.assertIsNone(result["reply"])

    def test_api_failure(self):

        client = make_mock_client([
            RuntimeError("Simulated API failure")
        ])

        result = run_agent(
            client,
            BUG_TICKET
        )

        self.assertEqual(
            result["status"],
            "api_error"
        )

        self.assertEqual(result["model_requests"], 1)

        self.assertEqual(result["tool_executions"], 0)

    def test_required_tool_policy(self):

        self.assertEqual(
            get_required_tools(REFUND_TICKET),
            {
                "classify_ticket_category",
                "lookup_order_status",
                "check_refund_eligibility",
                "search_policy_docs"
            }
        )

        self.assertEqual(
            get_required_tools(BUG_TICKET),
            {
                "classify_ticket_category"
            }
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
