
import json
import unittest

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from rag.embeddings import (
    CACHE_CONFIG,
    EMBEDDING_DIM,
    embed_policy_chunks,
    hash_chunk,
)


# A normalized fake vector for offline testing
FAKE_VECTOR = [1.0] + [0.0] * (EMBEDDING_DIM - 1)


class TestEmbeddingCache(unittest.TestCase):

    def setUp(self):

        self.directory = TemporaryDirectory()

        self.addCleanup(self.directory.cleanup)

        self.path = (
            Path(self.directory.name) / "cache.json"
        )

        self.chunks = [
            {
                "chunk_id": "refund_001",
                "text": "Refund within 30 days."
            },
            {
                "chunk_id": "shipping_001",
                "text": "Shipping within five days."
            },
        ]


    def test_hash(self):

        self.assertEqual(
            len(hash_chunk("hello")),
            64
        )

        self.assertEqual(
            hash_chunk("hello"),
            hash_chunk("hello")
        )

        self.assertNotEqual(
            hash_chunk("hello"),
            hash_chunk("Hello")
        )


    @patch(
        "rag.embeddings.generate_embedding",
        return_value=FAKE_VECTOR
    )
    def test_cache_reuse(self, mock_embed):

        first = embed_policy_chunks(
            self.chunks,
            self.path
        )

        second = embed_policy_chunks(
            self.chunks,
            self.path
        )

        self.assertEqual(mock_embed.call_count, 2)

        self.assertEqual(first, second)

        self.assertEqual(
            len(first[0]["embedding"]),
            EMBEDDING_DIM
        )


    @patch(
        "rag.embeddings.generate_embedding",
        return_value=FAKE_VECTOR
    )
    def test_modified_chunk(self, mock_embed):

        embed_policy_chunks(
            self.chunks,
            self.path
        )

        # Simulate a modified policy document
        self.chunks[0]["text"] = "Refund within 45 days."

        mock_embed.reset_mock()

        embed_policy_chunks(
            self.chunks,
            self.path
        )

        # Only the modified chunk should be embedded
        mock_embed.assert_called_once()


    @patch(
        "rag.embeddings.generate_embedding",
        return_value=FAKE_VECTOR
    )
    def test_incompatible_model(self, mock_embed):

        embed_policy_chunks(
            self.chunks,
            self.path
        )

        data = json.loads(
            self.path.read_text(encoding="utf-8")
        )

        data["config"]["model"] = "different-model"

        self.path.write_text(
            json.dumps(data),
            encoding="utf-8"
        )

        mock_embed.reset_mock()

        embed_policy_chunks(
            self.chunks,
            self.path
        )

        self.assertEqual(mock_embed.call_count, 2)


    @patch(
        "rag.embeddings.generate_embedding",
        return_value=FAKE_VECTOR
    )
    def test_invalid_vector(self, mock_embed):

        self.path.write_text(
            json.dumps({
                "config": CACHE_CONFIG,
                "embeddings": {
                    hash_chunk(
                        self.chunks[0]["text"]
                    ): [0.1],
                },
            }),
            encoding="utf-8"
        )

        embed_policy_chunks(
            self.chunks[:1],
            self.path
        )

        mock_embed.assert_called_once()


    @patch(
        "rag.embeddings.generate_embedding",
        return_value=FAKE_VECTOR
    )
    def test_corrupt_cache(self, mock_embed):

        self.path.write_text(
            "not JSON",
            encoding="utf-8"
        )

        embed_policy_chunks(
            self.chunks,
            self.path
        )

        self.assertEqual(mock_embed.call_count, 2)


    @patch("rag.embeddings.generate_embedding")
    def test_partial_failure(self, mock_embed):

        mock_embed.side_effect = [
            FAKE_VECTOR,
            RuntimeError("Simulated failure")
        ]

        with self.assertRaises(RuntimeError):

            embed_policy_chunks(
                self.chunks,
                self.path
            )

        mock_embed.reset_mock(side_effect=True)

        mock_embed.return_value = FAKE_VECTOR

        embed_policy_chunks(
            self.chunks,
            self.path
        )

        # The first successful embedding is already cached
        mock_embed.assert_called_once()


if __name__ == "__main__":

    unittest.main()
