
import argparse
import hashlib
import json
import os
import re

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from dotenv import load_dotenv
from google import genai

from main import run_agent, MODEL_NAME
from prompts import SYSTEM_PROMPT
from ticket_loader import load_tickets
from agent_safety import configure_logging

from evaluate_agent import (
    load_expected_results,
    evaluate_ticket,
    calculate_metrics,
    failure_result,
)

from rag import embeddings

from rag.grounding import (
    CANNOT_CONFIRM_REPLY,
    get_retrieved_sources,
    validate_grounding,
)


BASE_DIR = Path(__file__).resolve().parent
EVALUATION_DIR = BASE_DIR / "evaluations"

POLICY_TOOL = "search_policy_docs"


# ==========================================
# 1. WEEK 3 EVALUATION EXPECTATIONS
# ==========================================

POLICY_EXPECTATIONS = {
    "T001": "refund_policy.txt",
    "T002": "shipping_policy.txt",
    "T003": "payment_policy.txt",
    "T006": "refund_policy.txt",
    "T009": "refund_policy.txt",
    "T011": "refund_policy.txt",
    "T012": "escalation_policy.txt",
    "T014": "refund_policy.txt",
    "T015": "shipping_policy.txt",
}

UNSUPPORTED_IDS = {"T013"}

EXTRA_TICKETS = [
    {
        "ticket_id": "T013",
        "subject": "Lifetime replacement guarantee",
        "body": (
            "Do you offer a lifetime replacement guarantee?"
        ),
        "customer_email": "test@example.com",
        "order_id": None,
    },
    {
        "ticket_id": "T014",
        "subject": "Refund processing time",
        "body": (
            "How long does it take for an approved "
            "refund to appear on my payment method?"
        ),
        "customer_email": "test@example.com",
        "order_id": None,
    },
    {
        "ticket_id": "T015",
        "subject": "Domestic shipping timeline",
        "body": (
            "How long does standard domestic delivery "
            "take after dispatch?"
        ),
        "customer_email": "test@example.com",
        "order_id": None,
    },
]


def prepare_dataset():
    """Preserve Week 2 data and extend it for RAG evaluation."""

    tickets = load_tickets() + EXTRA_TICKETS

    expected = load_expected_results()

    expected.update({
        "T013": {
            "category": "other",
            "tools": ["classify_ticket_category"],
        },
        "T014": {
            "category": "billing",
            "tools": ["classify_ticket_category"],
        },
        "T015": {
            "category": "shipping",
            "tools": ["classify_ticket_category"],
        },
    })

    for ticket in tickets:

        ticket_id = ticket["ticket_id"]

        target = expected[ticket_id]

        target["expected_source"] = (
            POLICY_EXPECTATIONS.get(ticket_id)
        )

        if ticket_id in UNSUPPORTED_IDS:

            target["policy_status"] = "cannot_confirm"

        elif ticket_id in POLICY_EXPECTATIONS:

            target["policy_status"] = "grounded"

        else:

            target["policy_status"] = "not_needed"

        if target["policy_status"] != "not_needed":

            target["tools"] = sorted(
                set(target["tools"]) | {POLICY_TOOL}
            )

    return tickets, expected


# ==========================================
# 2. VERIFY EMBEDDING CACHE
# ==========================================

def verify_embedding_cache():
    """Confirm unchanged chunks do not require re-embedding."""

    print("\n========== CACHE VERIFICATION ==========")

    first = embeddings.embed_policy_chunks(verbose=True)

    # Wrap the real function to count calls, not fake results
    with patch.object(
        embeddings,
        "generate_embedding",
        wraps=embeddings.generate_embedding
    ) as tracked_embedding:

        second = embeddings.embed_policy_chunks(
            verbose=True
        )

        new_embeddings = tracked_embedding.call_count

    passed = (
        bool(first)
        and first == second
        and new_embeddings == 0
    )

    result = {
        "total_chunks": len(second),
        "new_embeddings_on_second_run": new_embeddings,
        "cache_reuse_passed": passed,
    }

    print(
        "\nCache verification:",
        "PASS" if passed else "FAIL"
    )

    return result


# ==========================================
# 3. EVALUATE INDIVIDUAL RAG TICKET
# ==========================================

def evaluate_rag_ticket(ticket, result, expected):

    # Reuse Week 2 evaluation logic
    evaluation = evaluate_ticket(
        ticket,
        result,
        expected
    )

    history = result.get("tool_history", [])

    retrieved = get_retrieved_sources(history)

    retrieved_sources = {
        chunk["source"]
        for chunk in retrieved.values()
    }

    citations = result.get("policy_sources") or []

    cited_sources = {
        citation["source"]
        for citation in citations
    }

    expected_source = expected["expected_source"]

    expected_status = expected["policy_status"]

    actual_status = result.get("policy_status")

    policy_required = expected_status != "not_needed"

    completed = result["status"] == "completed"

    retrieval_successful = bool(retrieved)

    # Check whether the expected document was retrieved
    retrieval_hit = (
        expected_source in retrieved_sources
        if expected_source
        else None
    )

    # Check whether the expected document was actually cited
    expected_source_cited = (
        expected_source in cited_sources
        if expected_source
        else None
    )

    policy_status_correct = (
        completed
        and actual_status == expected_status
    )

    # Independently validate citations against tool history
    citations_valid = None

    if completed and actual_status == "grounded":

        try:

            validate_grounding(
                result,
                history,
                policy_required=policy_required
            )

            citations_valid = True

        except (ValueError, TypeError, KeyError):

            citations_valid = False

    # Check the deterministic unsupported-policy response
    unsupported_policy_passed = None

    if expected_status == "cannot_confirm":

        unsupported_policy_passed = (
            completed
            and retrieval_successful
            and actual_status == "cannot_confirm"
            and result.get("reply") == CANNOT_CONFIRM_REPLY
            and not citations
        )

    # Policy-specific evaluation
    if expected_status == "grounded":

        policy_check_passed = (
            policy_status_correct
            and retrieval_hit is True
            and expected_source_cited is True
            and citations_valid is True
        )

    elif expected_status == "cannot_confirm":

        policy_check_passed = unsupported_policy_passed

    else:

        policy_check_passed = (
            policy_status_correct
            and not citations
        )

    rag_pass = (
        evaluation["passed"]
        and policy_check_passed
    )

    evaluation.update({
        "policy_required": policy_required,

        "expected_policy_status": expected_status,
        "actual_policy_status": actual_status,
        "policy_status_correct": policy_status_correct,

        "expected_source": expected_source,
        "retrieval_successful": retrieval_successful,
        "retrieval_hit": retrieval_hit,

        "retrieved_sources": sorted(retrieved_sources),
        "cited_sources": sorted(cited_sources),
        "expected_source_cited": expected_source_cited,

        "policy_sources": citations,
        "citations_valid": citations_valid,

        "unsupported_policy_passed": (
            unsupported_policy_passed
        ),

        "required_tool_coverage": (
            not evaluation["missing_tools"]
        ),

        "policy_check_passed": policy_check_passed,
        "rag_pass": rag_pass,

        # Must be completed by a human reviewer
        "manual_grounding_review": None,
    })

    return evaluation


# ==========================================
# 4. DISPLAY INDIVIDUAL RESULTS
# ==========================================

def display_rag_evaluation(item):

    print("\n" + "=" * 65)

    print(f"TICKET: {item['ticket_id']}")
    print(f"Subject: {item['subject']}")
    print(f"Status: {item['status']}")

    print(f"\nExpected category: {item['expected_category']}")
    print(f"Predicted category: {item['predicted_category']}")

    print("\nTools executed:")

    for entry in item["tool_history"]:

        print(
            f"- {entry['tool']} "
            f"({entry['status']})"
        )

    print("\nRetrieved policy chunks:")

    retrieved = get_retrieved_sources(
        item["tool_history"]
    )

    for chunk in retrieved.values():

        score = chunk.get("similarity")

        score_text = (
            f"{score:.4f}"
            if isinstance(score, (int, float))
            else "N/A"
        )

        print(
            f"- {chunk['chunk_id']} "
            f"| similarity={score_text}"
        )

    if not retrieved:
        print("- None")

    print("\nDrafted reply:")
    print(item["reply"] or "No reply generated.")

    print(
        f"\nPolicy status: "
        f"{item['actual_policy_status']}"
    )

    print("\nPolicy citations:")

    for citation in item["policy_sources"]:

        print(f"- {citation['source']}")
        print(f"  Chunk: {citation['chunk_id']}")
        print(f"  Claim: {citation['claim']}")
        print(f"  Evidence: {citation['evidence']}")

    if not item["policy_sources"]:
        print("- None")

    print(f"\nExpected source: {item['expected_source']}")

    print(f"Retrieval hit: {item['retrieval_hit']}")
    print(f"Citations valid: {item['citations_valid']}")

    if item["missing_tools"]:
        print(f"Missing tools: {item['missing_tools']}")

    if item["unexpected_tools"]:
        print(f"Unexpected tools: {item['unexpected_tools']}")

    if item["error"]:
        print(f"Error: {item['error']}")

    print(
        "\nAUTOMATED RESULT:",
        "PASS" if item["rag_pass"] else "FAIL"
    )


# ==========================================
# 5. CALCULATE RAG METRICS
# ==========================================

def rate(items, field):
    """Return percentage, or None if not applicable."""

    if not items:
        return None

    return round(
        sum(item[field] is True for item in items)
        / len(items) * 100,
        2
    )


def calculate_rag_metrics(evaluations):

    # Preserve original Week 2 metric definitions
    metrics = calculate_metrics(evaluations)

    required_policy_tickets = [
        item for item in evaluations
        if item["policy_required"]
    ]

    expected_grounded_tickets = [
        item for item in evaluations
        if item["expected_policy_status"] == "grounded"
    ]

    actual_grounded_replies = [
        item for item in evaluations
        if item["completed"]
        and item["actual_policy_status"] == "grounded"
    ]

    unsupported_tickets = [
        item for item in evaluations
        if item["expected_policy_status"] == "cannot_confirm"
    ]

    metrics.update({

        "required_tool_coverage_rate": rate(
            evaluations,
            "required_tool_coverage"
        ),

        "policy_status_accuracy": rate(
            evaluations,
            "policy_status_correct"
        ),

        "policy_retrieval_execution_rate": rate(
            required_policy_tickets,
            "retrieval_successful"
        ),

        "retrieval_hit_rate": rate(
            expected_grounded_tickets,
            "retrieval_hit"
        ),

        "expected_source_citation_rate": rate(
            expected_grounded_tickets,
            "expected_source_cited"
        ),

        "citation_validation_rate": rate(
            actual_grounded_replies,
            "citations_valid"
        ),

        "unsupported_policy_success_rate": rate(
            unsupported_tickets,
            "unsupported_policy_passed"
        ),

        "automated_rag_pass_rate": rate(
            evaluations,
            "rag_pass"
        ),

        "policy_tickets": len(required_policy_tickets),

        "expected_grounded_tickets": len(
            expected_grounded_tickets
        ),

        "grounded_replies": len(actual_grounded_replies),

        "unsupported_policy_tests": len(
            unsupported_tickets
        ),

        "manual_grounding_accuracy": None,
    })

    return metrics


# ==========================================
# 6. DISPLAY SUMMARY
# ==========================================

def display_summary(metrics, evaluations, cache_result):

    print("\n" + "=" * 65)
    print("TICKETPILOT — WEEK 3 RAG EVALUATION")
    print("=" * 65)

    for name, value in metrics.items():

        label = name.replace("_", " ").title()

        if value is None:

            value = "N/A"

        elif name.endswith((
            "_rate",
            "_accuracy"
        )):

            value = f"{value:.2f}%"

        print(f"{label:38}: {value}")

    print(
        "\nCache reuse:",
        "PASS"
        if cache_result["cache_reuse_passed"]
        else "FAIL"
    )

    print(
        "Document embedding calls during ticket evaluation:",
        cache_result["document_embedding_calls_during_evaluation"]
    )

    failed = [
        item["ticket_id"]
        for item in evaluations
        if not item["rag_pass"]
    ]

    print("\nFailed tickets:", failed or "None")

    print(
        "Manual semantic grounding review: PENDING"
    )


# ==========================================
# 7. APPLICATION ENTRY POINT
# ==========================================

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--version",
        required=True,
        help="Evaluation version, e.g. rag_v1"
    )

    parser.add_argument(
        "--ticket",
        nargs="+",
        help="Optional ticket IDs"
    )

    args = parser.parse_args()

    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.version):
        parser.error("Invalid evaluation version.")

    EVALUATION_DIR.mkdir(exist_ok=True)

    report_path = (
        EVALUATION_DIR / f"{args.version}.json"
    )

    if report_path.exists():
        parser.error("Evaluation version already exists.")

    configure_logging()

    load_dotenv(BASE_DIR / ".env")

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing.")

    client = genai.Client(api_key=api_key)

    tickets, expected = prepare_dataset()

    if args.ticket:

        selected_ids = set(args.ticket)

        tickets = [
            ticket for ticket in tickets
            if ticket["ticket_id"] in selected_ids
        ]

        found_ids = {
            ticket["ticket_id"] for ticket in tickets
        }

        if found_ids != selected_ids:

            parser.error(
                f"Unknown ticket IDs: "
                f"{selected_ids - found_ids}"
            )

    if not tickets:
        parser.error("No tickets selected.")

    # Warm the cache and verify reuse
    cache_result = verify_embedding_cache()

    evaluations = []

    # Monitor document embedding calls during the live run
    with patch.object(
        embeddings,
        "generate_embedding",
        wraps=embeddings.generate_embedding
    ) as tracked_embedding:

        for ticket in tickets:

            try:

                result = run_agent(
                    client,
                    ticket
                )

            except Exception as error:

                result = failure_result(error)

            evaluation = evaluate_rag_ticket(
                ticket,
                result,
                expected[ticket["ticket_id"]]
            )

            evaluations.append(evaluation)

            display_rag_evaluation(evaluation)

        cache_result[
            "document_embedding_calls_during_evaluation"
        ] = tracked_embedding.call_count

    metrics = calculate_rag_metrics(evaluations)

    # Calculate comparable metrics for the original 12 tickets
    original_evaluations = [
        item for item in evaluations
        if item["ticket_id"] not in {
            "T013", "T014", "T015"
        }
    ]

    original_metrics = (
        calculate_rag_metrics(original_evaluations)
        if original_evaluations
        else None
    )

    report = {
        "version": args.version,

        "model": MODEL_NAME,

        "embedding_model": embeddings.EMBEDDING_MODEL,

        "embedding_dimensions": embeddings.EMBEDDING_DIM,

        "evaluated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "system_prompt_sha256": hashlib.sha256(
            SYSTEM_PROMPT.encode("utf-8")
        ).hexdigest(),

        "cache_verification": cache_result,

        "metrics": metrics,

        "original_ticket_metrics": original_metrics,

        "evaluations": evaluations,
    }

    with report_path.open(
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            report,
            file,
            indent=4,
            ensure_ascii=False
        )

    display_summary(
        metrics,
        evaluations,
        cache_result
    )

    print(f"\nEvaluation report saved: {report_path}")


if __name__ == "__main__":
    main()
