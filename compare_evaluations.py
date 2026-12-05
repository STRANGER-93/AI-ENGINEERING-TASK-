
import json
import argparse

from pathlib import Path


EVALUATION_DIR = (
    Path(__file__).parent / "evaluations"
)


def load_report(version):

    file_path = (
        EVALUATION_DIR / f"{version}.json"
    )

    with open(
        file_path,
        "r",
        encoding="utf-8"
    ) as file:

        return json.load(file)


def compare_reports(before, after):

    before_tickets = {
        item["ticket_id"]: item
        for item in before["evaluations"]
    }

    after_tickets = {
        item["ticket_id"]: item
        for item in after["evaluations"]
    }

    common_ids = sorted(
        before_tickets.keys()
        & after_tickets.keys()
    )

    if not common_ids:

        raise ValueError(
            "Reports have no common tickets."
        )

    improved = []
    regressed = []
    unchanged = []

    print("\n========== TICKET COMPARISON ==========\n")

    for ticket_id in common_ids:

        old = before_tickets[ticket_id]
        new = after_tickets[ticket_id]

        if not old["passed"] and new["passed"]:

            status = "IMPROVED"
            improved.append(ticket_id)

        elif old["passed"] and not new["passed"]:

            status = "REGRESSED"
            regressed.append(ticket_id)

        else:

            status = "UNCHANGED"
            unchanged.append(ticket_id)

        print(
            f"{ticket_id}: "
            f"{old['predicted_category']} -> "
            f"{new['predicted_category']} | "
            f"{status}"
        )

        if status != "UNCHANGED":

            print(
                f"  Missing tools before: "
                f"{old['missing_tools']}"
            )

            print(
                f"  Missing tools after : "
                f"{new['missing_tools']}"
            )

            print(
                f"  Extra tools before  : "
                f"{old['unexpected_tools']}"
            )

            print(
                f"  Extra tools after   : "
                f"{new['unexpected_tools']}"
            )

    print("\n========== METRIC COMPARISON ==========\n")

    metrics = {
        "completion_rate": "completed",

        "classification_accuracy": "category_correct",

        "tool_selection_accuracy": (
            "tool_selection_correct"
        ),

        "overall_pass_rate": "passed"
    }

    for metric, field in metrics.items():

        old_value = round(
            sum(
                before_tickets[ticket_id][field]

                for ticket_id in common_ids
            ) / len(common_ids) * 100,
            2
        )

        new_value = round(
            sum(
                after_tickets[ticket_id][field]

                for ticket_id in common_ids
            ) / len(common_ids) * 100,
            2
        )

        difference = new_value - old_value

        print(
            f"{metric:28} "
            f"{old_value:7.2f}% -> "
            f"{new_value:7.2f}% "
            f"({difference:+.2f} pp)"
        )

    print("\n========== IMPROVEMENT SUMMARY ==========")

    print(f"Compared tickets: {len(common_ids)}")
    print(f"Improved: {improved}")
    print(f"Regressed: {regressed}")
    print(f"Unchanged: {unchanged}")

    if before["model"] != after["model"]:

        print(
            "\n[WARNING] Different models were used."
        )

    if (
        before["system_prompt_sha256"]
        == after["system_prompt_sha256"]
    ):

        print(
            "\n[INFO] System prompt hashes match."
        )

    else:

        print(
            "\n[INFO] System prompt changed."
        )

    if improved:

        print(
            "\nObserved automated evaluation "
            "improvement."
        )

    else:

        print(
            "\nNo failed-to-passed improvement "
            "was observed."
        )


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--before",
        required=True
    )

    parser.add_argument(
        "--after",
        required=True
    )

    args = parser.parse_args()

    before = load_report(args.before)
    after = load_report(args.after)

    compare_reports(before, after)


if __name__ == "__main__":
    main()
