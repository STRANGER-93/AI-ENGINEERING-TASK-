
import argparse
import math

from rag.embeddings import (
    QUERY_TASK,
    generate_embedding,
    embed_policy_chunks,
)


# ==========================================
# COSINE SIMILARITY
# ==========================================

def cosine_similarity(
    vector_a: list[float],
    vector_b: list[float]
) -> float:
    """Calculate cosine similarity between two vectors."""

    # Validate vector dimensions
    if len(vector_a) != len(vector_b):
        raise ValueError(
            "Vectors must have the same dimensions."
        )

    if not vector_a:
        raise ValueError("Vectors cannot be empty.")

    # Calculate dot product
    dot_product = sum(
        a * b for a, b in zip(vector_a, vector_b)
    )

    # Calculate vector magnitudes
    magnitude_a = math.hypot(*vector_a)
    magnitude_b = math.hypot(*vector_b)

    # Prevent division by zero and invalid values
    if (
        magnitude_a == 0
        or magnitude_b == 0
        or not math.isfinite(magnitude_a)
        or not math.isfinite(magnitude_b)
        or not math.isfinite(dot_product)
    ):
        raise ValueError(
            "Cannot calculate similarity for invalid vectors."
        )

    # Cosine similarity formula
    similarity = dot_product / (
        magnitude_a * magnitude_b
    )

    # Prevent floating-point precision errors
    return max(-1.0, min(1.0, similarity))


# ==========================================
# SEMANTIC POLICY RETRIEVAL
# ==========================================

def search_policy_docs(
    query: str,
    top_k: int = 3
) -> dict:
    """Retrieve the most relevant company policy chunks."""

    # Validate query
    if not isinstance(query, str) or not query.strip():
        raise ValueError(
            "Search query must be a non-empty string."
        )

    # Validate top_k
    if type(top_k) is not int or top_k <= 0:
        raise ValueError(
            "top_k must be a positive integer."
        )

    query = query.strip()

    # Load policy chunks and reuse cached embeddings
    policy_chunks = embed_policy_chunks()

    if not policy_chunks:
        raise RuntimeError(
            "No policy chunks available for retrieval."
        )

    # Generate query embedding
    query_embedding = generate_embedding(
        query,
        QUERY_TASK
    )

    results = []

    # Compare query against every policy chunk
    for chunk in policy_chunks:

        similarity = cosine_similarity(
            query_embedding,
            chunk["embedding"]
        )

        # Preserve source metadata
        results.append({
            "chunk_id": chunk["chunk_id"],
            "source": chunk["source"],
            "text": chunk["text"],
            "word_count": chunk["word_count"],
            "similarity": similarity,
        })

    # Sort by descending similarity
    results.sort(
        key=lambda item: item["similarity"],
        reverse=True
    )

    # Select the top-k results
    top_results = results[:top_k]

    return {
        "query": query,
        "top_k": top_k,
        "results_count": len(top_results),
        "results": top_results,
    }


# ==========================================
# INDEPENDENT EXECUTION
# ==========================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="Search TicketPilot policy documents."
    )

    parser.add_argument(
        "query",
        help="Customer policy question"
    )

    parser.add_argument(
        "--top-k",
        type=int,
        default=3,
        help="Number of policy chunks to retrieve"
    )

    parser.add_argument(
        "--show-text",
        action="store_true",
        help="Display complete retrieved policy text"
    )

    args = parser.parse_args()

    response = search_policy_docs(
        args.query,
        args.top_k
    )

    print("\n========== POLICY RETRIEVAL ==========")

    print(f"Query: {response['query']}")
    print(f"Requested results: {response['top_k']}")
    print(f"Retrieved chunks: {response['results_count']}")

    for rank, chunk in enumerate(
        response["results"],
        start=1
    ):

        print("\n" + "=" * 50)

        print(f"Rank:       {rank}")
        print(f"Chunk ID:   {chunk['chunk_id']}")
        print(f"Source:     {chunk['source']}")
        print(f"Similarity: {chunk['similarity']:.4f}")
        print(f"Words:      {chunk['word_count']}")

        if args.show_text:

            print(f"\nPolicy text:\n{chunk['text']}")

        else:

            print(f"Preview:    {chunk['text'][:150]}...")
