import os
from dotenv import load_dotenv
from google import genai 
from google.genai import types
import time
from google.genai.errors import ServerError

from tools import lookup_order_status #connecting the function from tools.py

#load variables from .env file
load_dotenv()

#Read the API key from the environment variable
api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise ValueError("GEMINI_API_KEY is missing from .env file")

#Create an autheticated Gemini client using the API key
client = genai.Client(api_key= api_key)

#Send our first request to GEMINI API to get a response from the model

# max_attempts = 3

# for attempt in range(max_attempts):
#     try:
#         response = client.models.generate_content(
#             model="gemini-3.5-flash-lite",
#             contents="Write a paragraph on Nepal"
#         )
#         #Display the response from the model
#         print(response.text)
#         break

#     except ServerError as error:
#         if error.code != 503:
#             raise

#         if attempt == max_attempts - 1:
#             print("Gemini is still unavailable after 3 attempts.")
#             raise

#         delay = 2 ** (attempt + 1)
#         print(f"Server busy. Retrying in {delay} seconds...")
#         time.sleep(delay)

order_lookup_declaration = types.FunctionDeclaration(
    name="lookup_order_status",
    description="Look up the status and customer information of an order using its order ID.",
    parameters_json_schema={
        "type": "object",
        "properties": {
            "order_id": {
                "type": "string",
                "description": "The order identifier, for example A123."
            }
        },
        "required": ["order_id"]
    }
)

order_tool = types.Tool(
    function_declarations=[order_lookup_declaration]
)

print(order_tool.model_dump_json(
    indent=2,
    exclude_none=True
))


user_question = "What is the status of order A123 and who is the customer?"

response = client.models.generate_content(
    model="gemini-3.5-flash-lite",
    contents=user_question,
    config=types.GenerateContentConfig(
        tools=[order_tool],
        tool_config=types.ToolConfig(
            function_calling_config=types.FunctionCallingConfig(
                mode="ANY"
            )
        )
    )
)

print("=== RAW RESPONSE ===")
print(response.model_dump_json(indent=2, exclude_none=True))

print("\n=== FUNCTION CALL DETAILS ===")


if response.function_calls:
    for function_call in response.function_calls:

        function_name = function_call.name
        function_args = function_call.args

        print("Requested function:", function_name)
        print("Requested arguments:", function_args)
        
        if function_name == "lookup_order_status":

            order_id = function_args.get("order_id")

            if not isinstance(order_id, str) or not order_id.strip():
                print("Invalid or missing order_id argument.")
                continue

            tool_result = lookup_order_status(order_id)

            print("Tool execution result:", tool_result)

        else:
            print("Unknown function requested:", function_name)


else:
    print("Gemini did not request a function call.")


#tool result is the output of the function execution
tool_result = lookup_order_status(order_id)

function_response_part = types.Part.from_function_response(
    name=function_name,
    response={"result": tool_result}
)


function_response_content = types.Content(
    role="tool",
    parts=[function_response_part]
)

#conversation history
conversation = [
    types.Content(
        role="user",
        parts=[types.Part.from_text(text=user_question)]
    ),
    response.candidates[0].content,
    function_response_content
]

#Send the result back to Gemini
final_response = client.models.generate_content(
    model="gemini-3.5-flash-lite",
    contents=conversation,
    config=types.GenerateContentConfig(
        tools=[order_tool],
        tool_config=types.ToolConfig(
            function_calling_config=types.FunctionCallingConfig(
                mode="AUTO"
            )
        )
    )
)

print("\n=== GEMINI FINAL ANSWER ===")

if final_response.text:
    print(final_response.text)
else:
    print("No final text response returned.")
    print(final_response.model_dump_json(
        indent=2,
        exclude_none=True
    ))
