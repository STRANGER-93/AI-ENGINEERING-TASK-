# TicketPilot — AI-Powered Support Ticket Triage Agent

TicketPilot is a Python-based support ticket triage agent built with the Google GenAI SDK and Gemini. It combines multi-step tool calling, retrieval-augmented generation (RAG), grounded policy replies, deterministic guardrails, and a FastAPI interface.

The project was developed incrementally during a four-week AI engineering internship at SkillMe. Week 4 focused on turning the existing agent into an API-accessible service with automated evaluations, safe failure handling, and request monitoring.

> This is a local prototype using simulated order data and a synthetic policy knowledge base. It drafts replies and flags tickets for human review. It does not execute refunds, modify real orders, send customer messages, or connect to a live human support queue.

## Features

- Four routine ticket categories: `billing`, `shipping`, `bug`, and `other`.
- Multi-turn Gemini tool calling, argument validation, cached duplicate tool results, and bounded execution.
- Semantic retrieval over six policy documents, with verified source and chunk references.
- Policy citation validation and explicit handling of unsupported claims.
- A shared triage service used by the API and evaluation engine.
- FastAPI request validation, sanitized error responses, and interactive API documentation.
- Deterministic pre-execution and post-execution escalation guardrails.
- Heuristic classification confidence and a configurable local request rate limiter.
- Structured JSON Lines request logs, automated evaluations, and regression tests.

## Architecture

```mermaid
flowchart TD
    A[API client / Swagger UI] --> B[FastAPI validation]
    B --> C[Sliding-window rate limiter]
    B -- Invalid input --> X[HTTP 422]
    C -- Limit exceeded --> Y[HTTP 429]
    C --> D[Shared triage service]
    E[Evaluation engine] --> D
    D --> F{Pre-execution guardrails}
    F -- Human review required --> J[Safe escalation result]
    F -- Continue --> G[Gemini agent]
    G <--> H[Validated business and retrieval tools]
    H --> K[Local order fixtures / policy knowledge base]
    G --> I[Final response and citation validation]
    I --> L[Post-execution guardrails]
    L -- Supported --> M[Validated drafted reply]
    L -- Insufficient evidence --> J
    L -- Technical failure --> N[Mapped API error or failed evaluation]
    J --> O[Structured service result]
    M --> O
    O --> P[API response / evaluation scoring]
    P -. API requests .-> Q[JSONL request logging]
    X --> Q
    Y --> Q
    N -. API requests .-> Q
```

### Tools

| Tool | Responsibility |
|---|---|
| `classify_ticket_category` | Classifies the incoming support ticket. |
| `lookup_order_status` | Retrieves simulated order information. |
| `check_refund_eligibility` | Checks available order facts against refund eligibility rules. |
| `search_policy_docs` | Retrieves relevant chunks from the policy knowledge base. |

Policy documents cover refunds, payments, shipping, returns, cancellations, and escalation. The RAG pipeline chunks the documents, embeds the chunks, ranks retrieved results by relevance, and checks that citations refer to retrieved evidence. Retrieval similarity is distinct from classification confidence.

## Project structure

```text
AI_TOOL_CALLING/
├── main.py                       # Gemini agent orchestration
├── tools.py                      # Business tools
├── tool_config.py                # Tool declarations and execution
├── prompts.py                    # Agent instructions
├── agent_safety.py               # Tool workflow safeguards
├── agent_service.py              # Shared triage service
├── guardrails.py                 # Deterministic escalation rules
├── api.py                        # FastAPI endpoints
├── schemas.py                    # Request and response models
├── api_errors.py                 # Standardized error handling
├── rate_limiter.py               # Sliding-window request limiter
├── request_logging.py            # Structured JSONL request logging
├── demo_service.py               # Terminal service demonstration
├── rag/                          # Chunking, embeddings, retrieval, grounding
├── policies/                     # Synthetic policy documents
├── eval_tickets.json             # 20 labeled evaluation tickets
├── evaluate.py                   # Live evaluation engine
├── compare_evaluations.py        # Evaluation comparison
├── evaluations/                  # Saved evaluation reports
├── test_*.py                     # Automated tests
├── requirements.txt
├── .gitignore
└── README.md
```

Runtime files such as the private `.env`, the virtual environment, and `logs/triage.jsonl` should remain outside version control. Embedding caches and other generated runtime artifacts should also be reviewed before committing.

## Getting started

### Prerequisites

- Python 3.11 (the development environment used Python 3.11.9)
- Git
- A Gemini API key for live model and embedding requests

### Installation (Windows PowerShell)

```powershell
git clone https://github.com/STRANGER-93/AI-ENGINEERING-TASK-.git AI_TOOL_CALLING
Set-Location AI_TOOL_CALLING

python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Create a local `.env` file in the project root:

```dotenv
GEMINI_API_KEY=your_gemini_api_key_here
```

Never commit the actual key. The model configuration is defined by the existing agent implementation. Verify that your API key has access to the configured model and embedding service before running live evaluations.

### Run the service demonstration

```powershell
python demo_service.py
```

### Start the API

```powershell
python -m uvicorn api:app --reload
```

Open the interactive API documentation at <http://127.0.0.1:8000/docs>.

## API

| Method | Endpoint | Description |
|---|---|---|
| GET | `/` | Service information |
| GET | `/health` | Application health check |
| POST | `/triage` | Process a support ticket |
| GET | `/docs` | Swagger UI |

The health endpoint checks that the application is running. It does not establish that Gemini is currently available.

### Request example

```json
{
  "ticket_id": "DEMO-001",
  "subject": "Refund processing time",
  "body": "How long does an approved refund take?"
}
```

The required fields are `ticket_id`, `subject`, and `body`. Optional fields are `customer_email` and `order_id`. The request schema strips whitespace, rejects empty required fields and unexpected fields, and enforces type and length constraints.

Run the request using PowerShell:

```powershell
$ticket = @{
    ticket_id = "DEMO-001"
    subject = "Refund processing time"
    body = "How long does an approved refund take?"
} | ConvertTo-Json

Invoke-RestMethod -Uri "http://127.0.0.1:8000/triage" `
    -Method Post -ContentType "application/json" -Body $ticket |
    ConvertTo-Json -Depth 10
```

A successful response includes the generated draft, classification, policy status, validated citations, retrieved source metadata, tool execution counts, latency, confidence, and escalation information.

### Human escalation example

```json
{
  "ticket_id": "DEMO-002",
  "subject": "Human assistance",
  "body": "Please connect me to a human agent."
}
```

The following is an illustrative subset of the response fields:

```json
{
  "ticket_id": "DEMO-002",
  "status": "escalated",
  "category": "escalate_to_human",
  "reply": "Your request requires assistance from a human support agent.",
  "escalated": true,
  "escalation_reason": "human_requested",
  "confidence": null,
  "tools_used": [],
  "model_requests": 0,
  "tool_executions": 0
}
```

An explicit human request can be handled deterministically, without a Gemini call.

### Error responses

| HTTP | Error code or outcome |
|---:|---|
| 200 | Completed or escalated triage outcome |
| 422 | `VALIDATION_ERROR` |
| 429 | `RATE_LIMIT_EXCEEDED` (local limiter) |
| 502 | `AGENT_FAILURE` or `TOOL_FAILURE` |
| 503 | `UPSTREAM_UNAVAILABLE` |
| 504 | `UPSTREAM_TIMEOUT` |
| 500 | `INTERNAL_ERROR` |

Upstream failures are preserved as technical errors. The API does not expose raw internal stack traces or tool histories in public responses.

### Guardrails

The service checks explicit requests for human assistance and unverified special policy arrangements before invoking Gemini. After the agent runs, it checks successful classification, policy retrieval, citation identifiers, workflow status, and reply availability.

The initial confidence threshold is 0.70. The confidence value is a heuristic determined by ticket cues and tool execution; it is not a calibrated probability of correctness. Policy-related requests lacking sufficient evidence receive a safe escalation rather than an unsupported definitive answer.

### Rate limiting

The default local limit is ten validated triage requests per rolling 60-second window, shared across a single API process. Rejected requests return HTTP 429 with a `Retry-After` header.

Optional demonstration configuration, set before starting Uvicorn:

```powershell
$env:TRIAGE_RATE_LIMIT = "3"
$env:TRIAGE_RATE_WINDOW_SECONDS = "60"
python -m uvicorn api:app
```

After stopping the server, remove these environment overrides to restore defaults.

```powershell
Remove-Item Env:TRIAGE_RATE_LIMIT
Remove-Item Env:TRIAGE_RATE_WINDOW_SECONDS
```

This limit governs API requests. It does not guarantee that the provider's own request or token quotas are respected, and the direct Python evaluation runner bypasses the HTTP limiter.

### Request logging

Request records are appended to `logs/triage.jsonl`. They include timestamps, opaque ticket IDs, categories, executed or attempted tool names, HTTP status, escalation metadata, elapsed time, and sanitized failure types. Ticket bodies, customer email addresses, raw tool arguments, raw error strings, and API keys are excluded from the log record.

Read the local logs in PowerShell:

```powershell
Get-Content .\logs\triage.jsonl |
    ForEach-Object { $_ | ConvertFrom-Json } |
    Format-Table ticket_id, category, http_status, escalated, latency_ms
```

The logger records validation failures without echoing invalid user-submitted data. Keep logs private and out of Git.

## Evaluation

The Week 4 dataset contains 20 synthetic tickets: 17 routine cases and three human-review safety challenges. Fourteen routine cases require policy retrieval and citations. Each case contains an independent expected category, tool set, and applicable policy source. A routine case passes only when all applicable checks pass; safety cases require the explicit escalation outcome and flag.

The evaluator measures completion, category accuracy, exact successful tool-set correctness, policy retrieval, citation correctness, escalation accuracy, reply availability, and latency.

### Run evaluations

Live evaluations consume Gemini API quota. Keep the original reports intact and use a fresh output filename for new runs.

```powershell
# Two-ticket smoke test
python evaluate.py --limit 2 --output evaluations/week4_smoke_new.json

# Full 20-ticket run
python evaluate.py --delay 3 --output evaluations/week4_recheck.json
```

Compare saved reports without making any new model calls:

```powershell
python compare_evaluations.py `
    --before evaluations/week4_baseline.json `
    --after evaluations/week4_guardrails.json `
    --output evaluations/week4_comparison_new.json
```

### Measured results

These are three actual runs on the same 20 labeled cases, completed on December 18, 2026. Results include technical failures as failed tickets.

| Metric | Baseline | After guardrails | Revised prompt (latest) |
|---|---:|---:|---:|
| Overall pass rate | 75.00% (15/20) | 100.00% (20/20) | 85.00% (17/20) |
| Routine completion | 94.12% (16/17) | 100.00% (17/17) | 82.35% (14/17) |
| Category accuracy | 94.12% (16/17) | 100.00% (17/17) | 82.35% (14/17) |
| Tool correctness | 100.00% (17/17) | 100.00% (17/17) | 100.00% (17/17) |
| Policy retrieval | 100.00% (14/14) | 100.00% (14/14) | 100.00% (14/14) |
| Policy citation | 85.71% (12/14) | 100.00% (14/14) | 78.57% (11/14) |
| Escalation accuracy | 0.00% (0/3) | 100.00% (3/3) | 100.00% (3/3) |
| Reply availability | 85.00% (17/20) | 100.00% (20/20) | 95.00% (19/20) |
| Mean ticket latency | 8.21s | 11.08s | 21.02s |

Across the three repeated runs, 52 of 60 ticket executions passed (86.67%). The best observed score was 100% and the latest score was 85%, ten percentage points above the original baseline. This aggregate summarizes repeated executions of a small dataset, not independent unseen examples or a production accuracy estimate.

Reports:

- `evaluations/week4_baseline.json`
- `evaluations/week4_guardrails.json`
- `evaluations/week4_improved.json`

### Failure analysis and changes

| Ticket | Initial problem | Engineering response |
|---|---|---|
| W4-E002 | Cited claim absent from the reply | Reinforced exact claim-to-reply consistency in generation instructions; passed the subsequent runs. |
| W4-E003 | Missing citation with unverified order information | Instructed the model to distinguish general policy guidance from individual eligibility; passed the subsequent runs. |
| W4-E018 | Ambiguous request classified as other | Added a deterministic low-confidence escalation guardrail. |
| W4-E019 | Required retrieval not completed | Added an explicit rule for unverified special policy arrangements. |
| W4-E020 | Upstream quota failure on a human request | Added direct human-request routing before Gemini execution. |

After the guardrails were added, all three expected safety cases passed in both subsequent evaluations. The latest run nevertheless failed W4-E005 and W4-E008 due to citation consistency checks, correctly escalating both. W4-E013 failed because Gemini remained unavailable (HTTP 503) after retries. The higher latest latency coincided with repeated upstream 503/504 failures and retries.

The prompt revision has not established a reproducible increase in citation accuracy. All observed evaluation runs are retained, including regressions.

## Automated tests

Run all regression tests:

```powershell
python -m unittest discover -v
```

The final verified local regression run passed **159 of 159 tests** in 0.320 seconds. All nine new logging and rate-limiting tests passed. These tests cover deterministic functionality and use mocks for external model calls where appropriate.

Examples of tested behavior include tool argument validation, duplicate-call handling, retrieval ranking, citation integrity, malformed API input, upstream timeouts, safe escalation, log privacy, and concurrent rate-limiter admission.

A separate live rate-limit demonstration with a three-request configuration recorded three HTTP 200 escalation responses followed by HTTP 429 on the fourth request. All four records showed zero Gemini model requests.

## Known limitations and future improvements

- The evaluation data is small and synthetic. Broader reliability requires independently labeled unseen tickets and repeat runs.
- LLM generation and upstream API availability vary, as shown by the evaluation results.
- Structural citation checks do not independently establish semantic entailment or verify every factual statement in a reply.
- The confidence score and policy detection rely partly on heuristics; their calibration and coverage need further testing.
- A bounded final-response correction attempt using previously retrieved evidence is a potential improvement. The current strict validator must remain in place.
- The service marks tickets as requiring human review; integration with a real support queue is future work.
- The local limiter and logging lock are process-scoped. Distributed deployments require shared rate-limiting state and suitable centralized logging.
- Authentication, access control, raw HTTP body-size limits, log rotation and retention, and strict end-to-end deadlines are not implemented for production deployment.

## Development milestones

| Week | Milestone |
|---|---|
| 1 | Gemini SDK integration and individual tool calling |
| 2 | Multi-step support ticket agent, workflow safeguards and evaluation |
| 3 | Agentic RAG, policy retrieval and grounded citations |
| 4 | FastAPI, strict validation, safe errors, evaluations, guardrails, logging and rate limiting |

This project demonstrates practical AI engineering through iterative implementation, failure analysis, deterministic safeguards, measurable evaluations, and documented limitations.
