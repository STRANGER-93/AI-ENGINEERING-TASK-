import os
from dotenv import load_dotenv
from google import genai 
from google.genai import types
import time
from google.genai.errors import ServerError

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
                mode="AUTO"
            )
        )
    )
)

print("=== RAW RESPONSE ===")
print(response.model_dump_json(indent=2, exclude_none=True))

print("\n=== FUNCTION CALL DETAILS ===")

if response.function_calls:
    for function_call in response.function_calls:
        print("Function:", function_call.name)
        print("Arguments:", function_call.args)
else:
    print("Gemini's answer:", response.text)
