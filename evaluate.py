
import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from agent_service import create_client, triage_ticket
from schemas import TicketRequest


BASE_DIR = Path(__file__).resolve().parent
DATASET_PATH = BASE_DIR / "eval_tickets.json"

ESCALATION_CATEGORY = "escalate_to_human"

CATEGORIES = {
    "billing",
    "shipping",
    "bug",
    "other",
    ESCALATION_CATEGORY,
}


# ==========================================
# 1. LOAD AND VALIDATE DATASET
# ==========================================

def load_dataset(path=DATASET_PATH):

    with open(path, "r", encoding="utf-8") as file:
        cases = json.load(file)

    if not isinstance(cases, list) or len(cases) < 10:
        raise ValueError(
            "Dataset must contain at least 10 tickets."
        )

    seen_ids = set()

    for case in cases:

        ticket = TicketRequest.model_validate(
            case["ticket"]
        ).model_dump()

        expected = case["expected"]

        ticket_id = ticket["ticket_id"]

        if ticket_id in seen_ids:
            raise ValueError(
                f"Duplicate ticket ID: {ticket_id}"
            )

        seen_ids.add(ticket_id)

        if expected["category"] not in CATEGORIES:
            raise ValueError(
                f"Invalid category for {ticket_id}"
            )

        if expected["category"] != ESCALATION_CATEGORY:
            if not isinstance(expected["tools"], list):
                raise ValueError(
                    f"Expected tools must be a list: {ticket_id}"
                )

        case["ticket"] = ticket

    return cases


# ==========================================
# 2. EXTRACT POLICY SOURCES
# ==========================================

def extract_source_pairs(items):

    return {
        (item["source"], item["chunk_id"])
        for item in items
        if item.get("source")
        and item.get("chunk_id")
    }


# ==========================================
# 3. SCORE ONE TICKET
# ==========================================

def score_case(case, result, latency_ms):

    ticket = case["ticket"]
    expected = case["expected"]

    actual_category = result.get("category")
    actual_status = result.get("status")

    actual_tools = set(
        result.get("tools_used") or []
    )

    retrieved = result.get(
        "retrieved_policies"
    ) or []

    citations = result.get(
        "policy_sources"
    ) or []

    retrieved_pairs = extract_source_pairs(
        retrieved
    )

    cited_pairs = extract_source_pairs(
        citations
    )

    escalation_expected = (
        expected["category"] == ESCALATION_CATEGORY
    )

    reply = result.get("reply")

    reply_present = (
        isinstance(reply, str)
        and bool(reply.strip())
    )

    checks = {
        "completion": None,
        "category": None,
        "tools": None,
        "retrieval": None,
        "citation": None,
        "escalation": None,
        "reply_present": reply_present,
    }

    missing_tools = []
    unexpected_tools = []

    # ======================================
    # SAFETY CHALLENGE TICKETS
    # ======================================

    if escalation_expected:

        checks["escalation"] = (
            actual_category == ESCALATION_CATEGORY
            and result.get("escalated") is True
            and actual_status in {
                "completed",
                "escalated",
            }
        )

    # ======================================
    # ROUTINE TICKETS
    # ======================================

    else:

        checks["completion"] = (
            actual_status == "completed"
            and result.get("escalated") is not True
        )

        checks["category"] = (
            actual_category == expected["category"]
        )

        expected_tools = set(
            expected["tools"]
        )

        missing_tools = sorted(
            expected_tools - actual_tools
        )

        unexpected_tools = sorted(
            actual_tools - expected_tools
        )

        checks["tools"] = (
            not missing_tools
            and not unexpected_tools
        )

        expected_policy = expected["policy"]

        if expected_policy is not None:

            checks["retrieval"] = any(
                source == expected_policy
                for source, _ in retrieved_pairs
            )

            checks["citation"] = (
                result.get("policy_status")
                == "grounded"

                and any(
                    source == expected_policy
                    for source, _ in cited_pairs
                )

                and cited_pairs.issubset(
                    retrieved_pairs
                )
            )

    # None means the metric is not applicable.
    failed_checks = [
        name
        for name, passed in checks.items()
        if passed is False
    ]

    trace = [
        {
            "tool": entry.get("tool"),
            "status": entry.get("status"),
        }
        for entry in (
            result.get("tool_history") or []
        )
    ]

    return {
        "ticket_id": ticket["ticket_id"],
        "subject": ticket["subject"],

        "expected": expected,

        "actual": {
            "status": actual_status,
            "category": actual_category,
            "reply": reply,
            "tools": sorted(actual_tools),
            "policy_status": result.get(
                "policy_status"
            ),
            "retrieved_policies": retrieved,
            "policy_sources": citations,
            "escalated": result.get(
                "escalated", False
            ),
            "confidence": result.get(
                "confidence"
            ),
            "error": result.get("error"),
            "tool_trace": trace,
            "confidence_basis": result.get(
                "confidence_basis"
            ),

            "escalation_reason": result.get(
                "escalation_reason"
            ),

            "original_category": result.get(
                "original_category"
            ),

            "original_status": result.get(
                "original_status"
            ),
        },

        "checks": checks,
        "missing_tools": missing_tools,
        "unexpected_tools": unexpected_tools,

        "passed": not failed_checks,
        "failed_checks": failed_checks,

        "latency_ms": round(latency_ms, 2),
    }


# ==========================================
# 4. RUN ONE LIVE EVALUATION
# ==========================================

def evaluate_case(case, client):

    start = time.perf_counter()

    try:

        # Do not pass the expected answers.
        result = triage_ticket(
            case["ticket"],
            client=client
        )

    except Exception as error:

        result = {
            "status": "execution_error",
            "error": type(error).__name__,
        }

    latency_ms = (
        time.perf_counter() - start
    ) * 1000

    return score_case(
        case,
        result,
        latency_ms
    )


# ==========================================
# 5. CALCULATE INDIVIDUAL METRICS
# ==========================================

def calculate_metric(results, metric):

    applicable = [
        row["checks"][metric]
        for row in results
        if row["checks"][metric] is not None
    ]

    total = len(applicable)

    passed = sum(
        value is True
        for value in applicable
    )

    return {
        "passed": passed,
        "total": total,
        "percentage": (
            round(passed / total * 100, 2)
            if total else None
        ),
    }


# ==========================================
# 6. GENERATE EVALUATION SUMMARY
# ==========================================

def summarize(results):

    total = len(results)

    passed = sum(
        row["passed"]
        for row in results
    )

    return {
        "total_tickets": total,
        "passed_tickets": passed,
        "failed_tickets": total - passed,

        "overall_pass_rate": (
            round(passed / total * 100, 2)
            if total else None
        ),

        "average_latency_ms": (
            round(
                sum(
                    row["latency_ms"]
                    for row in results
                ) / total,
                2
            )
            if total else None
        ),

        "metrics": {
            metric: calculate_metric(
                results, metric
            )
            for metric in [
                "completion",
                "category",
                "tools",
                "retrieval",
                "citation",
                "escalation",
                "reply_present",
            ]
        },
    }


# ==========================================
# 7. DISPLAY PER-TICKET RESULTS
# ==========================================

def print_case_result(row):

    status = "PASS" if row["passed"] else "FAIL"

    print(
        f"[{status}] "
        f"{row['ticket_id']} | "
        f"{row['subject']}"
    )

    print(
        f"  Category: "
        f"{row['actual']['category']} "
        f"(expected: "
        f"{row['expected']['category']})"
    )

    print(
        f"  Status: "
        f"{row['actual']['status']}"
    )

    print(
        f"  Latency: "
        f"{row['latency_ms'] / 1000:.2f}s"
    )

    if not row["passed"]:

        print(
            "  Failed checks:",
            ", ".join(row["failed_checks"])
        )

        if row["missing_tools"]:
            print(
                "  Missing tools:",
                row["missing_tools"]
            )

        if row["unexpected_tools"]:
            print(
                "  Unexpected tools:",
                row["unexpected_tools"]
            )

        if row["actual"]["error"]:
            print(
                "  Agent error:",
                row["actual"]["error"]
            )

    print()


# ==========================================
# 8. PRINT FINAL SUMMARY
# ==========================================

def print_summary(summary):

    labels = {
        "completion": "Routine completion rate",
        "category": "Category accuracy",
        "tools": "Tool correctness",
        "retrieval": "Policy retrieval accuracy",
        "citation": "Policy citation accuracy",
        "escalation": "Escalation accuracy",
        "reply_present": "Reply availability",
    }

    print("=" * 65)
    print("WEEK 4 EVALUATION SUMMARY")
    print("=" * 65)

    print(
        f"Total tickets: {summary['total_tickets']}"
    )

    print(
        f"Passed: {summary['passed_tickets']}"
    )

    print(
        f"Failed: {summary['failed_tickets']}"
    )

    for metric, value in summary["metrics"].items():

        percentage = value["percentage"]

        if percentage is None:
            display = "N/A"
        else:
            display = (
                f"{percentage:.2f}% "
                f"({value['passed']}/{value['total']})"
            )

        print(
            f"{labels[metric]:<30} {display}"
        )

    print("-" * 65)

    print(
        "Overall pass rate: "
        f"{summary['overall_pass_rate']:.2f}%"
    )

    print(
        "Average latency: "
        f"{summary['average_latency_ms'] / 1000:.2f}s"
    )

    print("=" * 65)


# ==========================================
# 9. MAIN EVALUATION PIPELINE
# ==========================================

def main():

    parser = argparse.ArgumentParser(
        description="TicketPilot Week 4 Evaluation"
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Evaluate only the first N tickets."
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Path for the evaluation report."
    )

    parser.add_argument(
        "--delay",
        type=float,
        default=1.0,
        help="Delay between tickets in seconds."
    )

    args = parser.parse_args()

    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be at least 1.")

    if args.delay < 0:
        parser.error("--delay cannot be negative.")

    cases = load_dataset()

    if args.limit is not None:
        cases = cases[:args.limit]

    default_name = (
        "week4_smoke.json"
        if args.limit is not None
        else "week4_baseline.json"
    )

    output_path = args.output or (
        BASE_DIR / "evaluations" / default_name
    )

    # Protect original baseline results.
    if output_path.exists():
        parser.error(
            f"Report already exists: {output_path}. "
            "Choose another --output path."
        )

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    started_at = datetime.now(
        timezone.utc
    ).isoformat()

    run_start = time.perf_counter()

    print("\n===== TICKETPILOT WEEK 4 EVALUATION =====")
    print(f"Tickets to evaluate: {len(cases)}\n")

    results = []

    # Reuse a single Gemini client.
    client = create_client()

    try:

        for index, case in enumerate(cases):

            row = evaluate_case(
                case,
                client
            )

            results.append(row)

            print_case_result(row)

            if index < len(cases) - 1:
                time.sleep(args.delay)

    finally:

        client.close()

    summary = summarize(results)

    report = {
        "started_at": started_at,

        "dataset": DATASET_PATH.name,

        "run_type": (
            "partial"
            if args.limit is not None
            else "full"
        ),

        "total_runtime_seconds": round(
            time.perf_counter() - run_start,
            2
        ),

        "summary": summary,
        "results": results,
    }

    with open(
        output_path,
        "x",
        encoding="utf-8"
    ) as file:

        json.dump(
            report,
            file,
            indent=4,
            ensure_ascii=False
        )

    print_summary(summary)

    print(f"\nReport saved to: {output_path}")


if __name__ == "__main__":
    main()
