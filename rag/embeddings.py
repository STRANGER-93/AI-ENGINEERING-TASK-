
import hashlib
import json
import logging
import math
import os
import time

from threading import Lock
from functools import lru_cache
from pathlib import Path

from rag.chunking import load_policy_chunks


# ==========================================
# EMBEDDING CONFIGURATION
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

CACHE_PATH = PROJECT_ROOT / "cache" / "embedding_cache.json"

EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIM = 768

DOCUMENT_TASK = "RETRIEVAL_DOCUMENT"
QUERY_TASK = "RETRIEVAL_QUERY"

CACHE_CONFIG = {
    "version": 1,
    "model": EMBEDDING_MODEL,
    "dimensions": EMBEDDING_DIM,
    "task_type": DOCUMENT_TASK,
    "normalized": True,
}

logger = logging.getLogger(__name__)


# ==========================================
# CONTENT HASHING
# ==========================================

def hash_chunk(text: str) -> str:
    """Generate a SHA-256 hash of chunk content."""

    return hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()


# ==========================================
# VECTOR VALIDATION
# ==========================================

def valid_vector(vector) -> bool:
    """Check dimensions, numeric values and normalization."""

    return (
        isinstance(vector, list)
        and len(vector) == EMBEDDING_DIM
        and all(
            type(x) in (int, float) and math.isfinite(x)
            for x in vector
        )
        and math.isclose(
            math.hypot(*vector),
            1.0,
            rel_tol=1e-6
        )
    )


# ==========================================
# GEMINI CLIENT
# ==========================================

@lru_cache(maxsize=1)
def get_embedding_client():
    """Initialize and reuse the Gemini API client."""

    from dotenv import load_dotenv
    from google import genai

    load_dotenv(PROJECT_ROOT / ".env")

    api_key = (
        os.getenv("GEMINI_API_KEY")
        or os.getenv("GOOGLE_API_KEY")
    )

    if not api_key:
        raise RuntimeError(
            "Gemini API key not found in environment or .env"
        )

    return genai.Client(api_key=api_key, http_options={"timeout": 20000})


# ==========================================
# EMBEDDING GENERATION
# ==========================================

def generate_embedding(
    text: str,
    task_type: str = DOCUMENT_TASK
) -> list[float]:
    """Generate a normalized embedding using Gemini."""

    from google.genai import errors, types

    if not isinstance(text, str) or not text.strip():
        raise ValueError(
            "Embedding text must be a non-empty string."
        )

    if task_type not in (DOCUMENT_TASK, QUERY_TASK):
        raise ValueError(
            "Unsupported embedding task type."
        )

    client = get_embedding_client()

    # Retry temporary API failures
    for attempt in range(3):

        try:

            response = client.models.embed_content(
                model=EMBEDDING_MODEL,
                contents=text,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=EMBEDDING_DIM,
                ),
            )

            break

        except errors.APIError as exc:

            if (
                exc.code not in (429, 500, 502, 503, 504)
                or attempt == 2
            ):
                raise

            time.sleep(2 ** attempt)

    # Validate API response
    if not response.embeddings or len(response.embeddings) != 1:

        raise RuntimeError(
            "Expected exactly one embedding from Gemini."
        )

    values = response.embeddings[0].values

    if values is None or len(values) != EMBEDDING_DIM:

        raise RuntimeError(
            "Unexpected embedding dimensions."
        )

    # L2 normalization
    norm = math.hypot(*values)

    if not math.isfinite(norm) or norm == 0:

        raise RuntimeError(
            "Invalid embedding returned by Gemini."
        )

    return [float(x / norm) for x in values]


# ==========================================
# LOAD EMBEDDING CACHE
# ==========================================

def load_cache(cache_path: Path) -> dict:
    """Load cached embeddings if configuration matches."""

    if not cache_path.exists():
        return {}

    try:

        data = json.loads(
            cache_path.read_text(encoding="utf-8")
        )

    except (json.JSONDecodeError, UnicodeError):

        logger.warning(
            "Invalid embedding cache; rebuilding."
        )

        return {}

    # Prevent reuse of incompatible embeddings
    if (
        not isinstance(data, dict)
        or data.get("config") != CACHE_CONFIG
        or not isinstance(data.get("embeddings"), dict)
    ):

        logger.warning(
            "Incompatible embedding cache; rebuilding."
        )

        return {}

    return data["embeddings"]


# ==========================================
# SAVE EMBEDDING CACHE
# ==========================================

def save_cache(
    cache_path: Path,
    cache: dict
) -> None:
    """Persist embeddings and model configuration."""

    cache_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    data = {
        "config": CACHE_CONFIG,
        "embeddings": cache,
    }

    # Write to a temporary file first
    temp_path = cache_path.with_suffix(".tmp")

    temp_path.write_text(
        json.dumps(
            data,
            indent=2,
            allow_nan=False
        ),
        encoding="utf-8"
    )

    # Replace the original cache after successful writing
    temp_path.replace(cache_path)


# ==========================================
# POLICY EMBEDDING PIPELINE
# ==========================================

# Serialize cache population so concurrent cold starts share one set of embeddings.
_cache_lock = Lock()


def embed_policy_chunks(
    chunks: list[dict] | None = None,
    cache_path: Path = CACHE_PATH,
    *,
    verbose: bool = False
) -> list[dict]:
    with _cache_lock:
        return _embed_policy_chunks(chunks, cache_path, verbose=verbose)


def _embed_policy_chunks(
    chunks: list[dict] | None = None,
    cache_path: Path = CACHE_PATH,
    *,
    verbose: bool = False
) -> list[dict]:
    """Generate or reuse embeddings for policy chunks."""

    if chunks is None:

        chunks = load_policy_chunks()

    cache_path = Path(cache_path)

    cache = load_cache(cache_path)

    result = []

    hits = 0
    misses = 0

    for chunk in chunks:

        key = hash_chunk(chunk["text"])

        vector = cache.get(key)

        # Cache hit
        if valid_vector(vector):

            hits += 1

            status = "HIT"

        # Cache miss
        else:

            vector = generate_embedding(
                chunk["text"],
                DOCUMENT_TASK
            )

            if not valid_vector(vector):

                raise RuntimeError(
                    "Invalid document embedding."
                )

            cache[key] = vector

            # Save after every successful embedding
            save_cache(cache_path, cache)

            misses += 1

            status = "MISS"

        if verbose:

            print(
                f"[CACHE {status}] {chunk['chunk_id']}"
            )

        # Preserve existing metadata and attach embedding
        result.append({
            **chunk,
            "content_hash": key,
            "embedding": vector,
        })

    if verbose:

        print(f"\nTotal chunks: {len(result)}")
        print(f"Cache hits: {hits}")
        print(f"New embeddings: {misses}")
        print(f"Embedding dimensions: {EMBEDDING_DIM}")

    return result


# ==========================================
# INDEPENDENT EXECUTION
# ==========================================

if __name__ == "__main__":

    embed_policy_chunks(verbose=True)
