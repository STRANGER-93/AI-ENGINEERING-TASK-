import os
from dotenv import load_dotenv
from google import genai 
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

max_attempts = 3

for attempt in range(max_attempts):
    try:
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents="Write a paragraph on Nepal"
        )

        print(response.text)
        break

    except ServerError as error:
        if error.code != 503:
            raise

        if attempt == max_attempts - 1:
            print("Gemini is still unavailable after 3 attempts.")
            raise

        delay = 2 ** (attempt + 1)
        print(f"Server busy. Retrying in {delay} seconds...")
        time.sleep(delay)


#Display the response from the model
print(response.text)