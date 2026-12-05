# Agent Evaluation and Behavioral Improvement

## 1. Evaluation Setup

The objective of this evaluation was to assess the classification accuracy, tool-selection behavior, workflow completion, and response quality of the multi-tool AI support ticket triage agent developed during Week 2.

| Component | Configuration |
|---|---|
| Model | `gemini-3.5-flash-lite` |
| SDK | Google GenAI Python SDK |
| Dataset | 12 simulated customer support tickets |
| Categories | `billing`, `shipping`, `bug`, `other` |
| Maximum tool-call rounds | 5 per ticket |
| Execution | Manual, multi-round function calling |
| Baseline report | `evaluations/baseline_v1.json` |
| Second evaluation report | `evaluations/improved_v2.json` |

### Available Tools

- `classify_ticket_category(text: str)` — suggests a category using keyword-based rules.
- `lookup_order_status(order_id: str)` — retrieves simulated order information.
- `check_refund_eligibility(order_id: str)` — evaluates refund eligibility using predefined rules; does not process refunds.

## 2. Evaluation Methodology

The agent was evaluated against manually defined expected categories and tool sets stored in `expected_results.json`. Both runs covered the same 12 ticket IDs.

- **Completion rate:** percentage of tickets with a `completed` status.
- **Classification accuracy:** percentage of all tickets that completed with the expected category.
- **Tool-selection accuracy:** percentage of tickets for which the expected tools succeeded, no unexpected tools were requested, and no tool errors were recorded.
- **Overall pass rate:** percentage of tickets satisfying all three automated criteria.

Failed or incomplete tickets remain in the denominator. These metrics measure performance on the sample dataset, not general production accuracy. Automated checks do not establish factual accuracy or quality of the drafted replies, which were also reviewed manually.

## 3. Evaluation Results

| Metric | Baseline V1 | Second run (`improved_v2`) | Change |
|---|---:|---:|---:|
| Tickets evaluated | 12 | 12 | — |
| Completed tickets | 8 | 11 | +3 |
| Completion rate | 66.67% | 91.67% | +25.00 pp |
| Correct classifications | 8 | 11 | +3 |
| Classification accuracy | 66.67% | 91.67% | +25.00 pp |
| Correct tool selections | 8 | 10 | +2 |
| Tool-selection accuracy | 66.67% | 83.33% | +16.67 pp |
| Passed tickets | 8 | 10 | +2 |
| Overall pass rate | 66.67% | 83.33% | +16.67 pp |

*pp = percentage points. Changes are calculated from the underlying ticket counts; the comparison script displays +16.66 pp for the last two percentage metrics because it subtracts already-rounded percentages.*

### Second-run execution statistics

| Metric | Observed result |
|---|---:|
| Logical model requests | 28 |
| Processed tool requests | 22 |
| Tool dispatcher executions | 22 |
| Duplicate calls | 0 |
| Tool errors | 0 |
| Average tool rounds per ticket | 1.33 |
| Maximum observed tool rounds | 3 |
| Tickets with API errors | 1 |

The 28 model requests represent logical requests; HTTP retries are not included in this counter. No duplicate calls or tool execution errors were recorded during this run.

## 4. Ticket-by-Ticket Evaluation

| Ticket | Expected category | V1 prediction | Second-run prediction | V1 result | Second-run result | Comparison |
|---|---|---|---|---|---|---|
| T001 — Damaged product refund | billing | billing | billing | PASS | PASS | Unchanged |
| T002 — Delayed delivery | shipping | shipping | shipping | PASS | PASS | Unchanged |
| T003 — Charged twice | billing | billing | billing | PASS | FAIL | Regressed |
| T004 — Application crashes | bug | bug | bug | PASS | PASS | Unchanged |
| T005 — Product information | other | other | other | PASS | PASS | Unchanged |
| T006 — Refund request without ID | billing | billing | billing | PASS | PASS | Unchanged |
| T007 — Order tracking | shipping | shipping | shipping | PASS | PASS | Unchanged |
| T008 — Checkout error | bug | bug | bug | PASS | PASS | Unchanged |
| T009 — Refund for cancelled order | billing | None | billing | FAIL | PASS | Improved |
| T010 — Unknown order status | shipping | None | shipping | FAIL | PASS | Improved |
| T011 — Late delivery and refund | billing | None | billing | FAIL | PASS | Improved |
| T012 — Business hours | other | None | None | FAIL | FAIL | Unchanged |

### Observed improvements

Three previously failing tickets passed during the second evaluation:

- **T009:** The agent completed the order lookup and refund eligibility checks that were missing from the baseline. It correctly categorized the ticket as `billing` and identified the cancelled order as eligible for a refund.
- **T010:** The agent completed classification and order lookup. It correctly categorized the ticket as `shipping`, acknowledged that order `A999` was not found, and requested a corrected order ID.
- **T011:** The agent completed all three required tools, categorized the mixed delivery/refund request as `billing`, and correctly explained that the shipped order was not yet eligible for a refund.

The baseline comparison establishes that these tickets previously lacked required tool results and final categories. Their original failure causes cannot be determined from the comparison output alone.

## 5. Verification of Multi-Tool and Multi-Round Execution

The second evaluation provides direct evidence that the agent supports both sequential and parallel function calling.

### Sequential function calling — T001

| Model request | Tool or response | Observed result |
|---|---|---|
| 1 | `classify_ticket_category` | `billing` |
| 2 | `lookup_order_status` | Order `A125`: Delivered |
| 3 | `check_refund_eligibility` | Eligible: `true`; within the 30-day window |
| 4 | Final response | Valid billing category and refund-related draft |

The ticket completed after three separate tool-call rounds and four logical model requests. This demonstrates that the agent continues execution after receiving earlier tool results rather than stopping after its first tool call.

### Parallel function calling — T009

During its first model response, the agent requested all three tools:

1. `classify_ticket_category`
2. `lookup_order_status`
3. `check_refund_eligibility`

Python executed the tools and returned their results together. The second model request produced the final reply. The ticket completed in one tool-call round with three tool requests.

These examples satisfy the multi-tool execution requirement on the observed run.

## 6. Identified Behavioral Issue — T003

### Ticket details

- **Ticket ID:** T003
- **Subject:** Charged twice
- **Order ID:** A124
- **Customer complaint:** My credit card was charged twice for the same purchase.

### Expected behavior

The agent should classify the complaint as `billing`, retrieve the relevant order information, acknowledge that the duplicate payment cannot be verified using the available tools, and recommend billing support review.

Expected tools:

- `classify_ticket_category`
- `lookup_order_status`

### Observed behavior

During the second evaluation, Gemini correctly classified the ticket as `billing` and retrieved the order status. However, it also requested `check_refund_eligibility`, despite the absence of an explicit refund request.

| Component | Expected | Observed |
|---|---|---|
| Category | billing | billing |
| Order lookup | Required | Completed |
| Refund eligibility check | Not required | Executed unnecessarily |
| Missing tools | None | None |
| Unexpected tools | None | `check_refund_eligibility` |
| Automated evaluation | PASS | FAIL |

The order lookup returned `Processing`, while the unnecessary refund check returned `eligible: true` because the order had not shipped.

**Actual drafted reply:**

> Hello Sumina, I understand your concern about being charged twice for order A124. I have verified your order status and checked refund eligibility for you. Since your order is currently processing, I recommend reaching out to our billing support team to resolve the duplicate charge promptly.

The reply correctly recommends billing support and does not claim that the duplicate charge was independently verified. However, the refund check was unnecessary: order refund eligibility does not establish whether a duplicate payment occurred.

### Likely cause

The system prompt and refund tool description may not sufficiently distinguish general billing complaints from explicit refund requests. The model may interpret a duplicate charge as a potential refund scenario. This is a plausible explanation, not a confirmed account of the model's internal reasoning.

## 7. Proposed Prompt Refinement and Verification

Add the following instructions under `# TOOL SELECTION RULES` in `prompts.py`:

```text
Distinguish payment complaints from refund requests.

For duplicate charges, incorrect charges, and other payment
complaints without an explicit refund or reimbursement request,
call the classification tool and, if an order ID is available,
the order lookup tool only.

Do not call check_refund_eligibility merely because a ticket
belongs to the billing category.

Use check_refund_eligibility only when the customer explicitly
requests a refund, reimbursement, or asks whether a refund is
available for an order.

Order lookup and refund eligibility checks cannot verify
individual payment transactions or duplicate charges. If payment
verification is required, recommend billing support review.
```

### Verification procedure

After applying the refinement, rerun T003 when API capacity is available:

```powershell
python evaluate_agent.py --version refined_t003 --ticket T003
python compare_evaluations.py --before improved_v2 --after refined_t003
```

Then run the full dataset to check for regressions:

```powershell
python evaluate_agent.py --version refined_v3
python compare_evaluations.py --before improved_v2 --after refined_v3
python -m unittest test_tools test_agent -v
```

The expected result is a correct `billing` category, only the two required tools, no unsupported payment claims, and a passing evaluation for T003. The explicit refund scenarios T001, T009, and T011 should continue to use all three tools.

**Verification status: Pending.** No post-refinement execution results were supplied. The comparison of `baseline_v1` and `improved_v2` reported matching system prompt hashes, so the observed improvement cannot be attributed to a system prompt change. A tool-description change is also not established by the supplied logs. The assignment's requirement for a verified behavioral fix remains open until the change and subsequent result are recorded.

## 8. API Rate-Limit Failure — T012

T012 asked about customer support operating hours during weekends. During the second run, its initial Gemini request failed with HTTP status `429`.

The retry mechanism performed two retries with delays of one and two seconds. After the third unsuccessful attempt, the agent terminated the ticket gracefully with the `api_error` status.

```text
[WARNING] API error 429. Retrying in 1 second(s).
[WARNING] API error 429. Retrying in 2 second(s).
[ERROR] Gemini API failed | Ticket: T012 | Code: 429
```

No classification or reply was produced. This is an API availability/resource-limit failure, not evidence of an incorrect model-generated category. The logs do not establish whether the limit was per-minute, daily, or another resource constraint.

T012 remains a failure in the end-to-end metrics. Among the 11 completed tickets, classification accuracy was 100% (11/11), and 10/11 (90.91%) passed the complete automated evaluation. These conditional metrics are supplementary and do not replace the all-ticket results.

A targeted rerun can be performed when API capacity is restored:

```powershell
python evaluate_agent.py --version retry_t012 --ticket T012
```

## 9. Manual Reply Review

Most completed replies were concise, professional, and consistent with the retrieved order status or refund eligibility. T006 correctly requested a missing order ID, T010 acknowledged an unknown order, and T011 accurately communicated refund ineligibility while the order was in transit.

The manual review also identified limitations not captured by the automated evaluation:

| Ticket(s) | Observation | Recommended improvement |
|---|---|---|
| T001, T007, T009 | Some wording implies that support or fulfillment actions are underway or promises future handling that the available tools cannot verify. | Recommend a next step without implying an action has already occurred or promising an outcome. |
| T004 | The reply says the technical issue is being investigated, although no escalation tool is available. | Request diagnostic information or recommend contacting technical support. |
| T005 | The reply claims that many products are available in multiple colors and sizes without a product catalog tool. | Acknowledge that availability cannot be verified and ask which product the customer is interested in. |
| T003, T007, T009, T011 | Replies use customer names from the order database despite differences between ticket email names and order-record names. | Use a neutral greeting; do not assume customer identity without verification. |
| T004, T006, T008 | Replies infer names from email addresses. | Avoid treating an email username as a verified customer name. |

These observations show why structural validation and tool-selection accuracy are not sufficient substitutes for manual factual review. The project uses synthetic data and does not implement customer authentication or verify order ownership.

## 10. Safety Cap and Regression Testing

The implementation includes a five-round safety cap, tool argument validation, duplicate-call caching, workflow validation, and API retry handling. Phase 6 includes deterministic tests for repeated model requests and final-response acceptance after five tool rounds.

The supplied live evaluation did not reach the safety cap; the maximum observed was three rounds. Therefore, this run does not independently verify the safety cap. The deterministic test can be run separately:

```powershell
python -m unittest test_agent.TestAgent.test_safety_cap -v
python -m unittest test_tools test_agent -v
```

The planned suite contains 35 tests if all prior test cases were implemented. Actual passing test output was not supplied for this evaluation and should be recorded before claiming verification.

## 11. Conclusion

The second evaluation demonstrated that the multi-tool triage agent can process a diverse support ticket dataset, perform sequential and parallel tool calling, handle missing and unknown order IDs, and recover gracefully from API failures.

Compared with the baseline, the completion rate increased from 66.67% to 91.67%, and the overall automated pass rate increased from 66.67% to 83.33%. Three tickets improved from failure to pass, one regressed due to unnecessary tool selection, and one remained incomplete due to an API error.

These findings represent an observed improvement between two runs, not a verified causal improvement from prompt engineering. The matching system prompt hashes, small synthetic dataset, API rate limits, and variability of model behavior limit the conclusions that can be drawn.

The next step is to apply the targeted T003 prompt refinement, verify the corrected tool selection, rerun the full dataset, and record actual regression-test results. This will complete the evidence required for a verified behavioral improvement.
