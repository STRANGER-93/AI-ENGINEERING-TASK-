
from email.mime import text
import json
import logging
import re

from pathlib import Path
from logging.handlers import RotatingFileHandler

from tool_config import validate_tool_arguments
from rag.grounding import requires_policy_retrieval

logger = logging.getLogger("triage_agent")


# ==================================================
# 1. LOGGING CONFIGURATION
# ==================================================

def configure_logging():

    """Configure console and rotating file logs."""

    logger.setLevel(logging.DEBUG)
    logger.propagate = False

    # Prevent duplicate handlers
    if logger.handlers:
        return

    log_directory = Path(__file__).parent / "logs"
    log_directory.mkdir(exist_ok=True)

    # Console handler
    console_handler = logging.StreamHandler()

    console_handler.setLevel(logging.INFO)

    console_handler.setFormatter(
        logging.Formatter(
            "[%(levelname)s] %(message)s"
        )
    )

    # File handler
    file_handler = RotatingFileHandler(
        log_directory / "agent.log",
        maxBytes=1_000_000,
        backupCount=2,
        encoding="utf-8"
    )

    file_handler.setLevel(logging.DEBUG)

    file_handler.setFormatter(
        logging.Formatter(
            "%(asctime)s | %(levelname)s | %(message)s"
        )
    )

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)


# ==================================================
# 2. TICKET-SPECIFIC ARGUMENT VALIDATION
# ==================================================

def normalize_text(text: str) -> str:

    """Normalize whitespace and letter case."""

    return " ".join(text.lower().split())


def validate_ticket_tool_call(
    tool_name: str,
    arguments: dict,
    ticket: dict
) -> dict:

    """Ensure that the tool request belongs to this ticket."""

    arguments = validate_tool_arguments(
        tool_name,
        arguments
    )

    # Order-related tools
    if tool_name in {
        "lookup_order_status",
        "check_refund_eligibility"
    }:

        expected_order_id = ticket.get("order_id")

        if not isinstance(expected_order_id, str):
            raise ValueError(
                "The ticket does not contain an order ID."
            )

        if (
            arguments["order_id"]
            != expected_order_id.strip().upper()
        ):
            raise ValueError(
                "Requested order ID does not match "
                "the ticket's order ID."
            )

    # Classification tool
    elif tool_name == "classify_ticket_category":

        subject = ticket["subject"]
        body = ticket["body"]

        supplied_text = normalize_text(
            arguments["text"]
        )

        if (
            normalize_text(subject) not in supplied_text
            or normalize_text(body) not in supplied_text
        ):
            raise ValueError(
                "Classification text must include "
                "the original ticket subject and body."
            )

        # Use canonical ticket text rather than allowing
        # additional model-generated content
        arguments = {
            "text": f"{subject}\n{body}"
        }

    return arguments


# ==================================================
# 3. DUPLICATE TOOL-CALL DETECTION
# ==================================================

def build_cache_key(
    tool_name: str,
    arguments: dict
) -> tuple:

    """Create a stable, hashable tool-call identifier."""

    serialized_arguments = json.dumps(
        arguments,
        sort_keys=True,
        ensure_ascii=False
    )

    return tool_name, serialized_arguments


# ==================================================
# 4. REQUIRED TOOL POLICY
# ==================================================

def get_required_tools(ticket: dict) -> set:

    """Identify mandatory tools using simple business rules."""

    required_tools = {
        "classify_ticket_category"
    }

    text = normalize_text(
        f"{ticket['subject']} {ticket['body']}"
    )
    # Require policy retrieval independently of order ID
    if requires_policy_retrieval(text):

        required_tools.add("search_policy_docs")

    order_id = ticket.get("order_id")

    # No order-related tools can be required
    # when the order ID is missing
    if not isinstance(order_id, str):
        return required_tools

    if not order_id.strip():
        return required_tools

    # Clear refund-related keywords
    refund_pattern = (
        r"\b(refund|refunds|refunded|"
        r"money back|reimbursement)\b"
    )

    # Clear shipping and payment-related keywords
    lookup_pattern = (
        r"\b(shipping|shipment|delivery|delivered|"
        r"tracking|track|package|shipped|order status|"
        r"status of my order|payment|charged|"
        r"charge|invoice|credit card)\b"
    )

    if re.search(refund_pattern, text):

        required_tools.add("lookup_order_status")
        required_tools.add("check_refund_eligibility")

    elif re.search(lookup_pattern, text):

        required_tools.add("lookup_order_status")

    return required_tools


def get_missing_tools(
    ticket: dict,
    tool_history: list
) -> set:

    """Check whether all mandatory tools were completed."""

    required_tools = get_required_tools(ticket)

    successful_tools = {
        entry["tool"]

        for entry in tool_history

        if entry["status"] in {
            "success",
            "cached"
        }
    }

    return required_tools - successful_tools
