#Independently tests the system prompt with Gemini

import os
import json

from dotenv import load_dotenv
from google import genai
from google.genai import types

from prompts import SYSTEM_PROMPT, build_ticket_message
from ticket_loader import load_tickets


# Load environment variables
load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")

if not API_KEY:
    raise ValueError("GEMINI_API_KEY is missing from the .env file.")


# Preserve the existing Week 1 model
MODEL_NAME = "gemini-3.5-flash-lite"


# Initialize Gemini client
client = genai.Client(api_key=API_KEY)


def test_system_prompt(ticket: dict) -> None:
    """Test Gemini's behavior using the system prompt without tools."""

    print("\n" + "=" * 60)
    print(f"TESTING TICKET: {ticket['ticket_id']}")
    print("=" * 60)

    print(f"Subject : {ticket['subject']}")
    print(f"Body    : {ticket['body']}")
    print(f"Order ID: {ticket['order_id']}")

    # Convert the ticket into a user message
    user_message = build_ticket_message(ticket)

    # Configure the model's system instructions
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        temperature=0.2
    )

    # Send the ticket and system prompt to Gemini
    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=user_message,
        config=config
    )

    print("\n========== RAW MODEL OUTPUT ==========\n")
    print(response.text)

    # Attempt to deserialize the model's output
    try:

        if not response.text:
            raise ValueError("The model returned no text.")

        result = json.loads(response.text)

        # Basic output validation
        if not isinstance(result, dict):
            raise ValueError("Response must be a JSON object.")

        required_fields = {"ticket_id", "category", "reply"}

        if not required_fields.issubset(result):
            raise ValueError("Response is missing required fields.")

        valid_categories = {
            "billing",
            "shipping",
            "bug",
            "other"
        }

        if result["category"] not in valid_categories:
            raise ValueError("Invalid ticket category.")

        if result["ticket_id"] != ticket["ticket_id"]:
            raise ValueError("Ticket ID does not match.")

        if not isinstance(result["reply"], str):
            raise ValueError("Reply must be a string.")

        if not result["reply"].strip():
            raise ValueError("Reply cannot be empty.")

        print("\n========== PARSED RESPONSE ==========\n")

        print(f"Ticket ID : {result['ticket_id']}")
        print(f"Category  : {result['category']}")
        print(f"Reply     : {result['reply']}")

        print("\n[PASS] Response structure is valid.")

    except (json.JSONDecodeError, ValueError, TypeError) as error:

        print(f"\n[WARNING] Invalid model output: {error}")


if __name__ == "__main__":

    tickets = load_tickets()

    # Select different scenarios for prompt testing
    selected_ids = {"T001", "T004", "T006", "T012"}

    print("\n========== SYSTEM PROMPT TEST ==========")
    print("Mode: Without tools")
    print(f"Model: {MODEL_NAME}")

    for ticket in tickets:

        if ticket["ticket_id"] in selected_ids:

            try:
                test_system_prompt(ticket)

            except Exception as error:
                print(f"\n[ERROR] Gemini request failed: {error}")

    print("\n========== PROMPT TEST COMPLETED ==========")
