# TicketPilot — Week 3 evaluation

## Initial full run: `rag_v1`

Command: `python evaluate_rag.py --version rag_v1`

| Metric | Observed result |
|---|---:|
| Total tickets | 15 |
| Completed and automated passes | 8 (53.33%) |
| Failed tickets | 7 |
| Classification accuracy | 53.33% |
| Tool selection accuracy | 66.67% |
| Required tool coverage | 66.67% |
| Policy status accuracy | 53.33% |
| Policy retrieval execution | 6 / 10 (60.00%) |
| Expected source retrieval hit | 5 / 9 (55.56%) |
| Expected source citation | 4 / 9 (44.44%) |
| Citation validation | 4 / 4 (100%) |
| Unsupported policy success | 1 / 1 (100%) |
| Model requests (reported) | 32 |
| Tool requests/executions | 24 / 24 |
| Duplicate calls / tool errors | 0 / 0 |
| Average tool rounds | 1.13 |
| Cache reuse | PASS, 6 of 6 |
| Document embedding calls during evaluation | 0 |
| Manual grounding accuracy | Not scored by evaluator |

The automated pass rate among tickets not blocked by HTTP 429 was 8 / 11 (72.73%). The conditional expected-source hit rate among supported-policy tickets with successful retrieval was 5 / 5. These supplementary metrics do not replace the overall rates.

## Per-ticket outcomes

| Ticket | Result | Notes |
|---|---|---|
| T001 | FAIL | All four tools succeeded, refund source retrieved; cited claim absent from reply |
| T002 | FAIL | Required policy retrieval skipped |
| T003 | FAIL | Required policy retrieval skipped |
| T004 | PASS | Application crash; no policy retrieval required |
| T005 | PASS (automated) | Product options asserted without verified inventory evidence |
| T006 | PASS (automated) | Refund source retrieved; citation supports order ID request but not the stated 30-day condition |
| T007 | PASS | Order tracking |
| T008 | FAIL | HTTP 429 |
| T009 | FAIL | HTTP 429 |
| T010 | FAIL | HTTP 429 |
| T011 | FAIL | HTTP 429 |
| T012 | PASS | Support hours supported by escalation policy |
| T013 | PASS | Unsupported lifetime guarantee correctly unconfirmed |
| T014 | PASS | Refund processing timeline supported |
| T015 | PASS (automated) | Shipping timeline accurate; citation omits support for additional policy clauses |

## Assignment acceptance criteria

- Refund reply cites a real policy: demonstrated by T014.
- Unsupported policy is not fabricated: demonstrated by T013.
- Repeated execution reuses embeddings: six cache hits, zero new document embeddings.
- At least three tickets perform retrieval before drafting: demonstrated by T006, T012, T014, and T015.

## Optional top-k retrieval experiment (partial)

| Query | Top-1 | Additional sources at top-3 |
|---|---|---|
| Refund for delayed shipment | Refund 0.6895 | Shipping 0.6759; cancellation 0.6518 |
| Approved refund overdue after eight business days | Refund 0.6525 | Return 0.6095; escalation 0.6056 |

Top-3 broadens coverage in multi-policy queries, but additional results may be less relevant. Only two queries were evaluated, and generated replies were not compared at fixed top-k values, so the complete optional stretch goal has not been demonstrated.

## Follow-up work

1. Clarify mandatory retrieval for delayed delivery and duplicate charges in the system prompt.
2. Make claim/evidence formatting explicit and require evidence for every policy statement.
3. Avoid asserting unverified product information, inventory, or completed support actions.
4. Retest failed cases after API quota becomes available, retaining the initial report and recording new results separately.
5. Run the full offline regression suite and document its actual output; it is not included in the supplied live evaluation log.
