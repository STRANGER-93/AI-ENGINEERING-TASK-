import argparse
import json
from pathlib import Path


# ==========================================
# 1. LOAD EVALUATION REPORT
# ==========================================

def load_report(path):

    with open(path, "r", encoding="utf-8") as file:
        report = json.load(file)

    if not report.get("results"):
        raise ValueError(
            f"Missing evaluation results: {path}"
        )

    if "summary" not in report:
        raise ValueError(
            f"Missing evaluation summary: {path}"
        )

    return report


# ==========================================
# 2. INDEX TICKETS
# ==========================================

def index_results(report):

    rows = report["results"]

    indexed = {
        row["ticket_id"]: row
        for row in rows
    }

    if len(indexed) != len(rows):
        raise ValueError(
            "Duplicate ticket IDs detected."
        )

    return indexed


# ==========================================
# 3. VERIFY COMPARABILITY
# ==========================================

def validate_reports(before, after):

    old_rows = index_results(before)
    new_rows = index_results(after)

    if set(old_rows) != set(new_rows):
        raise ValueError(
            "Reports contain different ticket IDs."
        )

    for ticket_id, old in old_rows.items():

        new = new_rows[ticket_id]

        if old["expected"] != new["expected"]:
            raise ValueError(
                f"Ground truth changed: {ticket_id}"
            )

        if old["subject"] != new["subject"]:
            raise ValueError(
                f"Ticket subject changed: {ticket_id}"
            )


# ==========================================
# 4. COMPARE METRICS
# ==========================================

def compare_metrics(before, after):

    old = before["summary"]
    new = after["summary"]

    comparisons = {}

    for name, old_metric in old["metrics"].items():

        new_metric = new["metrics"][name]

        if old_metric["total"] != new_metric["total"]:
            raise ValueError(
                f"Metric denominator changed: {name}"
            )

        previous = old_metric["percentage"]
        current = new_metric["percentage"]

        if previous is None or current is None:
            continue

        comparisons[name] = {
            "before": previous,
            "after": current,
            "change": round(
                current - previous, 2
            ),
        }

    previous = old["overall_pass_rate"]
    current = new["overall_pass_rate"]

    comparisons["overall_pass_rate"] = {
        "before": previous,
        "after": current,
        "change": round(current - previous, 2),
    }

    return comparisons


# ==========================================
# 5. IDENTIFY TICKET CHANGES
# ==========================================

def compare_tickets(before, after):

    old_rows = index_results(before)
    new_rows = index_results(after)

    changes = {
        "improved": [],
        "regressed": [],
        "still_failing": [],
        "still_passing": [],
    }

    for ticket_id, old in old_rows.items():

        new = new_rows[ticket_id]

        details = {
            "ticket_id": ticket_id,
            "subject": old["subject"],
            "previous_failures": old["failed_checks"],
            "current_failures": new["failed_checks"],
        }

        if not old["passed"] and new["passed"]:
            changes["improved"].append(details)

        elif old["passed"] and not new["passed"]:
            changes["regressed"].append(details)

        elif not old["passed"] and not new["passed"]:
            changes["still_failing"].append(details)

        else:
            changes["still_passing"].append(details)

    return changes


# ==========================================
# 6. GENERATE COMPARISON REPORT
# ==========================================

def build_comparison(before, after):

    validate_reports(before, after)

    old_latency = before["summary"][
        "average_latency_ms"
    ]

    new_latency = after["summary"][
        "average_latency_ms"
    ]

    return {
        "metrics": compare_metrics(before, after),

        "tickets": compare_tickets(before, after),

        "latency": {
            "before_ms": old_latency,
            "after_ms": new_latency,

            "change_ms": round(
                new_latency - old_latency,
                2
            ),

            "change_percent": (
                round(
                    (new_latency - old_latency)
                    / old_latency * 100,
                    2
                )
                if old_latency else None
            ),
        },
    }


# ==========================================
# 7. DISPLAY COMPARISON
# ==========================================

def print_comparison(report):

    print("\n" + "=" * 70)
    print("TICKETPILOT - EVALUATION COMPARISON")
    print("=" * 70)

    print(
        f"{'Metric':<25}"
        f"{'Before':>12}"
        f"{'After':>12}"
        f"{'Change (pp)':>15}"
    )

    print("-" * 70)

    for name, metric in report["metrics"].items():

        label = name.replace("_", " ").title()

        print(
            f"{label:<25}"
            f"{metric['before']:>11.2f}%"
            f"{metric['after']:>11.2f}%"
            f"{metric['change']:>+15.2f}"
        )

    print("\n" + "=" * 70)
    print("TICKET-LEVEL ANALYSIS")
    print("=" * 70)

    for group, tickets in report["tickets"].items():

        label = group.replace("_", " ").title()

        print(f"\n{label}: {len(tickets)}")

        if group != "still_passing":

            for ticket in tickets:

                print(
                    f"  {ticket['ticket_id']} | "
                    f"{ticket['subject']}"
                )

                if ticket["current_failures"]:

                    print(
                        "    Failed checks:",
                        ", ".join(
                            ticket["current_failures"]
                        )
                    )

    latency = report["latency"]

    print("\n" + "=" * 70)
    print("LATENCY COMPARISON")
    print("=" * 70)

    print(
        f"Before: {latency['before_ms'] / 1000:.2f}s"
    )

    print(
        f"After:  {latency['after_ms'] / 1000:.2f}s"
    )

    if latency["change_percent"] is not None:

        print(
            f"Change: "
            f"{latency['change_percent']:+.2f}%"
        )

    print("=" * 70)


# ==========================================
# 8. MAIN ENTRY POINT
# ==========================================

def main():

    parser = argparse.ArgumentParser(
        description="Compare TicketPilot evaluations."
    )

    parser.add_argument(
        "--before",
        type=Path,
        required=True
    )

    parser.add_argument(
        "--after",
        type=Path,
        required=True
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=None
    )

    args = parser.parse_args()

    before = load_report(args.before)
    after = load_report(args.after)

    report = build_comparison(before, after)

    print_comparison(report)

    if args.output:

        args.output.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        with open(
            args.output,
            "x",
            encoding="utf-8"
        ) as file:

            json.dump(
                report,
                file,
                indent=4,
                ensure_ascii=False
            )

        print(f"\nReport saved to: {args.output}")


if __name__ == "__main__":
    main()