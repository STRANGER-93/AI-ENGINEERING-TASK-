# Gemini API Tool Calling — Order Status Lookup

A beginner-friendly Python application demonstrating **manual LLM function calling** with the Google Gen AI SDK. Gemini decides whether an order lookup is needed, the Python application executes an approved local function, and Gemini uses the result to answer the user.

This project was built as **SkillMe Task 1**, without LangChain or other agent frameworks.

## Features

- Uses Gemini through the `google-genai` Python SDK
- Declares a `lookup_order_status(order_id: str) -> dict` tool with a JSON-compatible input schema
- Uses `AUTO` function-calling mode to let Gemini decide when a lookup is relevant
- Executes local Python functions after checking their names and arguments
- Supports multiple order lookups requested in a single model response
- Sends structured results back to Gemini for a final answer
- Handles missing or unknown order IDs without inventing an order status
- Includes basic handling for API failures and unit tests
- Can print raw model responses to demonstrate the function-call step

## How tool calling works

```text
User question
     |
     v
main.py sends question + tool declaration to Gemini
     |
     v
Gemini responds with either text or function-call requests
     |
     +-- No tool needed --> Print Gemini's text response
     |
     +-- Tool requested --> main.py validates name and arguments
                              |
                              v
                       tools.py looks up fake order(s)
                              |
                              v
                       main.py packages function responses
                              |
                              v
                       Gemini receives prior conversation + results
                              |
                              v
                       Print Gemini's final answer
```

**Important:** Gemini *requests* a function call; it does not directly execute `tools.py` or access the local orders dictionary. The Python application controls execution.

## Project structure

```text
AI_TOOL_CALLING/
├── main.py            # Gemini client, tool schema, orchestration, API requests
├── tools.py           # Fake orders and lookup_order_status function
├── test_tools.py      # Unit tests for the lookup function
├── requirements.txt   # Python dependencies
├── .gitignore         # Excludes secrets and generated files
├── .env.example       # Example configuration (no real secrets)
└── README.md
```

The actual `.env` and `.venv/` are local-only and must **not** be committed.

## Prerequisites

- Python 3.11 or compatible version
- A Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey)
- Internet access for Gemini API requests

Model access and rate limits vary by account/project. The project was developed using `gemini-3.5-flash-lite`; change the model string in `main.py` if you need to use another supported model available to your project.

## Setup (Windows PowerShell)

```powershell
git clone https://github.com/YOUR_USERNAME/YOUR_REPO.git
cd YOUR_REPO
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and enter your own API key:

```dotenv
GEMINI_API_KEY=replace_with_your_key
```

Never share your API key or commit `.env` to Git.

For macOS/Linux, activate the environment with `source .venv/bin/activate` instead.

## Run

```powershell
python main.py
```

You can edit `user_question` in `main.py` to experiment with prompts such as:

- `What is the status of order A123?`
- `What is the status of order A999?`
- `What is the capital of Nepal? Also check orders A123 and A999.`
- `What is Python?`

Example tool execution for the fake dataset:

```text
Requested function: lookup_order_status
Requested arguments: {'order_id': 'A123'}
Tool execution result: {'order_id': 'A123', 'status': 'Shipped', 'customer': 'Saksham'}
```

For an unknown order ID such as `A999`, the lookup returns `{'order_id': 'A999', 'status': 'not found'}`. The generated final answer may vary in wording.

## Tests

Run all unit tests without calling Gemini:

```powershell
python -m unittest discover -v
```

The current suite includes tests for an existing order, an unknown order, and another existing order. The latest local run reported **3 tests passed**.

These unit tests cover `tools.py`; the end-to-end Gemini workflow is also exercised manually. Passing these tests alone does not verify all network/API failure scenarios.

## Design notes

- The fake order database is an in-memory Python dictionary, not a real commerce system.
- A function declaration describes its name, purpose, and expected parameters to Gemini.
- `AUTO` mode permits a direct text answer when no tool is needed.
- Multiple function requests are collected and their responses sent together in a follow-up API request.
- The original model response is preserved in conversation history so Gemini can associate the function results with its requests.
- Only locally approved functions should execute. Model-generated arguments must be validated.
- Temporary `503` availability errors may be retried; other API failures require appropriate error handling.

## Limitations / future improvements

- Uses a hardcoded set of fake orders; no persistent database.
- Basic rather than comprehensive schema validation and API error handling.
- Does not yet implement a bounded loop for additional tool-call rounds.
- Tests cover the lookup function, not every API orchestration branch.
- Future extensions: customer lookup, dependency-injected Gemini client, mocked integration tests, and configurable model names.

## References

- [Gemini API documentation](https://ai.google.dev/gemini-api/docs)
- [Gemini function calling](https://ai.google.dev/gemini-api/docs/function-calling)
- [Google Gen AI Python SDK](https://googleapis.github.io/python-genai/)
