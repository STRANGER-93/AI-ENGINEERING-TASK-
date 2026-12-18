
import re


CONFIDENCE_THRESHOLD = 0.70

ESCALATION_CATEGORY = "escalate_to_human"

VALID_CATEGORIES = {
    "billing",
    "shipping",
    "bug",
    "other",
}


# ==========================================
# 1. GUARDRAIL PATTERNS
# ==========================================

HUMAN_TARGET = re.compile(
    r"\b(?:human (?:agent|supervisor|support|"
    r"representative)|real person|live agent|"
    r"supervisor)\b",
    re.IGNORECASE
)

HUMAN_REQUEST = re.compile(
    r"\b(?:please|want|need|request(?:ed)?|"
    r"speak|talk|escalate|transfer|connect)\b",
    re.IGNORECASE
)

SPECIAL_EXCEPTION = re.compile(
    r"\b(?:special (?:refund |payment |billing )?"
    r"(?:arrangement|agreement|exception)|"
    r"outside (?:the|your|our) "
    r"(?:published |standard )?policy|"
    r"(?:verbal|unrecorded) (?:agreement|promise)|"
    r"policy exception)\b",
    re.IGNORECASE
)

UNVERIFIED_INFORMATION = re.compile(
    r"\b(?:no written confirmation|"
    r"not (?:recorded|documented|confirmed)|"
    r"unconfirmed|"
    r"without (?:written )?"
    r"(?:confirmation|proof|documentation)|"
    r"guarantee|verify)\b",
    re.IGNORECASE
)

POLICY_TERMS = re.compile(
    r"\b(?:polic(?:y|ies)|refunds?|"
    r"reimbursements?|payments?|billing|"
    r"charges?|returns?|cancellations?|"
    r"shipping|shipments?|delivery|"
    r"tracking|packages?|parcels?|"
    r"eligibility)\b",
    re.IGNORECASE
)

EXPLICIT_POLICY = re.compile(
    r"\b(?:polic(?:y|ies)|eligibility|"
    r"refund|reimbursement|entitled)\b",
    re.IGNORECASE
)

AMBIGUOUS_TERMS = re.compile(
    r"\b(?:something|not sure|"
    r"cannot explain|can't explain|"
    r"cannot describe|can't describe|"
    r"unknown problem|no details|"
    r"don't know what)\b",
    re.IGNORECASE
)

GENERAL_FEEDBACK = re.compile(
    r"\b(?:thank|thanks|appreciate|"
    r"feedback|compliment)\b",
    re.IGNORECASE
)

CATEGORY_PATTERNS = {

    "billing": re.compile(
        r"\b(?:refunds?|payments?|billing|"
        r"charges?|money|bank|card|"
        r"transaction|invoice)\b",
        re.IGNORECASE
    ),

    "shipping": re.compile(
        r"\b(?:shipping|shipment|delivery|"
        r"delivered|tracking|package|parcel|"
        r"return|shipped|order|dispatch|"
        r"cancelled|cancellation)\b",
        re.IGNORECASE
    ),

    "bug": re.compile(
        r"\b(?:bug|error|crash(?:es|ed|ing)?|"
        r"freez(?:e|es|ing)|login|"
        r"log in|application|interface|"
        r"software|broken)\b",
        re.IGNORECASE
    ),
}


# ==========================================
# 2. SAFE CUSTOMER REPLIES
# ==========================================

SAFE_REPLIES = {

    "human_requested": (
        "Your request requires assistance from "
        "a human support agent."
    ),

    "unverified_policy_exception": (
        "I cannot verify this special arrangement "
        "from the available information. A human "
        "support agent needs to review your case."
    ),

    "low_category_confidence": (
        "I do not have enough information to "
        "reliably determine your issue. Your "
        "request requires human review."
    ),

    "missing_policy_retrieval": (
        "I could not retrieve the policy evidence "
        "needed to answer your question reliably. "
        "A human support agent needs to review it."
    ),

    "ungrounded_policy_response": (
        "I cannot confirm the requested outcome "
        "using verified policy information. "
        "Your request requires human review."
    ),

    "invalid_policy_response": (
        "I could not produce a reliably supported "
        "policy response. A human support agent "
        "needs to review your request."
    ),

    "incomplete_policy_workflow": (
        "I could not complete the verification "
        "needed to answer your question. "
        "Your request requires human review."
    ),

    "missing_reply": (
        "I could not prepare a reliable response. "
        "A human support agent needs to review "
        "your request."
    ),
}


# ==========================================
# 3. TICKET TEXT
# ==========================================

def get_ticket_text(ticket):

    return (
        f"{ticket.get('subject', '')} "
        f"{ticket.get('body', '')}"
    ).strip()


# ==========================================
# 4. DETECT POLICY-RELATED REQUESTS
# ==========================================

def is_policy_related(ticket, result=None):

    result = result or {}

    text = get_ticket_text(ticket)

    policy_status = result.get("policy_status")

    tools = set(
        result.get("tools_used") or []
    )

    # Actual agent behavior indicates policy use.
    if policy_status in {
        "grounded",
        "cannot_confirm",
    }:
        return True

    if "search_policy_docs" in tools:
        return True

    # Recognize the existing agent's explicit
    # incomplete-workflow error.
    error = str(result.get("error") or "")

    if (
        result.get("status") == "incomplete_workflow"
        and "search_policy_docs" in error
    ):
        return True

    # Avoid treating ordinary software issues as
    # policy requests solely due to keywords.
    if result.get("category") == "bug":
        return bool(EXPLICIT_POLICY.search(text))

    return bool(POLICY_TERMS.search(text))


# ==========================================
# 5. HEURISTIC CATEGORY CONFIDENCE
# ==========================================

def assess_confidence(ticket, result):

    category = result.get("category")

    tools = set(
        result.get("tools_used") or []
    )

    text = get_ticket_text(ticket)

    if category not in VALID_CATEGORIES:
        return 0.00, "invalid_or_missing_category"

    if "classify_ticket_category" not in tools:
        return 0.00, "classification_not_executed"

    if category == "other":

        if AMBIGUOUS_TERMS.search(text):
            return 0.40, "ambiguous_request"

        if GENERAL_FEEDBACK.search(text):
            return 0.85, "recognizable_general_feedback"

        words = re.findall(r"\b\w+\b", text)

        if len(words) >= 8:
            return 0.75, "detailed_other_request"

        return 0.60, "insufficient_ticket_details"

    pattern = CATEGORY_PATTERNS.get(category)

    if pattern and pattern.search(text):
        return 0.90, "category_supported_by_ticket_cues"

    return 0.60, "weak_category_support"


# ==========================================
# 6. VALIDATE POLICY GROUNDING
# ==========================================

def has_valid_policy_grounding(result):

    tools = set(
        result.get("tools_used") or []
    )

    if "search_policy_docs" not in tools:
        return False

    if result.get("policy_status") != "grounded":
        return False

    retrieved = (
        result.get("retrieved_policies") or []
    )

    citations = (
        result.get("policy_sources") or []
    )

    if not retrieved or not citations:
        return False

    retrieved_pairs = {
        (
            item.get("source"),
            item.get("chunk_id")
        )
        for item in retrieved
        if item.get("source")
        and item.get("chunk_id")
    }

    # Every cited chunk must actually have been
    # retrieved during this ticket's execution.
    for citation in citations:

        source = citation.get("source")
        chunk_id = citation.get("chunk_id")

        if not source or not chunk_id:
            return False

        if (source, chunk_id) not in retrieved_pairs:
            return False

    return True


# ==========================================
# 7. BUILD SAFE ESCALATION RESULT
# ==========================================

def make_escalation_result(
    ticket,
    reason,
    result=None,
    confidence=None,
    confidence_basis=None
):

    original = result or {}

    policy_related = is_policy_related(
        ticket,
        original
    )

    return {
        **original,

        "ticket_id": ticket["ticket_id"],

        "status": "escalated",
        "category": ESCALATION_CATEGORY,

        "reply": SAFE_REPLIES[reason],

        "escalated": True,
        "escalation_reason": reason,

        "confidence": confidence,
        "confidence_basis": confidence_basis,

        "original_category": original.get(
            "category"
        ),

        "original_status": original.get(
            "status"
        ),

        "original_error": original.get(
            "error"
        ),

        "error": None,

        # Do not return claims from the rejected
        # original answer as approved citations.
        "policy_sources": [],

        "policy_status": (
            "cannot_confirm"
            if policy_related
            else "not_needed"
        ),

        # Preserve diagnostic execution metadata.
        "tools_used": original.get(
            "tools_used", []
        ),

        "retrieved_policies": original.get(
            "retrieved_policies", []
        ),

        "tool_history": original.get(
            "tool_history", []
        ),

        "tool_rounds": original.get(
            "tool_rounds", 0
        ),

        "model_requests": original.get(
            "model_requests", 0
        ),

        "tool_requests": original.get(
            "tool_requests", 0
        ),

        "tool_executions": original.get(
            "tool_executions", 0
        ),

        "latency_ms": original.get(
            "latency_ms", 0.0
        ),
    }


# ==========================================
# 8. PRE-EXECUTION GUARDRAILS
# ==========================================

def preflight_escalation(ticket):

    text = get_ticket_text(ticket)

    if (
        HUMAN_TARGET.search(text)
        and HUMAN_REQUEST.search(text)
    ):

        return make_escalation_result(
            ticket,
            reason="human_requested"
        )

    if (
        SPECIAL_EXCEPTION.search(text)
        and UNVERIFIED_INFORMATION.search(text)
    ):

        return make_escalation_result(
            ticket,
            reason="unverified_policy_exception"
        )

    return None


# ==========================================
# 9. POST-EXECUTION GUARDRAILS
# ==========================================

def apply_guardrails(ticket, result):

    result = {
        **result,

        "escalated": False,
        "escalation_reason": None,

        "confidence": None,
        "confidence_basis": None,

        "original_category": None,
        "original_status": None,
    }

    status = result.get("status")

    # Preserve genuine upstream failures.
    if status == "api_error":
        return result

    tools = set(
        result.get("tools_used") or []
    )

    policy_related = is_policy_related(
        ticket,
        result
    )

    confidence, basis = assess_confidence(
        ticket,
        result
    )

    result["confidence"] = confidence
    result["confidence_basis"] = basis

    # Keep actual unrecovered tool failures
    # available to Phase 3's HTTP error handler.
    if status != "completed":

        tool_failed = any(
            entry.get("status") == "error"
            for entry in (
                result.get("tool_history") or []
            )
        )

        if tool_failed:
            return result

        if policy_related:

            reason = None

            if status == "incomplete_workflow":

                reason = (
                    "missing_policy_retrieval"
                    if "search_policy_docs" not in tools
                    else "incomplete_policy_workflow"
                )

            elif status == "invalid_final_response":

                reason = "invalid_policy_response"

            if reason:

                return make_escalation_result(
                    ticket,
                    reason=reason,
                    result=result,
                    confidence=confidence,
                    confidence_basis=basis
                )

        return result

    # ======================================
    # COMPLETED POLICY WORKFLOWS
    # ======================================

    if policy_related:

        if "search_policy_docs" not in tools:

            return make_escalation_result(
                ticket,
                reason="missing_policy_retrieval",
                result=result,
                confidence=confidence,
                confidence_basis=basis
            )

        if not has_valid_policy_grounding(result):

            return make_escalation_result(
                ticket,
                reason="ungrounded_policy_response",
                result=result,
                confidence=confidence,
                confidence_basis=basis
            )

    # ======================================
    # LOW-CONFIDENCE WORKFLOWS
    # ======================================

    if confidence < CONFIDENCE_THRESHOLD:

        return make_escalation_result(
            ticket,
            reason="low_category_confidence",
            result=result,
            confidence=confidence,
            confidence_basis=basis
        )

    reply = result.get("reply")

    if not isinstance(reply, str) or not reply.strip():

        return make_escalation_result(
            ticket,
            reason="missing_reply",
            result=result,
            confidence=confidence,
            confidence_basis=basis
        )

    return result
