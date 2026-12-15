
import json

from agent_safety import configure_logging
from agent_service import triage_ticket


def main():

    configure_logging()

    ticket = {
        "ticket_id": "W4-001",
        "subject": "Refund processing time",
        "body": (
            "How long does it take to receive my money "
            "after a refund has been approved?"
        ),
        "customer_email": "customer@example.com",
        "order_id": None,
    }

    print("\n========== WEEK 4 SERVICE DEMO ==========\n")

    result = triage_ticket(ticket)

    # Exclude verbose internal execution data
    summary = {
        key: value
        for key, value in result.items()
        if key != "tool_history"
    }

    print("\n========== SERVICE RESULT ==========\n")

    print(
        json.dumps(
            summary,
            indent=4,
            ensure_ascii=False
        )
    )

    print("\n====================================")


if __name__ == "__main__":
    main()
