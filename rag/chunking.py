
from pathlib import Path


# Knowledge base configuration
POLICIES_DIR = Path(__file__).resolve().parent.parent / "policies"

CHUNK_SIZE = 250
CHUNK_OVERLAP = 40


def chunk_text(
    text: str,
    chunk_size: int = CHUNK_SIZE,
    overlap: int = CHUNK_OVERLAP
) -> list[str]:
    """Split text into overlapping word-based chunks."""

    # Validate input
    if not isinstance(text, str):
        raise TypeError("Text must be a string.")

    if chunk_size <= 0:
        raise ValueError("Chunk size must be positive.")

    if not 0 <= overlap < chunk_size:
        raise ValueError(
            "Overlap must be between 0 and chunk_size - 1."
        )

    # Split the document into individual words
    words = text.split()

    chunks = []

    # Distance between consecutive chunk starting positions
    step = chunk_size - overlap

    # Create overlapping chunks
    for start in range(0, len(words), step):

        end = min(start + chunk_size, len(words))

        chunk = " ".join(words[start:end])

        chunks.append(chunk)

        # Stop when the end of the document is reached
        if end == len(words):
            break

    return chunks


def load_policy_chunks(
    policies_dir: Path = POLICIES_DIR
) -> list[dict]:
    """Read policy files and attach source metadata."""

    policies_dir = Path(policies_dir)

    # Verify that the knowledge base exists
    if not policies_dir.is_dir():
        raise FileNotFoundError(
            f"Policy directory not found: {policies_dir}"
        )

    # Find all text documents in a consistent order
    files = sorted(policies_dir.glob("*.txt"))

    if not files:
        raise ValueError("No .txt policy documents found.")

    policy_chunks = []

    for file_path in files:

        # Read the policy document
        text = file_path.read_text(encoding="utf-8-sig")

        # Split the document into chunks
        chunks = chunk_text(text)

        if not chunks:
            raise ValueError(
                f"Policy document is empty: {file_path.name}"
            )

        # Attach metadata to every chunk
        for index, chunk in enumerate(chunks, start=1):

            policy_chunks.append({
                "chunk_id": f"{file_path.stem}_{index:03d}",
                "source": file_path.name,
                "text": chunk,
                "word_count": len(chunk.split()),
            })

    return policy_chunks


# Test the document-processing pipeline independently
if __name__ == "__main__":

    policy_chunks = load_policy_chunks()

    print("========== POLICY KNOWLEDGE BASE ==========")

    print(
        f"Documents: "
        f"{len({c['source'] for c in policy_chunks})}"
    )

    print(f"Total chunks: {len(policy_chunks)}")

    for chunk in policy_chunks:

        print(f"\nChunk ID: {chunk['chunk_id']}")
        print(f"Source:   {chunk['source']}")
        print(f"Words:    {chunk['word_count']}")
        print(f"Preview:  {chunk['text'][:120]}...")
