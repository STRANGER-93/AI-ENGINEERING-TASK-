#	Tool declarations, function registry, and basic tool execution

import json

from google.genai import types

from tools import (
    lookup_order_status,
    classify_ticket_category,
    check_refund_eligibility
)

from prompts import SYSTEM_PROMPT


# ==================================================
# 1. FUNCTION DECLARATIONS
# ==================================================

lookup_order_declaration = types.FunctionDeclaration(
    name="lookup_order_status",

    description=(
        "Retrieve verified information about an existing order. "
        "Use this for shipping inquiries, delivery problems, "
        "order tracking, and relevant payment or refund requests."
    ),

    parameters=types.Schema(
        type="OBJECT",

        properties={
            "order_id": types.Schema(
                type="STRING",

                description=(
                    "The order identifier provided by the customer, "
                    "such as A123. Never invent an order ID."
                )
            )
        },

        required=["order_id"]
    )
)


classify_ticket_declaration = types.FunctionDeclaration(
    name="classify_ticket_category",

    description=(
        "Classify a customer support ticket using keyword-based "
        "rules. Returns billing, shipping, bug, or other. "
        "Use this for every support ticket. The result is a "
        "category suggestion, not an infallible decision."
    ),

    parameters=types.Schema(
        type="OBJECT",

        properties={
            "text": types.Schema(
                type="STRING",

                description=(
                    "The complete support ticket subject and body "
                    "combined into a single string."
                )
            )
        },

        required=["text"]
    )
)


refund_eligibility_declaration = types.FunctionDeclaration(
    name="check_refund_eligibility",

    description=(
        "Determine whether an existing order qualifies for a "
        "refund according to predefined company policies. "
        "Use for refund-related requests with a provided order ID. "
        "This tool checks eligibility only; it does not process "
        "or issue a refund."
    ),

    parameters=types.Schema(
        type="OBJECT",

        properties={
            "order_id": types.Schema(
                type="STRING",

                description=(
                    "The order identifier provided by the customer. "
                    "Do not invent or guess missing order IDs."
                )
            )
        },

        required=["order_id"]
    )
)


# ==================================================
# 2. COMBINE ALL FUNCTION DECLARATIONS
# ==================================================

SUPPORT_TOOLS = types.Tool(
    function_declarations=[
        lookup_order_declaration,
        classify_ticket_declaration,
        refund_eligibility_declaration
    ]
)


# ==================================================
# 3. FUNCTION REGISTRY
# ==================================================

TOOL_REGISTRY = {
    "lookup_order_status": lookup_order_status,
    "classify_ticket_category": classify_ticket_category,
    "check_refund_eligibility": check_refund_eligibility
}


# ==================================================
# 4. AGENT CONFIGURATION
# ==================================================

AGENT_CONFIG = types.GenerateContentConfig(

    system_instruction=SYSTEM_PROMPT,

    tools=[SUPPORT_TOOLS],

    automatic_function_calling=(
        types.AutomaticFunctionCallingConfig(
            disable=True
        )
    ),

    tool_config=types.ToolConfig(
        function_calling_config=types.FunctionCallingConfig(
            mode="AUTO"
        )
    ),

    temperature=0.2
)


# ==================================================
# 5. TOOL EXECUTION
# ==================================================


def validate_tool_arguments(
    tool_name: str,
    arguments: dict
) -> dict:

    """Validate and normalize model-generated tool arguments."""

    if tool_name not in TOOL_REGISTRY:
        raise ValueError(f"Unknown tool: {tool_name}")

    if not isinstance(arguments, dict):
        raise TypeError("Tool arguments must be a dictionary.")

    # Define the expected parameter for each tool
    expected_parameters = {
        "lookup_order_status": "order_id",
        "classify_ticket_category": "text",
        "check_refund_eligibility": "order_id"
    }

    parameter = expected_parameters[tool_name]

    # Reject missing and unexpected arguments
    if set(arguments.keys()) != {parameter}:
        raise ValueError(
            f"{tool_name} requires exactly "
            f"one argument: {parameter}"
        )

    value = arguments[parameter]

    # Validate argument data type
    if not isinstance(value, str):
        raise TypeError(
            f"{parameter} must be a string."
        )

    # Reject empty arguments
    if not value.strip():
        raise ValueError(
            f"{parameter} cannot be empty."
        )

    # Normalize order identifiers
    if parameter == "order_id":
        value = value.strip().upper()

    return {parameter: value}


def execute_tool(
    tool_name: str,
    arguments: dict
) -> dict:

    """Validate and execute a registered Python tool."""

    validated_arguments = validate_tool_arguments(
        tool_name,
        arguments
    )

    function = TOOL_REGISTRY[tool_name]

    result = function(**validated_arguments)

    # Normalize the result into a dictionary
    if isinstance(result, dict):
        return result

    return {"result": result}



# ==================================================
# 6. LOCAL CONFIGURATION TEST
# ==================================================

if __name__ == "__main__":

    print("\n========== AVAILABLE TOOLS ==========\n")

    for tool_name in TOOL_REGISTRY:
        print(f"- {tool_name}")

    print("\n========== TOOL DECLARATIONS ==========\n")

    for declaration in SUPPORT_TOOLS.function_declarations:

        print(
            json.dumps(
                declaration.model_dump(
                    mode="json",
                    exclude_none=True
                ),
                indent=4
            )
        )

    print("\n========== REGISTRY EXECUTION ==========\n")

    print(
        execute_tool(
            "lookup_order_status",
            {"order_id": "A123"}
        )
    )

    print(
        execute_tool(
            "classify_ticket_category",
            {"text": "I want a refund."}
        )
    )

    print(
        execute_tool(
            "check_refund_eligibility",
            {"order_id": "A125"}
        )
    )
