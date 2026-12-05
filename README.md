# Multi-Tool AI Support Ticket Triage Agent

A bounded AI agent built with Python and the Google GenAI SDK that classifies customer support tickets, dynamically selects tools, retrieves simulated order information, checks refund eligibility, and drafts customer replies through iterative function calling.

**AI Engineering — Week 2 | SkillMe**

## Features

- Batch processing of 12 simulated customer support tickets.
- Classification into `billing`, `shipping`, `bug`, and `other`.
- Native Gemini function calling with three registered Python tools.
- Parallel and sequential tool-call support with manually managed conversation history.
- A five-tool-round safety cap per ticket.
- Argument validation, ticket-specific order ID checks, duplicate-call caching, and required-tool validation.
- API retry handling, console logging, and rotating file logs.
- JSON response validation, evaluation reports, and offline unit tests with mocked model responses.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python | Agent orchestration and business logic |
| Google GenAI SDK | Gemini API and native function calling |
| Gemini (`gemini-3.5-flash-lite`) | Ticket interpretation, tool selection, and reply generation |
| JSON | Ticket dataset, structured responses, evaluation reports |
| python-dotenv | Environment configuration |
| unittest / unittest.mock | Offline automated testing |
| logging | Application diagnostics |

## Architecture

```mermaid
flowchart TD
    A[tickets.json] --> B[ticket_loader.py]
    B --> C[main.py: Agent Orchestrator]
    P[prompts.py: System instructions] --> C
    D[tool_config.py: Tool declarations] --> C
    C --> E[Gemini API]
    E --> F{Function calls requested?}
    F -->|Yes| G{Within five-round limit?}
    G -->|Yes| H[Validate arguments and check cache]
    H --> I[Dispatch registered tools]
    I --> J[tools.py: Classification / Order lookup / Refund eligibility]
    J --> K[Append structured function responses]
    K --> C
    G -->|No| L[Stop and report safety warning]
    F -->|No| M[Validate required workflow and JSON]
    M --> N[Final category and drafted reply or failure status]
    C -.-> O[Logs and tool history]
```

## Available Tools

| Tool | Input | Output |
|---|---|---|
| `classify_ticket_category` | `text: str` | Keyword-based category suggestion |
| `lookup_order_status` | `order_id: str` | Simulated order details or not-found result |
| `check_refund_eligibility` | `order_id: str` | Eligibility decision and reason |

The refund tool only checks eligibility. It does not approve, issue, or process refunds. The example refund policy and order records are fictional.

## End-to-End Tool-Calling Flow

1. Load and validate a support ticket from `tickets.json`.
2. Serialize the ticket into a user message and initialize a fresh conversation history.
3. Send the history, system instructions, and three function declarations to Gemini using the native SDK.
4. Gemini returns text or one or more structured function-call requests.
5. Preserve the original model content, including any provider-specific metadata. Validate requested names and arguments against the registered tools and the current ticket.
6. Dispatch permitted calls to Python functions, or reuse successful cached results for duplicate calls. Record arguments, results, status, and round number.
7. Construct structured function-response parts with matching names and call IDs when supplied. Append all results from the current round to the conversation history.
8. Send the updated history back to Gemini. Repeat as necessary, allowing at most five tool-execution rounds and a final model request after the fifth round.
9. When no more calls are requested, validate the required workflow and final JSON. Return the category, drafted reply, status, and execution metadata. If the cap is reached or a handled failure occurs, return a failure status instead.

Gemini selects tools; the Python application validates and executes them. No agent framework is required.

### Example: Damaged Product Refund

For ticket `T001`, the recorded second evaluation executed the following sequence:

```text
Model request 1 -> classify_ticket_category -> billing
Model request 2 -> lookup_order_status(A125) -> Delivered
Model request 3 -> check_refund_eligibility(A125) -> eligible: true
Model request 4 -> final customer reply
```

This is an observed sequential workflow with three tool rounds. Other tickets, such as T009, demonstrated multiple calls in one model response.

Illustrative final output structure:

```json
{
  "ticket_id": "T001",
  "category": "billing",
  "reply": "We are sorry that your item arrived damaged. Your order qualifies for a refund under the current policy. Please contact support for the next steps."
}
```

## Getting Started

### Prerequisites

- Python 3.11 or a compatible version
- Git
- Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey)

### Installation (Windows PowerShell)

```powershell
git clone https://github.com/STRANGER-93/AI-ENGINEERING-TASK-.git
cd AI-ENGINEERING-TASK-
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `GEMINI_API_KEY` in `.env`. Do not commit your actual credentials. If necessary, update `MODEL_NAME` in `main.py` and the demo scripts to a Gemini model available to your API account.

### Run the agent

```powershell
python main.py
```

### Run offline tests

```powershell
python -m unittest test_tools test_agent -v
```

The planned test suite contains 35 tests covering order lookup, classification, refund eligibility, parallel and sequential calls, workflow validation, duplicate caching, malformed requests, API failure, and safety-cap boundaries. The command does not require live model requests.

### Verify the safety cap independently

```powershell
python -m unittest test_agent.TestAgent.test_safety_cap -v
```

This mocked test simulates repeated function calls, checks that the sixth round is rejected, and verifies the warning. A separate boundary test checks that a final response after five rounds is accepted.

### Run an evaluation

```powershell
python evaluate_agent.py --version my_evaluation
```

Evaluate a specific ticket:

```powershell
python evaluate_agent.py --version my_t003_run --ticket T003
```

Compare two recorded evaluations:

```powershell
python compare_evaluations.py --before baseline_v1 --after improved_v2
```

Choose new version names for new runs to preserve existing reports. Live runs require API access and may consume quota. Generated logs are stored in `logs/agent.log`.

## Recorded Evaluation Results

Both recorded evaluations used the same 12-ticket dataset and matching system-prompt hashes.

| Metric | Baseline run | Second run |
|---|---:|---:|
| Completed tickets | 8/12 | 11/12 |
| Completion rate | 66.67% | 91.67% |
| Classification accuracy (all tickets) | 66.67% | 91.67% |
| Tool-selection accuracy | 66.67% | 83.33% |
| Overall automated pass rate | 66.67% | 83.33% |

The second run recorded 28 logical model requests, 22 tool executions, no duplicate calls, and no tool execution errors. Tickets T009, T010, and T011 improved; T003 regressed by requesting an unnecessary refund check; T012 encountered an API rate limit (429).

These are observed differences between runs, not proof that a prompt modification caused an improvement. The matching prompt hashes prevent that attribution. A targeted prompt refinement and repeat evaluation for T003 are needed to verify behavioral improvement. See [EVALUATION.md](EVALUATION.md) for the detailed results, manual reply review, and remaining limitations.

Automated pass rates measure workflow and category correctness on the sample dataset; they do not establish the factual accuracy of every generated reply or production-level performance.

## Project Structure

```text
.
├── main.py                    # Multi-round agent orchestrator
├── tools.py                   # Python tool implementations
├── tool_config.py             # Function declarations and registry
├── prompts.py                 # Agent system prompt
├── agent_safety.py            # Validation, caching, logging
├── ticket_loader.py           # Dataset loading and validation
├── tickets.json               # 12 fictional support tickets
├── expected_results.json      # Evaluation reference labels
├── evaluate_agent.py          # Batch evaluation and JSON reporting
├── compare_evaluations.py     # Before/after comparison
├── test_tools.py              # Tool unit tests
├── test_agent.py              # Mocked agent tests
├── evaluations/               # Recorded evaluation reports
├── EVALUATION.md              # Evaluation analysis
├── requirements.txt          # Python dependencies
├── .env.example               # Environment variable template
├── .gitignore
└── README.md
```

Development demonstration scripts may also be retained in the repository.

## Safety and Limitations

- The agent is read-only and restricted to three registered tools.
- The five-round cap bounds tool-execution rounds, not individual calls within a round or total network duration.
- Keyword-based classification and required-tool rules may misinterpret nuanced or negated requests.
- Ticket order ID matching is not customer identity authentication or authorization.
- Prompt instructions and structural checks do not guarantee factual correctness; drafts require review.
- API availability and rate limits can interrupt live evaluation.
- All support records are fictional. Production deployment would require authorization, privacy safeguards, redacted logs, and real data integrations.

## Learning Outcomes

Native LLM function calling, schema design, manual agent orchestration, conversation-state management, deterministic business logic, prompt engineering, safety guardrails, mocking, behavioral evaluation, and regression analysis.

## References

- [Gemini Function Calling](https://ai.google.dev/gemini-api/docs/function-calling)
- [Google GenAI Python SDK](https://github.com/googleapis/python-genai)

---

Developed as part of the SkillMe AI Engineering learning assignment, extending the Week 1 single-tool implementation into a bounded multi-tool support agent.
