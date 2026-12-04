
import json
from pathlib import Path


# Path to the support ticket dataset
TICKETS_FILE = Path(__file__).parent / "tickets.json"


def load_tickets() -> list[dict]:
    """Load and validate support tickets from the JSON file."""

    # Deserialize JSON into Python objects
    with open(TICKETS_FILE, "r", encoding="utf-8") as file:
        tickets = json.load(file)

    # Validate the overall dataset structure
    if not isinstance(tickets, list):
        raise ValueError("Ticket dataset must be a list.")

    required_fields = {
        "ticket_id",
        "subject",
        "body",
        "customer_email",
        "order_id"
    }

    seen_ids = set()

    # Validate individual tickets
    for ticket in tickets:

        if not isinstance(ticket, dict):
            raise ValueError("Each ticket must be a dictionary.")

        missing_fields = required_fields - ticket.keys()

        if missing_fields:
            raise ValueError(f"Missing fields: {missing_fields}")

        # Validate required text fields
        for field in required_fields - {"order_id"}:
            if not isinstance(ticket[field], str) or not ticket[field].strip():
                raise ValueError(f"Invalid value for {field}")

        # Order ID can be a string or None
        order_id = ticket["order_id"]

        if order_id is not None:
            if not isinstance(order_id, str) or not order_id.strip():
                raise ValueError("Invalid order ID.")

        # Prevent duplicate ticket IDs
        ticket_id = ticket["ticket_id"]

        if ticket_id in seen_ids:
            raise ValueError(f"Duplicate ticket ID: {ticket_id}")

        seen_ids.add(ticket_id)

    return tickets


def display_tickets(tickets: list[dict]) -> None:
    """Display all loaded support tickets."""

    print("\n========== SUPPORT TICKETS ==========")
    print(f"Total tickets: {len(tickets)}")

    for ticket in tickets:
        print("\n" + "=" * 60)
        print(f"Ticket ID : {ticket['ticket_id']}")
        print(f"Subject   : {ticket['subject']}")
        print(f"Body      : {ticket['body']}")
        print(f"Email     : {ticket['customer_email']}")
        print(f"Order ID  : {ticket['order_id'] or 'Not provided'}")

    print("\n========== ALL TICKETS LOADED ==========")


# Execute only when this file is run directly
if __name__ == "__main__":
    tickets = load_tickets()
    display_tickets(tickets)
