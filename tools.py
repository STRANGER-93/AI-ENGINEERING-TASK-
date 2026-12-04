
orders = {
    "A123": {
        "status": "Shipped",
        "customer": "Saksham"
    },
    "A124": {
        "status": "Processing",
        "customer": "Sumina"
    },
    "A125": {
        "status": "Delivered",
        "customer": "Shiva"
    },
    "A126": {
        "status": "Cancelled",
        "customer": "Ganesh"
    },
    "A127": {
        "status": "Pending",
        "customer": "Sarita"
    }
}

# Keywords arranged according to category priority

CATEGORY_KEYWORDS = {
    "billing": [
        "refund",
        "payment",
        "charged",
        "charge",
        "invoice",
        "billing",
        "credit card",
        "money back",
        "overcharged",
        "money",
    ],

    "bug": [
        "crash",
        "error",
        "freeze",
        "freezes",
        "frozen",
        "not working",
        "login issue",
        "unable to login",
        "broken",
        "glitch"
    ],

    "shipping": [
        "shipping",
        "shipment",
        "delivery",
        "delivered",
        "tracking",
        "track",
        "package",
        "shipped",
        "order status",
        "status of my order",
        "not arrived"
    ]
}

# Additional information required for refund decisions

REFUND_DATA = {
    "A123": {
        "payment_completed": True,
        "already_refunded": False,
        "days_since_delivery": None
    },

    "A124": {
        "payment_completed": True,
        "already_refunded": False,
        "days_since_delivery": None
    },

    "A125": {
        "payment_completed": True,
        "already_refunded": False,
        "days_since_delivery": 7
    },

    "A126": {
        "payment_completed": True,
        "already_refunded": False,
        "days_since_delivery": None
    },

    "A127": {
        "payment_completed": False,
        "already_refunded": False,
        "days_since_delivery": None
    }
}

REFUND_WINDOW_DAYS = 30


# print(orders["A123"])  # checking 
##### Viewing the structure of the orders dictionary
def lookup_order_status(order_id: str) -> dict:

    order = orders.get(order_id)

    if order is None:
        return {
            "order_id": order_id,
            "status": "not found"
        }

    return {
        "order_id": order_id,
        **order
    }


### Classifying tickets based on keywords
def classify_ticket_category(text: str) -> str:
    """Classify a support ticket using keyword-based rules."""

    # Handle invalid input types
    if not isinstance(text, str):
        raise TypeError("Ticket text must be a string.")

    # Normalize the input text
    text = text.lower().strip()

    # Check categories in priority order
    for category, keywords in CATEGORY_KEYWORDS.items():

        if any(keyword in text for keyword in keywords):
            return category

    # Default category if no keywords match
    return "other"


### checking refund eligibility based on order status and additional rules
def check_refund_eligibility(order_id: str) -> dict:
    """Check whether an order is eligible for a refund."""

    # Handle missing or invalid order IDs
    if not isinstance(order_id, str) or not order_id.strip():
        return {
            "order_id": order_id,
            "eligible": None,
            "reason": "A valid order ID is required."
        }

    # Normalize the order ID
    order_id = order_id.strip().upper()

    # Reuse the existing Week 1 tool
    order = lookup_order_status(order_id)

    # Check whether the order exists
    if order["status"] == "not found":
        return {
            "order_id": order_id,
            "eligible": None,
            "reason": "Order not found."
        }

    # Retrieve additional refund information
    refund_info = REFUND_DATA.get(order_id)

    if refund_info is None:
        return {
            "order_id": order_id,
            "eligible": None,
            "reason": "Refund information is unavailable."
        }

    # Rule 1: Payment must be completed
    if not refund_info["payment_completed"]:
        eligible = False
        reason = "Payment has not been completed."

    # Rule 2: Prevent duplicate refunds
    elif refund_info["already_refunded"]:
        eligible = False
        reason = "The order has already been refunded."

    # Rule 3: Cancelled orders
    elif order["status"] == "Cancelled":
        eligible = True
        reason = "Paid and cancelled orders are eligible."

    # Rule 4: Processing orders
    elif order["status"] == "Processing":
        eligible = True
        reason = "The order has not been shipped yet."

    # Rule 5: Shipped orders
    elif order["status"] == "Shipped":
        eligible = False
        reason = "The order is currently in transit."

    # Rule 6: Delivered orders
    elif order["status"] == "Delivered":

        days = refund_info["days_since_delivery"]

        if days is None:
            eligible = None
            reason = "Delivery date information is unavailable."

        elif 0 <= days <= REFUND_WINDOW_DAYS:
            eligible = True
            reason = "Order is within the 30-day refund window."

        elif days < 0:
            eligible = None
            reason = "Delivery age is invalid."

        else:
            eligible = False
            reason = "The 30-day refund window has expired."

    # Rule 7: All remaining statuses
    else:
        eligible = False
        reason = "Current order status does not qualify for a refund."

    # Return the structured decision
    return {
        "order_id": order_id,
        "eligible": eligible,
        "reason": reason
    }



if __name__ == "__main__":

    print("\n========== ORDER LOOKUP ==========\n")

    print(lookup_order_status("A123"))
    print(lookup_order_status("A999"))

    print("\n========== CLASSIFICATION ==========\n")

    sample_texts = [
        "I want a refund.",
        "Where is my package?",
        "The application keeps crashing.",
        "What are your business hours?",
        "My shipment is late and I want a refund."
    ]

    for text in sample_texts:
        print(f"Input    : {text}")
        print(f"Category : {classify_ticket_category(text)}")
        print()

    print("\n========== REFUND ELIGIBILITY ==========\n")

    for order_id in ["A123", "A124", "A125", "A126", "A127", "A999"]:

        result = check_refund_eligibility(order_id)

        print(f"Order ID : {result['order_id']}")
        print(f"Eligible : {result['eligible']}")
        print(f"Reason   : {result['reason']}")
        print()