
import re


# ==========================================
# CONFIGURATION
# ==========================================

POLICY_TOOL = "search_policy_docs"

VALID_POLICY_STATUSES = {
    "not_needed",
    "grounded",
    "cannot_confirm",
}

CANNOT_CONFIRM_REPLY = (
    "I cannot confirm the requested policy from "
    "the information currently available. "
    "Please contact customer support for clarification."
)

POLICY_PATTERN = (
    r"\b(?:refunds?|refunded|money back|reimbursement|"
    r"polic(?:y|ies)|deadlines?|guarantees?|"
    r"warrant(?:y|ies)|cancellations?|"
    r"cancel my order|return policy|"
    r"return (?:a|the|my|this) (?:product|item|order)|"
    r"send (?:a|the|my|this) (?:product|item|order) back|"
    r"business hours|operating hours|support hours|"
    r"business days|calendar days|"
    r"shipping (?:time|timeline|deadline)|"
    r"delivery (?:time|timeline|deadline|delay)|"
    r"delayed delivery|late delivery|"
    r"duplicate charges?|charged twice|"
    r"payment procedures?)\b"
    r"|\bwhen\b.{0,100}\b(?:arrive|deliver|delivered|ship)\b"
    r"|\bhow long\b.{0,100}\b(?:shipping|delivery|dispatch)\b"
)


def normalize_whitespace(text: str) -> str:
    """Normalize whitespace for reliable text comparisons."""

    return " ".join(text.split())


# ==========================================
# POLICY REQUIREMENT DETECTION
# ==========================================

def requires_policy_retrieval(text: str) -> bool:
    """Detect clear company policy-related language."""

    text = normalize_whitespace(text).lower()

    return bool(re.search(POLICY_PATTERN, text))


# ==========================================
# EXTRACT ACTUAL RETRIEVED SOURCES
# ==========================================

def get_retrieved_sources(
    tool_history: list
) -> dict:
    """Index genuine policy chunks from this ticket."""

    retrieved_sources = {}

    for entry in tool_history:

        if entry.get("tool") != POLICY_TOOL:
            continue

        if entry.get("status") not in {
            "success",
            "cached"
        }:
            continue

        result = entry.get("result")

        if not isinstance(result, dict):
            continue

        if "error" in result:
            continue

        chunks = result.get("results", [])

        if not isinstance(chunks, list):
            continue

        for chunk in chunks:

            if not isinstance(chunk, dict):
                continue

            source = chunk.get("source")
            chunk_id = chunk.get("chunk_id")
            text = chunk.get("text")

            if not all(
                isinstance(value, str) and value.strip()
                for value in (source, chunk_id, text)
            ):
                continue

            key = (source, chunk_id)

            retrieved_sources[key] = chunk

    return retrieved_sources


# ==========================================
# VALIDATE POLICY CITATIONS
# ==========================================

def validate_policy_sources(
    policy_sources: list,
    reply: str,
    tool_history: list
) -> list:
    """Validate citations against actual retrieval results."""

    if not isinstance(policy_sources, list):

        raise ValueError(
            "policy_sources must be a list."
        )

    retrieved_sources = get_retrieved_sources(
        tool_history
    )

    normalized_reply = normalize_whitespace(reply)

    validated_sources = []

    seen = set()

    for citation in policy_sources:

        if not isinstance(citation, dict):

            raise ValueError(
                "Each policy citation must be an object."
            )

        required_fields = {
            "source",
            "chunk_id",
            "claim",
            "evidence",
        }

        if not required_fields.issubset(citation):

            raise ValueError(
                "Policy citation is missing required fields."
            )

        if not all(
            isinstance(citation[field], str)
            and citation[field].strip()
            for field in required_fields
        ):

            raise ValueError(
                "Citation fields must be non-empty strings."
            )

        source = citation["source"].strip()
        chunk_id = citation["chunk_id"].strip()

        claim = normalize_whitespace(
            citation["claim"]
        )

        evidence = normalize_whitespace(
            citation["evidence"]
        )

        key = (source, chunk_id)

        # Reject fabricated or unretrieved sources
        if key not in retrieved_sources:

            raise ValueError(
                f"Unverified policy citation: "
                f"{source} / {chunk_id}"
            )

        actual_chunk = retrieved_sources[key]

        actual_text = normalize_whitespace(
            actual_chunk["text"]
        )

        # Evidence must appear in the retrieved chunk
        if evidence not in actual_text:

            raise ValueError(
                f"Cited evidence was not found in {chunk_id}."
            )

        # Claim must appear in the final customer reply
        if claim not in normalized_reply:

            raise ValueError(
                f"Cited claim was not found in the reply: "
                f"{claim}"
            )

        # Avoid duplicate citations
        citation_key = (
            source,
            chunk_id,
            claim,
            evidence,
        )

        if citation_key in seen:
            continue

        seen.add(citation_key)

        # Use actual retrieved source metadata
        validated_sources.append({
            "source": actual_chunk["source"],
            "chunk_id": actual_chunk["chunk_id"],
            "claim": claim,
            "evidence": evidence,
        })

    return validated_sources


# ==========================================
# FINAL GROUNDING VALIDATION
# ==========================================

def validate_grounding(
    final_result: dict,
    tool_history: list,
    *,
    policy_required: bool = False
) -> dict:
    """Enforce the final policy grounding contract."""

    policy_status = final_result.get(
        "policy_status"
    )

    policy_sources = final_result.get(
        "policy_sources"
    )

    reply = final_result["reply"]

    if (
        not isinstance(policy_status, str)
        or policy_status not in VALID_POLICY_STATUSES
    ):

        raise ValueError("Invalid policy_status.")

    if not isinstance(policy_sources, list):

        raise ValueError(
            "policy_sources must be a list."
        )

    # Case 1: Policy information was not needed
    if policy_status == "not_needed":

        if policy_required:

            raise ValueError(
                "Policy-related ticket cannot use not_needed."
            )

        if policy_sources:

            raise ValueError(
                "not_needed must have empty policy_sources."
            )

        # Additional conservative check on the drafted reply
        if requires_policy_retrieval(reply):

            raise ValueError(
                "Reply contains policy-related language "
                "without grounded citations."
            )

        return {
            **final_result,
            "policy_sources": [],
        }

    # Case 2 and 3 require successful retrieval
    retrieved_sources = get_retrieved_sources(
        tool_history
    )

    if not retrieved_sources:

        raise ValueError(
            "No successful policy retrieval evidence found."
        )

    # Case 2: The requested policy cannot be confirmed
    if policy_status == "cannot_confirm":

        if policy_sources:

            raise ValueError(
                "cannot_confirm must have empty policy_sources."
            )

        # Discard potentially unsupported generated text
        return {
            **final_result,
            "reply": CANNOT_CONFIRM_REPLY,
            "policy_sources": [],
        }

    # Case 3: Grounded policy response
    if not policy_sources:

        raise ValueError(
            "Grounded replies require at least one citation."
        )

    validated_sources = validate_policy_sources(
        policy_sources,
        reply,
        tool_history
    )

    return {
        **final_result,
        "policy_sources": validated_sources,
    }
