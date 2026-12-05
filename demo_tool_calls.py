#Test Gemini's tool selection and inspect its raw responses

import os
import json

from dotenv import load_dotenv
from google import genai

from ticket_loader import load_tickets
from prompts import build_ticket_message
from tool_config import AGENT_CONFIG, execute_tool


# ==================================================
# 1. GEMINI CONFIGURATION
# ==================================================

MODEL_NAME = "gemini-3.5-flash-lite"


# ==================================================
# 2. INSPECT MODEL RESPONSE
# ==================================================

def inspect_tool_selection(client, ticket: dict) -> None:
    """Inspect and execute Gemini's first round of tool calls."""

    print("\n" + "=" * 65)
    print(f"TICKET: {ticket['ticket_id']}")
    print("=" * 65)

    print(f"Subject  : {ticket['subject']}")
    print(f"Body     : {ticket['body']}")
    print(f"Order ID : {ticket['order_id']}")

    # Build the user message from the ticket
    user_message = build_ticket_message(ticket)

    # Send the ticket, prompt and tool declarations to Gemini
    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=user_message,
        config=AGENT_CONFIG
    )

    # Inspect the complete response object
    print("\n========== RAW MODEL RESPONSE ==========\n")
    print(response)

    # Extract all requested function calls
    function_calls = response.function_calls or []

    # Handle responses without function calls
    if not function_calls:

        print("\n[INFO] No tool calls were requested.")

        print("\n========== MODEL TEXT ==========\n")
        print(response.text)

        return

    print("\n========== REQUESTED TOOLS ==========\n")
    print(f"Total tool calls: {len(function_calls)}")

    # Execute every requested function
    for index, function_call in enumerate(
        function_calls, start=1
    ):

        tool_name = function_call.name
        arguments = dict(function_call.args or {})

        print(f"\n---------- TOOL CALL {index} ----------")

        print(f"Name      : {tool_name}")

        print("Arguments :")

        print(
            json.dumps(
                arguments,
                indent=4,
                ensure_ascii=False
            )
        )

        try:

            # Execute the corresponding Python function
            result = execute_tool(
                tool_name,
                arguments
            )

            print("Result    :")

            print(
                json.dumps(
                    result,
                    indent=4,
                    ensure_ascii=False
                )
            )

        except (TypeError, ValueError) as error:

            print(f"[ERROR] Tool execution failed: {error}")

    print("\n[INFO] First tool-call round completed.")
    print("[INFO] Tool results have not been returned to Gemini.")


# ==================================================
# 3. RUN THE EXPERIMENT
# ==================================================

def main():

    load_dotenv()

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise ValueError(
            "GEMINI_API_KEY is missing from the .env file."
        )

    # Initialize Gemini
    client = genai.Client(api_key=api_key)

    # Load the ticket dataset
    tickets = load_tickets()

    # Select representative scenarios
    selected_ids = {
        "T001",
        "T002",
        "T004",
        "T006"
    }

    print("\n========== MULTI-TOOL INTEGRATION ==========")
    print(f"Model: {MODEL_NAME}")

    for ticket in tickets:

        if ticket["ticket_id"] in selected_ids:

            try:
                inspect_tool_selection(client, ticket)

            except Exception as error:
                print(f"\n[ERROR] Ticket processing failed: {error}")

    print("\n========== EXPERIMENT COMPLETED ==========")


if __name__ == "__main__":
    main()
