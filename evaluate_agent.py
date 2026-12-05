
import os
import json
import argparse
import hashlib

from pathlib import Path
from datetime import datetime, timezone

from dotenv import load_dotenv
from google import genai

from main import run_agent, MODEL_NAME
from ticket_loader import load_tickets
from agent_safety import configure_logging, logger
from prompts import SYSTEM_PROMPT


# ==================================================
# 1. FILE CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).parent

EXPECTED_RESULTS_FILE = (
    BASE_DIR / "expected_results.json"
)

EVALUATION_DIR = BASE_DIR / "evaluations"


# ==================================================
# 2. LOAD EXPECTED RESULTS
# ==================================================

def load_expected_results():

    with open(
        EXPECTED_RESULTS_FILE,
        "r",
        encoding="utf-8"
    ) as file:

        return json.load(file)


# ==================================================
# 3. EVALUATE INDIVIDUAL TICKET
# ==================================================

def evaluate_ticket(ticket, result, expected):

    successful_tools = {
        entry["tool"]

        for entry in result["tool_history"]

        if entry["status"] in {
            "success",
            "cached"
        }
    }

    requested_tools = {
        entry["tool"]
        for entry in result["tool_history"]
    }

    expected_tools = set(expected["tools"])

    completed = result["status"] == "completed"

    category_correct = (
        completed
        and result["category"] == expected["category"]
    )

    missing_tools = (
        expected_tools - successful_tools
    )

    unexpected_tools = (
        requested_tools - expected_tools
    )

    tool_errors = [
        entry

        for entry in result["tool_history"]

        if entry["status"] == "error"
    ]

    tool_selection_correct = (
        not missing_tools
        and not unexpected_tools
        and not tool_errors
    )

    duplicate_calls = sum(
        entry["status"] == "cached"

        for entry in result["tool_history"]
    )

    passed = (
        completed
        and category_correct
        and tool_selection_correct
    )

    return {
        "ticket_id": ticket["ticket_id"],
        "subject": ticket["subject"],
        "body": ticket["body"],
        "order_id": ticket["order_id"],

        "status": result["status"],

        "expected_category": expected["category"],
        "predicted_category": result["category"],
        "category_correct": category_correct,

        "expected_tools": sorted(expected_tools),
        "requested_tools": sorted(requested_tools),
        "successful_tools": sorted(successful_tools),

        "missing_tools": sorted(missing_tools),
        "unexpected_tools": sorted(unexpected_tools),

        "tool_selection_correct": tool_selection_correct,
        "tool_error_count": len(tool_errors),
        "duplicate_calls": duplicate_calls,

        "completed": completed,
        "passed": passed,

        "tool_rounds": result["tool_rounds"],
        "model_requests": result["model_requests"],
        "tool_requests": result["tool_requests"],
        "tool_executions": result["tool_executions"],

        "reply": result["reply"],
        "error": result.get("error"),

        "tool_history": result["tool_history"]
    }


# ==================================================
# 4. PRINT INDIVIDUAL EVALUATION
# ==================================================

def display_evaluation(evaluation):

    print("\n" + "-" * 65)

    print(
        f"Ticket: {evaluation['ticket_id']} | "
        f"{evaluation['subject']}"
    )

    print(
        f"Expected category  : "
        f"{evaluation['expected_category']}"
    )

    print(
        f"Predicted category : "
        f"{evaluation['predicted_category']}"
    )

    print(
        f"Category correct   : "
        f"{evaluation['category_correct']}"
    )

    print(
        f"Tool selection     : "
        f"{evaluation['tool_selection_correct']}"
    )

    print(
        f"Missing tools      : "
        f"{evaluation['missing_tools']}"
    )

    print(
        f"Unexpected tools   : "
        f"{evaluation['unexpected_tools']}"
    )

    print(
        f"Duplicate calls    : "
        f"{evaluation['duplicate_calls']}"
    )

    print(
        f"Status             : "
        f"{evaluation['status']}"
    )

    print("\nDrafted reply:")

    print(
        evaluation["reply"]
        or "No reply generated."
    )

    if evaluation["error"]:

        print(f"\nError: {evaluation['error']}")

    print(
        "\nRESULT:",
        "PASS" if evaluation["passed"] else "FAIL"
    )


# ==================================================
# 5. CALCULATE PERFORMANCE METRICS
# ==================================================

def calculate_metrics(evaluations):

    total = len(evaluations)

    if total == 0:
        raise ValueError("No tickets were evaluated.")

    completed = sum(
        item["completed"]
        for item in evaluations
    )

    correct_categories = sum(
        item["category_correct"]
        for item in evaluations
    )

    correct_tool_selections = sum(
        item["tool_selection_correct"]
        for item in evaluations
    )

    passed = sum(
        item["passed"]
        for item in evaluations
    )

    def percentage(count):

        return round(
            count / total * 100,
            2
        )

    return {
        "total_tickets": total,

        "completed_tickets": completed,

        "failed_tickets": total - completed,

        "completion_rate": percentage(completed),

        "correct_categories": correct_categories,

        "classification_accuracy": percentage(
            correct_categories
        ),

        "correct_tool_selections": (
            correct_tool_selections
        ),

        "tool_selection_accuracy": percentage(
            correct_tool_selections
        ),

        "passed_tickets": passed,

        "overall_pass_rate": percentage(passed),

        "total_model_requests": sum(
            item["model_requests"]
            for item in evaluations
        ),

        "total_tool_requests": sum(
            item["tool_requests"]
            for item in evaluations
        ),

        "total_tool_executions": sum(
            item["tool_executions"]
            for item in evaluations
        ),

        "total_duplicate_calls": sum(
            item["duplicate_calls"]
            for item in evaluations
        ),

        "total_tool_errors": sum(
            item["tool_error_count"]
            for item in evaluations
        ),

        "average_tool_rounds": round(
            sum(
                item["tool_rounds"]
                for item in evaluations
            ) / total,
            2
        )
    }


# ==================================================
# 6. PRINT FINAL REPORT
# ==================================================

def display_summary(metrics, evaluations):

    print("\n" + "=" * 65)

    print("AGENT EVALUATION SUMMARY")

    print("=" * 65)

    print(
        f"Total tickets            : "
        f"{metrics['total_tickets']}"
    )

    print(
        f"Completed tickets        : "
        f"{metrics['completed_tickets']}"
    )

    print(
        f"Completion rate          : "
        f"{metrics['completion_rate']}%"
    )

    print(
        f"Classification accuracy  : "
        f"{metrics['classification_accuracy']}%"
    )

    print(
        f"Tool selection accuracy  : "
        f"{metrics['tool_selection_accuracy']}%"
    )

    print(
        f"Overall pass rate        : "
        f"{metrics['overall_pass_rate']}%"
    )

    print(
        f"Model requests           : "
        f"{metrics['total_model_requests']}"
    )

    print(
        f"Tool requests            : "
        f"{metrics['total_tool_requests']}"
    )

    print(
        f"Tool executions          : "
        f"{metrics['total_tool_executions']}"
    )

    print(
        f"Duplicate calls          : "
        f"{metrics['total_duplicate_calls']}"
    )

    print(
        f"Tool errors              : "
        f"{metrics['total_tool_errors']}"
    )

    print(
        f"Average tool rounds      : "
        f"{metrics['average_tool_rounds']}"
    )

    failed_tickets = [
        item

        for item in evaluations

        if not item["passed"]
    ]

    print("\n========== FAILED EVALUATIONS ==========")

    if not failed_tickets:

        print("No automated evaluation failures.")

    for item in failed_tickets:

        print(
            f"\n{item['ticket_id']} - "
            f"{item['subject']}"
        )

        print(f"Status: {item['status']}")

        print(
            f"Expected: {item['expected_category']}"
        )

        print(
            f"Predicted: {item['predicted_category']}"
        )

        print(f"Missing tools: {item['missing_tools']}")

        print(
            f"Unexpected tools: "
            f"{item['unexpected_tools']}"
        )

        print(f"Tool errors: {item['tool_error_count']}")


# ==================================================
# 7. SAVE EVALUATION REPORT
# ==================================================

def save_report(version, metrics, evaluations):

    EVALUATION_DIR.mkdir(exist_ok=True)

    report = {
        "version": version,

        "model": MODEL_NAME,

        "evaluated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "system_prompt_sha256": hashlib.sha256(
            SYSTEM_PROMPT.encode("utf-8")
        ).hexdigest(),

        "metrics": metrics,

        "evaluations": evaluations
    }

    file_path = (
        EVALUATION_DIR / f"{version}.json"
    )

    if file_path.exists():

        raise FileExistsError(
            f"{file_path.name} already exists. "
            "Use a different version name."
        )

    with open(
        file_path,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            report,
            file,
            indent=4,
            ensure_ascii=False
        )

    print(f"\nEvaluation saved to: {file_path}")


# ==================================================
# 8. HANDLE UNEXPECTED TICKET FAILURES
# ==================================================

def failure_result(error):

    return {
        "status": "unexpected_error",
        "category": None,
        "reply": None,
        "error": str(error),
        "tool_rounds": 0,
        "model_requests": 0,
        "tool_requests": 0,
        "tool_executions": 0,
        "tool_history": []
    }


# ==================================================
# 9. APPLICATION ENTRY POINT
# ==================================================

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--version",
        required=True,
        help="Evaluation version, such as baseline_v1"
    )

    parser.add_argument(
        "--ticket",
        nargs="+",
        help="Optional ticket IDs to evaluate"
    )

    args = parser.parse_args()

    # Prevent invalid output filenames
    if not args.version.replace(
        "_", ""
    ).replace("-", "").isalnum():

        parser.error(
            "Version must contain letters, numbers, "
            "underscores or hyphens."
        )

    report_path = (
        EVALUATION_DIR / f"{args.version}.json"
    )

    if report_path.exists():

        parser.error(
            "This evaluation version already exists."
        )

    configure_logging()

    load_dotenv()

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:

        raise ValueError(
            "GEMINI_API_KEY is missing."
        )

    tickets = load_tickets()

    expected_results = load_expected_results()

    if args.ticket:

        selected_ids = set(args.ticket)

        tickets = [
            ticket

            for ticket in tickets

            if ticket["ticket_id"] in selected_ids
        ]

        found_ids = {
            ticket["ticket_id"]
            for ticket in tickets
        }

        if found_ids != selected_ids:

            raise ValueError(
                f"Unknown ticket IDs: "
                f"{selected_ids - found_ids}"
            )

    if not tickets:

        raise ValueError("No tickets selected.")

    # Validate evaluation coverage
    for ticket in tickets:

        if ticket["ticket_id"] not in expected_results:

            raise ValueError(
                f"Missing expected result for "
                f"{ticket['ticket_id']}"
            )

    client = genai.Client(api_key=api_key)

    evaluations = []

    print("\n========== AGENT EVALUATION ==========")

    print(f"Version: {args.version}")
    print(f"Model: {MODEL_NAME}")
    print(f"Tickets: {len(tickets)}")

    for ticket in tickets:

        try:

            result = run_agent(
                client,
                ticket
            )

        except Exception as error:

            logger.exception(
                "Unexpected evaluation failure."
            )

            result = failure_result(error)

        evaluation = evaluate_ticket(
            ticket,
            result,
            expected_results[ticket["ticket_id"]]
        )

        evaluations.append(evaluation)

        display_evaluation(evaluation)

    metrics = calculate_metrics(evaluations)

    display_summary(
        metrics,
        evaluations
    )

    save_report(
        args.version,
        metrics,
        evaluations
    )


if __name__ == "__main__":
    main()
