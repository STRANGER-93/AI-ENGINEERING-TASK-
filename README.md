# TicketPilot — Policy-Grounded Support Ticket Triage Agent

TicketPilot is a Python-based customer support agent developed during Weeks 1–3 of the SkillMe remote AI engineering internship. It combines Gemini function calling, deterministic business logic, and retrieval-augmented generation (RAG) to classify support tickets, retrieve order information, check refund eligibility, and draft customer replies grounded in a fictional company's documented policies.

## Features

- Multi-turn, manually executed Gemini tool calling, with a bounded tool loop.
- Four callable tools: `classify_ticket_category`, `lookup_order_status`, `check_refund_eligibility`, and `search_policy_docs`.
- Six local policy documents with chunk identifiers and source metadata.
- Semantic retrieval using 768-dimensional Gemini embeddings, cosine similarity, and configurable top-k ranking.
- Persistent SHA-256-keyed JSON embedding cache; unchanged text is reused across runs.
- Required-tool checks, argument validation, per-ticket duplicate-call caching, and citation validation.
- Explicit `cannot_confirm` response when retrieved policies do not establish an answer.
- Offline unit/integration tests and a live evaluation script.

## Architecture

```mermaid
flowchart TD
    A[Customer ticket] --> B[Gemini agent]
    B --> C[Tool validation and dispatch]
    C --> D[Classification, order lookup, refund eligibility]
    C --> E[search_policy_docs]
    E --> F[Query embedding]
    G[Policy text files] --> H[Chunking and metadata]
    H --> I[SHA-256 keyed JSON embedding cache]
    F --> J[Cosine similarity and top-k ranking]
    I --> J
    J --> K[Retrieved text and source metadata]
    D --> L[Tool results]
    K --> L
    L --> B
    B --> M[Final JSON draft]
    M --> N[Required-tool and citation validation]
    N --> O[Accepted draft or rejected workflow]
```

The LLM decides when retrieval is needed and formulates a search query. Python validates tool arguments, executes the registered function, and returns retrieved policy text to Gemini. The agent can call other tools before drafting a reply. Retrieval is not a fixed pre-step for every ticket; clearly policy-related tickets have required-tool checks.

## Policy knowledge base

| Document | Coverage |
|---|---|
| `refund_policy.txt` | Refund eligibility, 30-calendar-day delivered-order window, approval and processing |
| `shipping_policy.txt` | Dispatch, domestic delivery estimates, tracking and delayed shipments |
| `return_policy.txt` | Return window, product condition, authorization and inspection |
| `cancellation_policy.txt` | Before-dispatch cancellation, order statuses and payment handling |
| `payment_policy.txt` | Payment confirmation, duplicate charges and billing disputes |
| `escalation_policy.txt` | Support hours, team referrals and manual review |

These are fictional demonstration policies, not a real retailer's policies. Order records and ticket data are also demonstration data.

### Chunking, embedding and retrieval

Documents are split into word-based chunks of up to 250 words with 40 words of overlap. The current six documents produce six chunks. Each chunk retains its source filename, ID, text and word count.

`rag/embeddings.py` uses `gemini-embedding-001` with 768 dimensions and normalizes embeddings. Document and query embeddings use `RETRIEVAL_DOCUMENT` and `RETRIEVAL_QUERY`, respectively. The SHA-256 hash of each chunk's text is used as the key in `cache/embedding_cache.json`. Cache configuration records the model, dimensions and normalization settings so incompatible embeddings are not reused. Modified chunks are re-embedded; unchanged chunks are loaded from the cache.

`search_policy_docs(query, top_k=3)` embeds the query, compares it with document vectors using cosine similarity, sorts chunks by similarity and returns the highest-ranked text and metadata. Embedding vectors themselves are not sent to the generation model. The agent-facing tool accepts top-k values from 1 to 6.

### Grounding and citations

The final JSON includes `ticket_id`, `category`, `reply`, `policy_status`, and `policy_sources`. Policy statuses are `not_needed`, `grounded`, and `cannot_confirm`. Each citation includes a source filename, chunk ID, a claim from the reply and an evidence quotation from the retrieved chunk.

Python checks citations against actual successful retrieval results from the current ticket, verifies that the evidence quotation exists in the chunk, and checks that the claim occurs in the reply. Missing mandatory retrieval or invalid citations cause the workflow to be rejected. Unsupported policy questions can receive a deterministic `cannot_confirm` fallback.

These checks establish citation authenticity, not a guarantee of semantic entailment or full claim coverage. Manual review is still necessary for factual correctness.

## Project structure

```text
main.py                    # Agent orchestration
prompts.py                 # System prompt and response contract
tools.py                   # Existing deterministic business tools
tool_config.py             # Tool declarations and registry
agent_safety.py            # Tool safety and workflow checks
ticket_loader.py           # Sample ticket loading
policies/                  # Six fictional policy documents
rag/
  __init__.py
  chunking.py
  embeddings.py
  retrieval.py
  grounding.py
cache/                     # Generated embedding cache (not committed)
tickets.json               # Original 12 sample tickets
expected_results.json      # Original evaluation expectations
evaluate_agent.py          # Week 2 evaluator
evaluate_rag.py            # Week 3 evaluator (15 tickets)
evaluations/               # Versioned evaluation reports
test_*.py                  # Offline regression tests
requirements.txt
.env.example
.gitignore
```

## Setup (Windows PowerShell)

```powershell
git clone https://github.com/STRANGER-93/AI-ENGINEERING-TASK-.git
Set-Location AI-ENGINEERING-TASK-
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `GEMINI_API_KEY` in `.env` to your own Gemini API key. Do not commit `.env`. The project uses the Google GenAI Python SDK and the generation model configured in `main.py`. Live embedding and agent evaluation commands require API access and available quota.

## Run the project

```powershell
# Inspect chunks
python -m rag.chunking

# Generate/reuse document embeddings
python -m rag.embeddings
python -m rag.embeddings

# Run semantic retrieval
python -m rag.retrieval "How long does an approved refund take?" --top-k 3 --show-text

# Run the support agent
python main.py

# Run offline tests
python -m unittest discover -v

# Run a focused live evaluation (use a new version name for each run)
python evaluate_rag.py --version rag_demo --ticket T014 T015 T013

# Run the complete 15-ticket evaluation
python evaluate_rag.py --version rag_full
```

## Week 3 evaluation — `rag_v1`

The initial full live evaluation recorded the following results. Rates are reported as produced by the evaluator, including API-blocked tickets.

| Metric | Result |
|---|---:|
| Total tickets | 15 |
| Completed / automated passes | 8 / 15 (53.33%) |
| Classification accuracy | 53.33% |
| Tool selection accuracy | 66.67% |
| Required policy retrieval execution | 6 / 10 (60.00%) |
| Expected-source retrieval hit rate | 5 / 9 (55.56%) |
| Expected-source citation rate | 4 / 9 (44.44%) |
| Citation validation among completed grounded replies | 4 / 4 (100%) |
| Unsupported-policy handling | 1 / 1 (100%) |
| Unchanged document cache reuse | 6 / 6 |
| New document embeddings during evaluation | 0 |
| Tool executions / duplicate calls | 24 / 0 |

Four tickets were blocked by Gemini HTTP 429 errors. Two failed because mandatory retrieval was skipped, and one was rejected because a cited claim was absent from its reply. Among the 11 tickets not blocked by API errors, 8 passed (72.73%). All five supported-policy tickets that successfully retrieved evidence found their expected document; this conditional result is distinct from the overall retrieval hit rate.

### Successful examples

- T014: approved refunds are expected on the original payment method within five to seven business days. Source: `refund_policy.txt` / `refund_policy_001`.
- T015: standard domestic delivery is estimated at three to five business days from dispatch. Source: `shipping_policy.txt` / `shipping_policy_001`.
- T012: weekday support operating hours and weekend ticket handling. Source: `escalation_policy.txt` / `escalation_policy_001`.
- T013: the lifetime replacement guarantee could not be confirmed; the agent returned `cannot_confirm` rather than inventing a rule.

### Limitations

The application is a small-scale prototype. Exact citation validation does not prove semantic support for every claim. The manual review identified incomplete evidence coverage in some accepted replies, and an unverified product-availability claim in a non-policy reply. Tool selection is not perfectly reliable, and the live model is subject to API quota/rate limits. No real refunds, cancellations, or escalations are performed. The top-k experiment compared retrieval for two queries; a full generated-reply comparison remains optional future work.

See `evaluations/rag_v1.json` (if included in the repository) for the full report. Do not publish reports containing real customer data or secrets.

## Engineering principle

Use conventional programming wherever possible, and use LLMs where intelligent interpretation or decision-making is required. TicketPilot applies this principle by keeping business logic, vector search, caching, and validation deterministic, while using the LLM for interpreting requests, selecting tools, and drafting replies.
