
import unittest

from unittest.mock import patch

from rag.retrieval import (
    cosine_similarity,
    search_policy_docs,
)

from rag.embeddings import QUERY_TASK


# ==========================================
# COSINE SIMILARITY TESTS
# ==========================================

class TestCosineSimilarity(unittest.TestCase):

    def test_identical_vectors(self):

        result = cosine_similarity(
            [1, 2, 3],
            [1, 2, 3]
        )

        self.assertAlmostEqual(result, 1.0)


    def test_orthogonal_vectors(self):

        result = cosine_similarity(
            [1, 0],
            [0, 1]
        )

        self.assertAlmostEqual(result, 0.0)


    def test_opposite_vectors(self):

        result = cosine_similarity(
            [1, 0],
            [-1, 0]
        )

        self.assertAlmostEqual(result, -1.0)


    def test_non_normalized_vectors(self):

        result = cosine_similarity(
            [3, 4],
            [6, 8]
        )

        self.assertAlmostEqual(result, 1.0)


    def test_invalid_vectors(self):

        with self.assertRaises(ValueError):
            cosine_similarity([1, 2], [1])

        with self.assertRaises(ValueError):
            cosine_similarity([0, 0], [1, 2])

        with self.assertRaises(ValueError):
            cosine_similarity([], [])

        with self.assertRaises(ValueError):
            cosine_similarity(
                [float("nan"), 1],
                [1, 2]
            )


# ==========================================
# SEMANTIC RETRIEVAL TESTS
# ==========================================

class TestPolicyRetrieval(unittest.TestCase):

    def setUp(self):

        # Simplified embeddings for deterministic testing
        self.chunks = [
            {
                "chunk_id": "shipping_policy_001",
                "source": "shipping_policy.txt",
                "text": "Orders arrive within five days.",
                "word_count": 6,
                "embedding": [0.0, 1.0],
            },
            {
                "chunk_id": "payment_policy_001",
                "source": "payment_policy.txt",
                "text": "Payments require confirmation.",
                "word_count": 3,
                "embedding": [0.6, 0.8],
            },
            {
                "chunk_id": "refund_policy_001",
                "source": "refund_policy.txt",
                "text": "Refunds take seven business days.",
                "word_count": 5,
                "embedding": [1.0, 0.0],
            },
        ]


    @patch("rag.retrieval.generate_embedding")
    @patch("rag.retrieval.embed_policy_chunks")
    def test_ranking(self, mock_chunks, mock_embed):

        mock_chunks.return_value = self.chunks

        mock_embed.return_value = [1.0, 0.0]

        response = search_policy_docs(
            "How long does a refund take?",
            top_k=3
        )

        sources = [
            chunk["source"]
            for chunk in response["results"]
        ]

        self.assertEqual(sources, [
            "refund_policy.txt",
            "payment_policy.txt",
            "shipping_policy.txt",
        ])

        mock_embed.assert_called_once_with(
            "How long does a refund take?",
            QUERY_TASK
        )


    @patch("rag.retrieval.generate_embedding")
    @patch("rag.retrieval.embed_policy_chunks")
    def test_top_k(self, mock_chunks, mock_embed):

        mock_chunks.return_value = self.chunks

        mock_embed.return_value = [1.0, 0.0]

        response = search_policy_docs(
            "Refund policy",
            top_k=1
        )

        self.assertEqual(
            response["results_count"],
            1
        )

        self.assertEqual(
            response["results"][0]["source"],
            "refund_policy.txt"
        )


    @patch("rag.retrieval.generate_embedding")
    @patch("rag.retrieval.embed_policy_chunks")
    def test_top_k_exceeds_chunks(
        self, mock_chunks, mock_embed
    ):

        mock_chunks.return_value = self.chunks

        mock_embed.return_value = [1.0, 0.0]

        response = search_policy_docs(
            "Refund policy",
            top_k=10
        )

        self.assertEqual(
            response["results_count"],
            3
        )


    @patch("rag.retrieval.generate_embedding")
    @patch("rag.retrieval.embed_policy_chunks")
    def test_metadata(self, mock_chunks, mock_embed):

        mock_chunks.return_value = self.chunks

        mock_embed.return_value = [1.0, 0.0]

        response = search_policy_docs(
            "Refund policy",
            top_k=1
        )

        result = response["results"][0]

        self.assertEqual(
            result["chunk_id"],
            "refund_policy_001"
        )

        self.assertEqual(
            result["source"],
            "refund_policy.txt"
        )

        self.assertEqual(
            result["text"],
            "Refunds take seven business days."
        )

        self.assertEqual(result["word_count"], 5)

        self.assertAlmostEqual(
            result["similarity"],
            1.0
        )

        # Embedding vectors should not be returned
        self.assertNotIn("embedding", result)


    def test_invalid_input(self):

        with self.assertRaises(ValueError):
            search_policy_docs("")

        with self.assertRaises(ValueError):
            search_policy_docs("   ")

        with self.assertRaises(ValueError):
            search_policy_docs("Refund policy", top_k=0)

        with self.assertRaises(ValueError):
            search_policy_docs("Refund policy", top_k=-1)

        with self.assertRaises(ValueError):
            search_policy_docs("Refund policy", top_k=1.5)

        with self.assertRaises(ValueError):
            search_policy_docs("Refund policy", top_k=True)


if __name__ == "__main__":

    unittest.main()
