
import os
import json
import time

from dotenv import load_dotenv
from google import genai
from google.genai import types, errors

from ticket_loader import load_tickets
from prompts import build_ticket_message
from tool_config import AGENT_CONFIG, execute_tool
from agent_safety import (
    logger,
    configure_logging,
    validate_ticket_tool_call,
    build_cache_key,
    get_required_tools,
    get_missing_tools
)
from rag.grounding import validate_grounding
import httpx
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

            logger.debug(
                "API attempt %s/%s",
                attempt,
                MAX_API_ATTEMPTS
            )

            return client.models.generate_content(
                model=MODEL_NAME,
                contents=history,
                config=AGENT_CONFIG
            )

        except errors.APIError as error:

            retryable_codes = {
                429, 500, 502, 503, 504
            }

            if (
                error.code not in retryable_codes
                or attempt == MAX_API_ATTEMPTS
            ):
                raise

            delay = 2 ** (attempt - 1)

            logger.warning(
                "API error %s. Retrying in %s second(s).",
                error.code,
                delay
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
    "reply",
    "policy_status",
    "policy_sources",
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
    "reply": reply,
    "policy_status": result["policy_status"],
    "policy_sources": result["policy_sources"],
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

    """Process one ticket with bounded and validated tool execution."""

    if (
        type(max_tool_rounds) is not int
        or max_tool_rounds < 0
    ):
        raise ValueError(
            "Tool-round limit must be a non-negative integer."
        )

    ticket_id = ticket["ticket_id"]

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

    tool_history = []

    # Independent cache for this ticket
    tool_cache = {}

    tool_rounds = 0
    model_requests = 0

    # Count actual calls to execute_tool
    tool_executions = 0

    logger.info("=" * 65)
    logger.info("PROCESSING TICKET: %s", ticket_id)
    logger.info("Subject: %s", ticket["subject"])
    logger.info("Order ID: %s", ticket["order_id"])

    logger.info(
        "Required tools: %s",
        ", ".join(sorted(get_required_tools(ticket)))
    )

    # Standardized result builder
    
# Standardized result builder
    def make_result(
        status,
        category=None,
        reply=None,
        error=None,
        policy_status=None,
        policy_sources=None
    ):

        return {
        "ticket_id": ticket_id,
        "status": status,
        "category": category,
        "reply": reply,
        "error": error,

        # NEW: Policy grounding information
        "policy_status": policy_status,
        "policy_sources": (
            policy_sources
            if policy_sources is not None
            else []
        ),

        "tool_rounds": tool_rounds,
        "model_requests": model_requests,
        "tool_requests": len(tool_history),
        "tool_executions": tool_executions,
        "tool_history": tool_history
    }


    while True:

        model_requests += 1

        logger.info(
            "MODEL REQUEST %s | Ticket: %s",
            model_requests,
            ticket_id
        )

        # ==========================================
        # 1. REQUEST MODEL RESPONSE
        # ==========================================

        
        try:

            response = generate_with_retry(
                client,
                history
            )

        except (httpx.TimeoutException, TimeoutError):

            logger.warning(
                "Gemini request timed out."
            )

            return make_result(
                status="api_error",
                error="upstream_timeout"
            )

        except errors.APIError as error:

            logger.error(
                "Gemini API failed | Ticket: %s | Code: %s",
                ticket_id,
                error.code
            )

            return make_result(
                status="api_error",
                error=f"Gemini API error: {error.code}"
            )

        except Exception as error:

            logger.error(
                "Unexpected model request failure: %s",
                type(error).__name__
            )

            return make_result(
                status="api_error",
                error=type(error).__name__
            )


        # Validate the model response
        if (
            not response.candidates
            or response.candidates[0].content is None
            or not response.candidates[0].content.parts
        ):

            logger.error(
                "Gemini returned no usable content."
            )

            return make_result(
                status="invalid_model_response",
                error="No usable model content."
            )

        # Preserve original model content and metadata
        model_content = response.candidates[0].content

        history.append(model_content)

        function_calls = response.function_calls or []

        # ==========================================
        # 2. HANDLE FINAL RESPONSE
        # ==========================================

        if not function_calls:

            logger.info("Model returned a non-tool response.")

            # Check required tool execution
            missing_tools = get_missing_tools(
                ticket,
                tool_history
            )

            if missing_tools:

                message = (
                    "Required tools were not completed: "
                    + ", ".join(sorted(missing_tools))
                )

                logger.warning(message)

                return make_result(
                    status="incomplete_workflow",
                    error=message
                )
 
            # Validate final response structure and grounding
            try:

                final_result = parse_final_response(
                    response.text,
                    ticket_id
                )

                # NEW: Validate policy citations against tool history
                final_result = validate_grounding(
                    final_result,
                    tool_history,
                    policy_required=(
                        "search_policy_docs"
                        in get_required_tools(ticket)
                    )
                )

            except (ValueError, TypeError) as error:

                logger.error(
                    "Invalid final response: %s",
                    error
                )

                return make_result(
                    status="invalid_final_response",
                    error=str(error)
                )

            logger.info(
                "Ticket %s completed successfully.",
                ticket_id
            )

            return make_result(
                status="completed",
                category=final_result["category"],
                reply=final_result["reply"],
                policy_status=final_result["policy_status"],
                policy_sources=final_result["policy_sources"]
            )


        # ==========================================
        # 3. ENFORCE SAFETY CAP
        # ==========================================

        if tool_rounds >= max_tool_rounds:

            message = (
                f"Maximum tool-call rounds "
                f"({max_tool_rounds}) reached."
            )

            logger.warning(message)

            logger.warning(
                "Further tool execution stopped."
            )

            return make_result(
                status="max_rounds_reached",
                error=message
            )

        # ==========================================
        # 4. EXECUTE REQUESTED TOOLS
        # ==========================================

        tool_rounds += 1

        logger.info(
            "TOOL ROUND %s/%s | Requested calls: %s",
            tool_rounds,
            max_tool_rounds,
            len(function_calls)
        )

        response_parts = []

        for function_call in function_calls:

            tool_name = function_call.name

            arguments = dict(
                function_call.args or {}
            )

            if not tool_name:

                logger.error(
                    "Received function call without a name."
                )

                return make_result(
                    status="invalid_model_response",
                    error="Unnamed function call."
                )

            logger.info(
                "Tool requested: %s",
                tool_name
            )

            logger.info(
                "Arguments: %s",
                json.dumps(
                    arguments,
                    ensure_ascii=False
                )
            )

            validated_arguments = None

            try:

                # Validate the request
                validated_arguments = (
                    validate_ticket_tool_call(
                        tool_name,
                        arguments,
                        ticket
                    )
                )

                cache_key = build_cache_key(
                    tool_name,
                    validated_arguments
                )

                # Detect repeated requests
                if cache_key in tool_cache:

                    result = tool_cache[cache_key]

                    tool_status = "cached"

                    logger.warning(
                        "Duplicate tool call detected: %s. "
                        "Using cached result.",
                        tool_name
                    )

                else:

                    tool_executions += 1

                    result = execute_tool(
                        tool_name,
                        validated_arguments
                    )

                    tool_status = "success"

                    # Cache only non-error results
                    if "error" not in result:

                        tool_cache[cache_key] = result

                    else:

                        tool_status = "error"

            except (ValueError, TypeError) as error:

                result = {
                    "error": str(error)
                }

                tool_status = "error"

                logger.warning(
                    "Tool request rejected: %s",
                    error
                )

            except Exception:

                logger.exception(
                    "Unexpected tool execution failure: %s",
                    tool_name
                )

                result = {
                    "error": "Internal tool execution failure."
                }

                tool_status = "error"

            logger.info(
                "Result: %s",
                json.dumps(
                    result,
                    ensure_ascii=False
                )
            )

            # Record the actual request and its outcome
            tool_history.append({
                "round": tool_rounds,
                "tool": tool_name,
                "arguments": arguments,
                "validated_arguments": validated_arguments,
                "result": result,
                "status": tool_status
            })

            # Associate result with original model call
            response_parts.append(
                build_function_response(
                    function_call,
                    result
                )
            )

        # ==========================================
        # 5. RETURN RESULTS TO GEMINI
        # ==========================================

        history.append(
            types.Content(
                role="user",
                parts=response_parts
            )
        )

        logger.info(
            "Returning %s tool response(s) to Gemini.",
            len(response_parts)
        )

        logger.debug(
            "Conversation history contains %s messages.",
            len(history)
        )



# ==================================================
# 6. DISPLAY FINAL AGENT RESULT
# ==================================================

def display_result(result: dict) -> None:

    """Display the final execution summary."""

    print("\n========== FINAL AGENT RESULT ==========\n")

    print(f"Ticket ID       : {result['ticket_id']}")
    print(f"Status          : {result['status']}")
    print(f"Category        : {result['category']}")
    print(f"Tool rounds     : {result['tool_rounds']}")
    print(f"Model requests  : {result['model_requests']}")
    print(f"Tool requests   : {result['tool_requests']}")
    print(f"Tool executions : {result['tool_executions']}")

    print("\nTool history:")

    if not result["tool_history"]:
        print("- No tool requests processed.")

    for entry in result["tool_history"]:

        print(
            f"- Round {entry['round']}: "
            f"{entry['tool']} "
            f"({entry['status']})"
        )

    if result["error"]:

        print(f"\nError: {result['error']}")

    print("\nDrafted reply:")

    print(
        result["reply"]
        or "No final reply generated. Manual review required."
    )

    # Display grounding information
    print(
        f"\nPolicy status: "
        f"{result.get('policy_status') or 'unavailable'}"
    )

    print("\nPolicy sources:")

    policy_sources = result.get("policy_sources", [])

    if not policy_sources:

        print("- No policy sources cited.")

    else:

        for index, citation in enumerate(
            policy_sources,
            start=1
        ):

            print(f"\n[{index}] {citation['source']}")
            print(f"    Chunk:    {citation['chunk_id']}")
            print(f"    Claim:    {citation['claim']}")
            print(f"    Evidence: {citation['evidence']}")

    print("=" * 65)


# ==================================================
# 7. APPLICATION ENTRY POINT
# ==================================================

def main():

    configure_logging()

    load_dotenv()

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:

        logger.critical(
            "GEMINI_API_KEY is missing from the .env file."
        )

        return

    client = genai.Client(api_key=api_key)

    tickets = load_tickets()

    

    logger.info("AI SUPPORT TRIAGE AGENT")
    logger.info("Model: %s", MODEL_NAME)
    logger.info("Maximum tool rounds: %s", MAX_TOOL_ROUNDS)

    results = []

    for ticket in tickets:

        try:

            result = run_agent(
                client,
                ticket
            )

            results.append(result)

            display_result(result)

        except Exception:

            logger.exception(
                "Ticket %s failed unexpectedly.",
                ticket["ticket_id"]
            )

    completed = sum(
        result["status"] == "completed"
        for result in results
    )

    logger.info(
    "Completed tickets: %s/%s attempted",
    completed,
    len(tickets)
)

    logger.info("AGENT EXECUTION COMPLETED")


if __name__ == "__main__":
    main()
