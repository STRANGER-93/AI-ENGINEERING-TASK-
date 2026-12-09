
import unittest

from copy import deepcopy
from unittest.mock import Mock, patch

from rag.grounding import (
    CANNOT_CONFIRM_REPLY,
    requires_policy_retrieval,
    get_retrieved_sources,
    validate_grounding,
)

from main import run_agent
from tool_config import TOOL_REGISTRY

from test_agent import (
    classification_call,
    make_tool_response,
    make_mock_client,
    make_text_response,
)

import json


# ==========================================
# MOCK RETRIEVED POLICY
# ==========================================

EVIDENCE = (
    "Approved refunds are normally processed "
    "within 5-7 business days."
)

MOCK_RESULT = {
    "query": "Refund processing time",
    "top_k": 3,
    "results_count": 1,
    "results": [
        {
            "source": "refund_policy.txt",
            "chunk_id": "refund_policy_001",
            "text": EVIDENCE,
            "word_count": len(EVIDENCE.split()),
            "similarity": 0.91,
        }
    ],
}

MOCK_HISTORY = [
    {
        "tool": "search_policy_docs",
        "status": "success",
        "result": MOCK_RESULT,
    }
]

MOCK_FINAL_RESULT = {
    "ticket_id": "RAG001",
    "category": "billing",
    "reply": EVIDENCE,
    "policy_status": "grounded",
    "policy_sources": [
        {
            "source": "refund_policy.txt",
            "chunk_id": "refund_policy_001",
            "claim": EVIDENCE,
            "evidence": EVIDENCE,
        }
    ],
}


# ==========================================
# GROUNDING VALIDATION TESTS
# ==========================================

class TestGrounding(unittest.TestCase):

    def setUp(self):

        self.result = deepcopy(MOCK_FINAL_RESULT)

        self.history = deepcopy(MOCK_HISTORY)


    def test_valid_grounded_response(self):

        result = validate_grounding(
            self.result,
            self.history,
            policy_required=True
        )

        self.assertEqual(
            result["policy_status"],
            "grounded"
        )

        self.assertEqual(
            result["policy_sources"][0]["chunk_id"],
            "refund_policy_001"
        )


    def test_fabricated_source(self):

        self.result["policy_sources"][0]["source"] = (
            "fake_policy.txt"
        )

        with self.assertRaises(ValueError):

            validate_grounding(
                self.result,
                self.history
            )


    def test_fabricated_chunk(self):

        self.result["policy_sources"][0]["chunk_id"] = (
            "refund_policy_999"
        )

        with self.assertRaises(ValueError):

            validate_grounding(
                self.result,
                self.history
            )


    def test_fabricated_evidence(self):

        self.result["policy_sources"][0]["evidence"] = (
            "Refunds are processed within 24 hours."
        )

        with self.assertRaises(ValueError):

            validate_grounding(
                self.result,
                self.history
            )


    def test_claim_not_in_reply(self):

        self.result["policy_sources"][0]["claim"] = (
            "Refunds are processed immediately."
        )

        with self.assertRaises(ValueError):

            validate_grounding(
                self.result,
                self.history
            )


    def test_missing_citations(self):

        self.result["policy_sources"] = []

        with self.assertRaises(ValueError):

            validate_grounding(
                self.result,
                self.history
            )


    def test_failed_retrieval_not_used(self):

        self.history[0]["status"] = "error"

        sources = get_retrieved_sources(
            self.history
        )

        self.assertEqual(sources, {})

        with self.assertRaises(ValueError):

            validate_grounding(
                self.result,
                self.history
            )


    def test_cached_retrieval_accepted(self):

        self.history[0]["status"] = "cached"

        result = validate_grounding(
            self.result,
            self.history
        )

        self.assertEqual(
            result["policy_status"],
            "grounded"
        )


    def test_cannot_confirm_safe_reply(self):

        self.result["policy_status"] = (
            "cannot_confirm"
        )

        self.result["policy_sources"] = []

        # Deliberately fabricated model output
        self.result["reply"] = (
            "We provide a lifetime replacement guarantee."
        )

        result = validate_grounding(
            self.result,
            self.history,
            policy_required=True
        )

        # Unsafe generated text must be discarded
        self.assertEqual(
            result["reply"],
            CANNOT_CONFIRM_REPLY
        )

        self.assertEqual(
            result["policy_sources"],
            []
        )


    def test_non_policy_reply(self):

        self.result["reply"] = (
            "Please provide your application version."
        )

        self.result["policy_status"] = "not_needed"
        self.result["policy_sources"] = []

        result = validate_grounding(
            self.result,
            []
        )

        self.assertEqual(
            result["policy_status"],
            "not_needed"
        )


    def test_policy_reply_without_retrieval(self):

        self.result["policy_status"] = "not_needed"
        self.result["policy_sources"] = []

        with self.assertRaises(ValueError):

            validate_grounding(
                self.result,
                []
            )


    def test_policy_detection(self):

        policy_questions = [
            "What is your refund policy?",
            "When will my package arrive?",
            "Do you offer a lifetime guarantee?",
            "What are your customer support hours?",
            "Can I cancel my order?",
        ]

        for question in policy_questions:

            with self.subTest(question=question):

                self.assertTrue(
                    requires_policy_retrieval(question)
                )

        self.assertFalse(
            requires_policy_retrieval(
                "My application crashes."
            )
        )


# ==========================================
# AGENT INTEGRATION TESTS
# ==========================================

class TestGroundedAgent(unittest.TestCase):

    def setUp(self):

        self.ticket = {
            "ticket_id": "RAG001",
            "subject": "Lifetime replacement guarantee",
            "body": (
                "Do you offer a lifetime "
                "replacement guarantee?"
            ),
            "customer_email": "test@example.com",
            "order_id": None,
        }


    def test_missing_required_retrieval(self):

        client = make_mock_client([
            make_tool_response(
                classification_call(self.ticket)
            ),

            make_text_response(
                json.dumps({
                    "ticket_id": "RAG001",
                    "category": "other",
                    "reply": "Yes, we offer a lifetime guarantee.",
                    "policy_status": "not_needed",
                    "policy_sources": [],
                })
            )
        ])

        result = run_agent(
            client,
            self.ticket
        )

        self.assertEqual(
            result["status"],
            "incomplete_workflow"
        )

        self.assertIsNone(result["reply"])


    def test_unsupported_policy(self):

        mock_search = Mock(
            return_value=MOCK_RESULT
        )

        client = make_mock_client([
            make_tool_response(
                classification_call(self.ticket),

                (
                    "search_policy_docs",
                    {
                        "query": (
                            "Lifetime replacement guarantee"
                        )
                    }
                )
            ),

            make_text_response(
                json.dumps({
                    "ticket_id": "RAG001",
                    "category": "other",
                    "reply": (
                        "I cannot confirm a lifetime "
                        "replacement guarantee."
                    ),
                    "policy_status": "cannot_confirm",
                    "policy_sources": [],
                })
            )
        ])

        with patch.dict(
            TOOL_REGISTRY,
            {"search_policy_docs": mock_search}
        ):

            result = run_agent(
                client,
                self.ticket
            )

        self.assertEqual(
            result["status"],
            "completed"
        )

        self.assertEqual(
            result["policy_status"],
            "cannot_confirm"
        )

        self.assertEqual(
            result["reply"],
            CANNOT_CONFIRM_REPLY
        )

        self.assertEqual(
            result["policy_sources"],
            []
        )

        mock_search.assert_called_once()


if __name__ == "__main__":

    unittest.main()
