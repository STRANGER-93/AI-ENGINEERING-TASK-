
import os
import json
import time

from dotenv import load_dotenv
from google import genai
from google.genai import types, errors

from ticket_loader import load_tickets
from prompts import build_ticket_message
from tool_config import AGENT_CONFIG, execute_tool


# ==================================================
# 1. AGENT SETTINGS
# ==================================================

MODEL_NAME = "gemini-3.5-flash-lite"

MAX_TOOL_ROUNDS = 5

MAX_API_ATTEMPTS = 3

VALID_CATEGORIES = {
    "billing",
    "shipping",
    "bug",
    "other"
}


# ==================================================
# 2. GEMINI API REQUEST WITH RETRY
# ==================================================

def generate_with_retry(client, history):

    """Send conversation history to Gemini with retry support."""

    for attempt in range(1, MAX_API_ATTEMPTS + 1):

        try:

            return client.models.generate_content(
                model=MODEL_NAME,
                contents=history,
                config=AGENT_CONFIG
            )

        except errors.APIError as error:

            # Retry only temporary API failures
            retryable_codes = {429, 500, 502, 503, 504}

            if (
                error.code not in retryable_codes
                or attempt == MAX_API_ATTEMPTS
            ):
                raise

            delay = 2 ** (attempt - 1)

            print(
                f"[WARNING] API error {error.code}. "
                f"Retrying in {delay} second(s)..."
            )

            time.sleep(delay)


# ==================================================
# 3. FINAL RESPONSE VALIDATION
# ==================================================

def parse_final_response(text: str, ticket_id: str) -> dict:

    """Parse and validate Gemini's final JSON response."""

    if not text or not text.strip():
        raise ValueError("The model returned an empty response.")

    text = text.strip()

    # Handle an accidental Markdown JSON code fence
    if text.startswith("```") and text.endswith("```"):
        lines = text.splitlines()
        text = "\n".join(lines[1:-1]).strip()

    # Deserialize the model output
    result = json.loads(text)

    if not isinstance(result, dict):
        raise ValueError("Final response must be a JSON object.")

    required_fields = {
        "ticket_id",
        "category",
        "reply"
    }

    if not required_fields.issubset(result):
        raise ValueError("Final response is missing required fields.")

    if result["ticket_id"] != ticket_id:
        raise ValueError("Returned ticket ID does not match.")

    category = result["category"]

    if (
        not isinstance(category, str)
        or category not in VALID_CATEGORIES
    ):
        raise ValueError("Invalid ticket category.")

    reply = result["reply"]

    if not isinstance(reply, str) or not reply.strip():
        raise ValueError("Customer reply must be non-empty text.")

    return {
        "ticket_id": result["ticket_id"],
        "category": category,
        "reply": reply
    }


# ==================================================
# 4. BUILD A FUNCTION-RESPONSE PART
# ==================================================

def build_function_response(function_call, result: dict):

    """Associate a tool result with the original function call."""

    return types.Part(
        function_response=types.FunctionResponse(
            name=function_call.name,
            id=function_call.id,
            response=result
        )
    )


# ==================================================
# 5. MULTI-TURN AGENT LOOP
# ==================================================

def run_agent(
    client,
    ticket: dict,
    max_tool_rounds: int = MAX_TOOL_ROUNDS
) -> dict:

    """Process one support ticket using multiple tool rounds."""

    if max_tool_rounds < 0:
        raise ValueError("Tool-round limit cannot be negative.")

    # Create fresh conversation history for this ticket
    history = [
        types.Content(
            role="user",
            parts=[
                types.Part(
                    text=build_ticket_message(ticket)
                )
            ]
        )
    ]

    # Track actual tool execution
    tool_history = []

    tool_rounds = 0

    model_requests = 0

    print("\n" + "=" * 65)
    print(f"PROCESSING TICKET: {ticket['ticket_id']}")
    print("=" * 65)

    print(f"Subject  : {ticket['subject']}")
    print(f"Body     : {ticket['body']}")
    print(f"Order ID : {ticket['order_id']}")

    # Continue until final output or a termination condition
    while True:

        model_requests += 1

        print(
            f"\n========== MODEL REQUEST "
            f"{model_requests} =========="
        )

        # Send the complete conversation history
        response = generate_with_retry(
            client,
            history
        )

        # Ensure that model content is available
        if not response.candidates:
            raise ValueError("Gemini returned no candidates.")

        model_content = response.candidates[0].content

        if model_content is None:
            raise ValueError("Gemini returned no content.")

        # Preserve the original model content,
        # including provider-specific metadata
        history.append(model_content)

        # Extract all requested function calls
        function_calls = response.function_calls or []

        # ==========================================
        # CASE 1: FINAL RESPONSE
        # ==========================================

        if not function_calls:

            print("\n[INFO] Model returned a non-tool response.")

            print("\n========== RAW FINAL RESPONSE ==========\n")

            print(response.text)

            final_result = parse_final_response(
                response.text,
                ticket["ticket_id"]
            )

            # Attach execution metadata from Python
            return {
                **final_result,
                "status": "completed",
                "tool_rounds": tool_rounds,
                "model_requests": model_requests,
                "tool_history": tool_history
            }

        # ==========================================
        # CASE 2: SAFETY CAP
        # ==========================================

        if tool_rounds >= max_tool_rounds:

            print(
                f"\n[WARNING] Maximum tool-call rounds "
                f"({max_tool_rounds}) reached."
            )

            print("[WARNING] Further tool execution stopped.")

            return {
                "ticket_id": ticket["ticket_id"],
                "status": "max_rounds_reached",
                "category": None,
                "reply": None,
                "tool_rounds": tool_rounds,
                "model_requests": model_requests,
                "tool_history": tool_history
            }

        # ==========================================
        # CASE 3: EXECUTE REQUESTED TOOLS
        # ==========================================

        tool_rounds += 1

        print(
            f"\n========== TOOL ROUND "
            f"{tool_rounds}/{max_tool_rounds} =========="
        )

        print(f"Requested tools: {len(function_calls)}")

        # Collect every function response from this round
        function_response_parts = []

        for index, function_call in enumerate(
            function_calls,
            start=1
        ):

            tool_name = function_call.name

            arguments = dict(function_call.args or {})

            if not tool_name:
                raise ValueError("Function call has no name.")

            print(f"\n---------- TOOL CALL {index} ----------")

            print(f"Name: {tool_name}")

            print("Arguments:")

            print(
                json.dumps(
                    arguments,
                    indent=4,
                    ensure_ascii=False
                )
            )

            # Execute the registered Python function
            try:

                # Prevent invented or unrelated order IDs
                if tool_name in {
                    "lookup_order_status",
                    "check_refund_eligibility"
                }:

                    expected_id = ticket.get("order_id")
                    requested_id = arguments.get("order_id")

                    if (
                        not isinstance(expected_id, str)
                        or not isinstance(requested_id, str)
                        or requested_id.strip().upper()
                        != expected_id.strip().upper()
                    ):
                        raise ValueError(
                            "Requested order ID does not "
                            "match the ticket's order ID."
                        )

                result = execute_tool(
                    tool_name,
                    arguments
                )

                tool_status = "success"

            except (TypeError, ValueError) as error:

                result = {
                    "error": str(error)
                }

                tool_status = "error"

            print("Result:")

            print(
                json.dumps(
                    result,
                    indent=4,
                    ensure_ascii=False
                )
            )

            # Record what actually happened
            tool_history.append({
                "round": tool_rounds,
                "tool": tool_name,
                "arguments": arguments,
                "result": result,
                "status": tool_status
            })

            # Convert the result into Gemini's response format
            response_part = build_function_response(
                function_call,
                result
            )

            function_response_parts.append(response_part)

        # ==========================================
        # CASE 4: UPDATE CONVERSATION HISTORY
        # ==========================================

        history.append(
            types.Content(
                role="user",
                parts=function_response_parts
            )
        )

        print(
            f"\n[INFO] Returning "
            f"{len(function_response_parts)} "
            f"tool response(s) to Gemini."
        )

        print(
            f"[INFO] Conversation history contains "
            f"{len(history)} messages."
        )

        # The loop now repeats with the updated history


# ==================================================
# 6. DISPLAY FINAL AGENT RESULT
# ==================================================

def display_result(result: dict) -> None:

    """Display a summary of the agent's execution."""

    print("\n========== FINAL AGENT RESULT ==========\n")

    print(f"Ticket ID      : {result['ticket_id']}")
    print(f"Status         : {result['status']}")
    print(f"Category       : {result['category']}")
    print(f"Tool rounds    : {result['tool_rounds']}")
    print(f"Model requests : {result['model_requests']}")
    print(f"Total calls    : {len(result['tool_history'])}")

    print("\nTools called:")

    if not result["tool_history"]:
        print("- No tools were executed.")

    for entry in result["tool_history"]:

        print(
            f"- Round {entry['round']}: "
            f"{entry['tool']} "
            f"({entry['status']})"
        )

    print("\nDrafted reply:")

    if result["reply"]:
        print(result["reply"])

    else:
        print(
            "No final reply was generated. "
            "Manual review is required."
        )

    print("\n" + "=" * 65)


# ==================================================
# 7. APPLICATION ENTRY POINT
# ==================================================

def main():

    load_dotenv()

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise ValueError(
            "GEMINI_API_KEY is missing from the .env file."
        )

    client = genai.Client(api_key=api_key)

    tickets = load_tickets()

    # Test representative tickets during Phase 5
    selected_ids = {
        "T001",
        "T002",
        "T004",
        "T006"
    }

    print("\n========== AI SUPPORT TRIAGE AGENT ==========")
    print(f"Model: {MODEL_NAME}")
    print(f"Maximum tool rounds: {MAX_TOOL_ROUNDS}")

    for ticket in tickets:

        if ticket["ticket_id"] not in selected_ids:
            continue

        try:

            result = run_agent(
                client,
                ticket
            )

            display_result(result)

        except (errors.APIError, ValueError, TypeError) as error:

            print(
                f"\n[ERROR] Ticket {ticket['ticket_id']} "
                f"could not be processed: {error}"
            )

    print("\n========== AGENT EXECUTION COMPLETED ==========")


if __name__ == "__main__":
    main()
