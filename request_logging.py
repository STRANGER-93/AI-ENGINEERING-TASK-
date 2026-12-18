
import json
import logging

from datetime import datetime, timezone
from pathlib import Path
from threading import Lock


BASE_DIR = Path(__file__).resolve().parent

LOG_PATH = (
    BASE_DIR / "logs" / "triage.jsonl"
)

LOGGER = logging.getLogger(
    "ticketpilot.request_log"
)

WRITE_LOCK = Lock()


KNOWN_TOOLS = {
    "classify_ticket_category",
    "lookup_order_status",
    "check_refund_eligibility",
    "search_policy_docs",
}


# ==========================================
# 1. EXTRACT TOOL NAMES
# ==========================================

def extract_tool_names(values):

    return sorted({
        name
        for name in values
        if isinstance(name, str)
        and name in KNOWN_TOOLS
    })


# ==========================================
# 2. SANITIZE INTERNAL FAILURE INFORMATION
# ==========================================

def identify_failure_type(result):

    error = str(
        result.get("original_error")
        or result.get("error")
        or ""
    ).lower()

    if "cited evidence was not found" in error:

        return "citation_evidence_mismatch"

    if "cited claim was not found" in error:

        return "citation_claim_mismatch"

    if result.get("original_status") == (
        "invalid_final_response"
    ):

        return "invalid_policy_response"

    if result.get("status") == "api_error":

        return "upstream_api_failure"

    if result.get("status") == "incomplete_workflow":

        return "incomplete_workflow"

    return None


# ==========================================
# 3. BUILD STRUCTURED LOG RECORD
# ==========================================

def build_log_record(
    ticket_id,
    result,
    http_status,
    latency_ms,
    error_code=None
):

    result = (
        result
        if isinstance(result, dict)
        else {}
    )

    tools_used = extract_tool_names(
        result.get("tools_used") or []
    )

    tool_history = (
        result.get("tool_history") or []
    )

    attempted_tools = [
        entry.get("tool")
        for entry in tool_history
        if isinstance(entry, dict)
    ]

    tools_called = extract_tool_names(
        attempted_tools + tools_used
    )

    return {
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),

        "ticket_id": ticket_id,

        "category": result.get(
            "category"
        ),

        "status": result.get(
            "status"
        ),

        "http_status": http_status,

        "tools_called": tools_called,

        "tools_used": tools_used,

        "model_requests": result.get(
            "model_requests", 0
        ),

        "tool_executions": result.get(
            "tool_executions", 0
        ),

        "escalated": result.get(
            "escalated", False
        ),

        "escalation_reason": result.get(
            "escalation_reason"
        ),

        "original_status": result.get(
            "original_status"
        ),

        "failure_type": identify_failure_type(
            result
        ),

        "error_code": error_code,

        "latency_ms": (
            round(latency_ms, 2)
            if latency_ms is not None
            else None
        ),
    }


# ==========================================
# 4. WRITE JSON LINES LOG
# ==========================================

def write_request_log(
    ticket_id,
    result,
    http_status,
    latency_ms,
    error_code=None,
    log_path=None
):

    path = (
        Path(log_path)
        if log_path is not None
        else LOG_PATH
    )

    try:

        record = build_log_record(
            ticket_id=ticket_id,
            result=result,
            http_status=http_status,
            latency_ms=latency_ms,
            error_code=error_code
        )

        line = json.dumps(
            record,
            ensure_ascii=False
        )

        with WRITE_LOCK:

            path.parent.mkdir(
                parents=True,
                exist_ok=True
            )

            with path.open(
                "a",
                encoding="utf-8"
            ) as file:

                file.write(line + "\n")

        return True

    except (OSError, TypeError, ValueError):

        # Logging failure should not interrupt
        # the actual triage response.
        LOGGER.warning(
            "Unable to write triage request log."
        )

        return False
