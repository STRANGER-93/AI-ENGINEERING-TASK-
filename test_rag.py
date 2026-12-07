
import unittest

from pathlib import Path
from tempfile import TemporaryDirectory

from rag.chunking import chunk_text, load_policy_chunks


class TestChunking(unittest.TestCase):

    def test_short_text(self):

        text = "Refund within 30 days."

        result = chunk_text(text)

        self.assertEqual(result, [text])


    def test_overlap(self):

        text = "one two three four five six seven eight nine"

        result = chunk_text(
            text,
            chunk_size=4,
            overlap=1
        )

        expected = [
            "one two three four",
            "four five six seven",
            "seven eight nine",
        ]

        self.assertEqual(result, expected)


    def test_exact_boundary(self):

        text = " ".join(
            f"word{i}" for i in range(250)
        )

        result = chunk_text(text)

        self.assertEqual(len(result), 1)


    def test_empty_text(self):

        result = chunk_text("  \n ")

        self.assertEqual(result, [])


    def test_invalid_overlap(self):

        with self.assertRaises(ValueError):

            chunk_text(
                "sample",
                chunk_size=5,
                overlap=5
            )


    def test_metadata(self):

        with TemporaryDirectory() as directory:

            path = Path(directory) / "refund_policy.txt"

            path.write_text(
                "Refund within 30 days.",
                encoding="utf-8"
            )

            result = load_policy_chunks(Path(directory))

            expected = [{
                "chunk_id": "refund_policy_001",
                "source": "refund_policy.txt",
                "text": "Refund within 30 days.",
                "word_count": 4,
            }]

            self.assertEqual(result, expected)


    def test_empty_policy_file(self):

        with TemporaryDirectory() as directory:

            path = Path(directory) / "empty.txt"

            path.write_text("", encoding="utf-8")

            with self.assertRaises(ValueError):

                load_policy_chunks(Path(directory))


if __name__ == "__main__":

    unittest.main()
