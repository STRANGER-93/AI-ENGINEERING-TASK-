
import os
import time

from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

from main import run_agent
from rag.grounding import get_retrieved_sources
from guardrails import (
    preflight_escalation,
    apply_guardrails,
)

# ==========================================
# 1. GEMINI CLIENT INITIALIZATION
# ==========================================


GEMINI_TIMEOUT_MS = 20000


def create_client():
    """Create a configured Gemini API client."""

    env_path = Path(__file__).parent / ".env"
    load_dotenv(env_path)

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is missing from environment."
        )

    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=GEMINI_TIMEOUT_MS
        )
    )



# ==========================================
# 2. TICKET NORMALIZATION
# ==========================================

def normalize_ticket(ticket: dict) -> dict:
    """Convert incoming data into the agent's ticket format."""

    if not isinstance(ticket, dict):
        raise ValueError("Ticket must be a dictionary.")

    required_fields = (
        "ticket_id",
        "subject",
        "body",
    )

    normalized = {}

    for field in required_fields:

        value = ticket.get(field)

        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                f"{field} must be a non-empty string."
            )

        normalized[field] = value.strip()

    # Optional fields
    for field in ("customer_email", "order_id"):

        value = ticket.get(field)

        if value is not None:

            if not isinstance(value, str):
                raise ValueError(
                    f"{field} must be a string or None."
                )

            value = value.strip() or None

        normalized[field] = value

    if normalized["order_id"] is not None:

        normalized["order_id"] = (
            normalized["order_id"].upper()
        )

    return normalized


# ==========================================
# 3. EXTRACT ACTUALLY EXECUTED TOOLS
# ==========================================

def extract_tools_used(tool_history: list) -> list:
    """Return unique successfully executed tool names."""

    tools_used = []

    for entry in tool_history:

        if entry.get("status") != "success":
            continue

        tool_name = entry.get("tool")

        if tool_name and tool_name not in tools_used:

            tools_used.append(tool_name)

    return tools_used


# ==========================================
# 4. EXTRACT RETRIEVED POLICY METADATA
# ==========================================

def extract_retrieved_policies(
    tool_history: list
) -> list:
    """Extract genuine policy metadata from tool results."""

    retrieved = get_retrieved_sources(
        tool_history
    )

    return [
        {
            "source": chunk["source"],
            "chunk_id": chunk["chunk_id"],
            "similarity": chunk.get("similarity"),
        }
        for chunk in retrieved.values()
    ]


# ==========================================
# 5. STANDARDIZE THE AGENT RESULT
# ==========================================

def normalize_result(
    result: dict,
    latency_ms: float
) -> dict:
    """Extend the existing result for API and evaluation use."""

    tool_history = result.get(
        "tool_history", []
    )

    return {
        **result,

        "tools_used": extract_tools_used(
            tool_history
        ),

        "retrieved_policies": (
            extract_retrieved_policies(
                tool_history
            )
        ),

        "latency_ms": round(latency_ms, 2),
    }


# ==========================================
# 6. CENTRAL TRIAGE SERVICE
# ==========================================


def triage_ticket(
    ticket: dict,
    client=None
) -> dict:
    """Process a ticket using the guarded agent."""

    ticket = normalize_ticket(ticket)

    start_time = time.perf_counter()

    # ======================================
    # 1. PRE-EXECUTION GUARDRAILS
    # ======================================

    preflight_result = preflight_escalation(
        ticket
    )

    if preflight_result is not None:

        preflight_result["latency_ms"] = round(
            (time.perf_counter() - start_time) * 1000,
            2
        )

        return preflight_result

    # ======================================
    # 2. INITIALIZE GEMINI CLIENT
    # ======================================

    owns_client = client is None

    if owns_client:
        client = create_client()

    try:

        # ==================================
        # 3. EXECUTE EXISTING AGENT
        # ==================================

        result = run_agent(
            client=client,
            ticket=ticket
        )

        result = normalize_result(
            result,
            latency_ms=(
                time.perf_counter() - start_time
            ) * 1000
        )

        # ==================================
        # 4. POST-EXECUTION GUARDRAILS
        # ==================================

        result = apply_guardrails(
            ticket,
            result
        )

        result["latency_ms"] = round(
            (time.perf_counter() - start_time) * 1000,
            2
        )

        return result

    finally:

        if owns_client:
            client.close()

