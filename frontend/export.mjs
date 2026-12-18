// Run from frontend/. Only export reviewed synthetic fields to the public bundle.
import { readFileSync, writeFileSync } from "node:fs";
import assert from "node:assert/strict";
const read = (file) => JSON.parse(readFileSync("../" + file + ".json", "utf8"));
const tickets = read("eval_tickets").map(
  ({ ticket: { ticket_id, subject, body, order_id } }) => ({
    ticket_id,
    subject,
    body,
    order_id,
  }),
);
const round = (n) => Math.round(n * 100) / 100;
["baseline", "guardrails", "improved"].forEach((name, index) => {
  const { results, summary, started_at } = read("evaluations/week4_" + name);
  assert.deepEqual(
    results.map((x) => x.ticket_id),
    tickets.map((t) => t.ticket_id),
  );
  const passed = results.filter((x) => x.passed).length;
  assert.equal(passed, [15, 20, 17][index]);
  assert.equal(summary.passed_tickets, passed);
  assert.equal(summary.total_tickets, results.length);
  assert.equal(
    summary.overall_pass_rate,
    round((100 * passed) / results.length),
  );
  assert.equal(
    summary.average_latency_ms,
    round(results.reduce((sum, x) => sum + x.latency_ms, 0) / results.length),
  );
  for (const [key, metric] of Object.entries(summary.metrics)) {
    const applicable = results.filter(
      (x) => typeof x.checks[key] === "boolean",
    );
    const count = applicable.filter((x) => x.checks[key]).length;
    assert.deepEqual(metric, {
      passed: count,
      total: applicable.length,
      percentage: round((count * 100) / applicable.length),
    });
  }
  if (index !== 1) return;
  results.forEach(({ ticket_id, actual, latency_ms }, i) => {
    const { category, status, escalation_reason } = actual;
    const {
      reply,
      tools,
      confidence,
      confidence_basis,
      policy_status,
      policy_sources,
      retrieved_policies,
      tool_trace,
      escalated,
    } = actual;
    assert(tool_trace.every((t) => t.status === "success"));
    const orderedTools = [...new Set(tool_trace.map((t) => t.tool))];
    assert.deepEqual([...orderedTools].sort(), tools);
    tickets[i].output = {
      ticket_id,
      category,
      status,
      escalated,
      escalation_reason,
      reply,
      tools_used: orderedTools,
      confidence,
      confidence_basis,
      policy_status,
      policy_sources: policy_sources.map(
        ({ source, chunk_id, claim, evidence }) => ({
          source,
          chunk_id,
          claim,
          evidence,
        }),
      ),
      retrieved_policies: retrieved_policies.map(
        ({ source, chunk_id, similarity }) => ({
          source,
          chunk_id,
          similarity,
        }),
      ),
      tool_executions: tool_trace.length,
      latency_ms,
    };
  });
});
writeFileSync(
  "src/data/recordings.json",
  JSON.stringify({ tickets }, null, 2) + "\n",
);
