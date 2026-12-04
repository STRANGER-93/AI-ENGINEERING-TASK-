import os
from dotenv import load_dotenv
from google import genai 
from google.genai import types
import time
from google.genai import errors
from tools import lookup_order_status #connecting the function from tools.py

DEBUG = True 
#load variables from .env file
load_dotenv()

#Read the API key from the environment variable
api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise ValueError("GEMINI_API_KEY is missing from .env file")

#Create an autheticated Gemini client using the API key
client = genai.Client(api_key= api_key)



# Send a Gemini API request with basic error handling
def generate_with_retry(**kwargs):

    max_attempts = 2

    for attempt in range(max_attempts):

        try:
            return client.models.generate_content(**kwargs)

        except errors.APIError as error:

            # Retry only temporary server-unavailable errors
            if error.code == 503 and attempt < max_attempts - 1:

                delay = 2 ** (attempt + 1)

                print(f"Gemini unavailable. Retrying in {delay} seconds...")
                time.sleep(delay)

            else:
                print(f"Gemini API error ({error.code}): {error.message}")
                raise

        except (OSError, TimeoutError) as error:
            print(f"Network-related error: {error}")
            raise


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


# PHASE 3: Define the function declaration
# This tells Gemini about our Python function.
# It does not execute the function.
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
# Wrap the function declaration inside a tool object
order_tool = types.Tool(
    function_declarations=[order_lookup_declaration]
)
# Print the tool declaration to inspect its structure
print(order_tool.model_dump_json(
    indent=2,
    exclude_none=True
))

#Send the user question and tool declaration to Gemini

user_question = "What is the capital of nepal? Also, can you check the status of order A123 and A999?"

response = generate_with_retry(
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
# Print the raw response to inspect Gemini's function call
if DEBUG:
    print("=== RAW RESPONSE ===")
    print(response.model_dump_json(indent=2, exclude_none=True))

print(f"\n===USER'S QUESTION:===\n")
print(user_question)
print("\n=== FUNCTION CALL DETAILS ===\n")


if response.function_calls:
    
    function_response_parts = []
    
     # Handle all function calls returned by Gemini
    for function_call in response.function_calls:

        function_name = function_call.name
        function_args = function_call.args or {}

        print("Requested function:", function_name)
        print("Requested arguments:", function_args)
        
        
        # Validate the requested function before executing it
        if function_name == "lookup_order_status":

            order_id = function_args.get("order_id")

            # Check whether order_id is a valid non-empty string
            if not isinstance(order_id, str) or not order_id.strip():

                tool_result = {
                    "error": "Invalid or missing order_id argument."
                }

            else:
                # Execute the actual Python function
                tool_result = lookup_order_status(order_id)

        else:
            # Reject functions that our application does not support
            tool_result = {
                "error": f"Unknown function: {function_name}"
            }

        print("Tool execution result:", tool_result)

        # Create a response for every requested function call,
        # including invalid arguments and unsupported functions.
        function_response_part = types.Part.from_function_response(
            name=function_name,
            response={"result": tool_result}
        )

        function_response_parts.append(function_response_part)



    
    if function_response_parts:

        # Combine all function results into one message
        function_response_content = types.Content(
            role="user",
            parts=function_response_parts
        )

        # Preserve the original question and model response
        conversation = [
            types.Content(
                role="user",
                parts=[types.Part.from_text(text=user_question)]
            ),
            response.candidates[0].content,
            function_response_content
        ]

        # Send all tool results back in one API request
        final_response = generate_with_retry(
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

        print("\n=== GEMINI FINAL ANSWER ===\n")

        if final_response.function_calls:
            print("Gemini requested another tool call.")
            print(final_response.function_calls)
        elif final_response.text:
            print(final_response.text)
        else:
            print("No final text response returned.")



else:
    print("Gemini did not request a function call.")

    # If Gemini returned text instead, display that response
    if response.text:
        formatted_answer = final_response.text.replace("**", "")
        print(formatted_answer)





