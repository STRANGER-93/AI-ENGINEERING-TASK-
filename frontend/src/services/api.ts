export type Draft = { subject: string; body: string; order_id: string };
type Source = { source: string; chunk_id: string };
export type Result = {
  ticket_id: string;
  status: string;
  category: string;
  reply: string;
  escalated: boolean;
  escalation_reason: string | null;
  confidence: number | null;
  confidence_basis: string | null;
  policy_status: string | null;
  tools_used: string[];
  tool_executions: number;
  model_requests?: number;
  tool_rounds?: number;
  latency_ms: number;
  retrieved_policies: (Source & { similarity?: number | null })[];
  policy_sources: (Source & { claim: string; evidence: string })[];
};
export type Entry = {
  id: number;
  outcome: "Completed" | "Escalated" | "Failed";
  detail: string;
  latency?: number;
  models?: number;
  tools?: number;
};
export class RequestFailure extends Error {
  constructor(
    message: string,
    readonly detail: string,
  ) {
    super(message);
  }
}
const base = import.meta.env.DEV
  ? "/api"
  : (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
export async function health() {
  if (!base) return "API unconfigured";
  try {
    const response = await fetch(base + "/health", {
      signal: AbortSignal.timeout(30000),
    });
    const data = await response.json();
    if (
      response.ok &&
      data.service === "TicketPilot" &&
      data.status === "healthy"
    )
      return "API online";
  } catch {
    /* A sleeping server may need another health check. */
  }
  return "API offline";
}
const errors: Record<number, string> = {
  422: "Invalid ticket.",
  429: "Rate limit exceeded.",
  500: "Internal application error.",
  502: "Agent or tool failure.",
  503: "AI service temporarily unavailable.",
  504: "AI service timed out.",
};
export async function triage(draft: Draft) {
  if (!base) throw Error("Live API is not configured.");
  const signal = AbortSignal.timeout(90000);
  const ticket_id = crypto.randomUUID();
  let response: Response;
  try {
    response = await fetch(base + "/triage", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal,
      body: JSON.stringify({
        ticket_id,
        subject: draft.subject.trim(),
        body: draft.body.trim(),
        order_id: draft.order_id.trim() || undefined,
      }),
    });
  } catch {
    throw new RequestFailure(
      signal.aborted
        ? "Request timed out. Processing may continue on the server."
        : "Cannot reach the API. It may be starting up. Try again shortly.",
      signal.aborted ? "Client timeout" : "Connection failed",
    );
  }
  const data = await response.json().catch(() => {
    if (signal.aborted)
      throw new RequestFailure(
        "Request timed out. Processing may continue on the server.",
        "Client timeout",
      );
    return null;
  });
  if (!response.ok) {
    const retry = response.headers.get("Retry-After");
    const issues = data?.error?.issues;
    const details = Array.isArray(issues)
      ? issues.map((i) => i.field + " — " + i.message).join(" ")
      : "";
    throw new RequestFailure(
      [
        (data?.status === "error" && data.error?.message) ||
          errors[response.status] ||
          "API request failed.",
        details,
        retry ? "Retry in " + retry + " seconds." : "",
      ]
        .filter(Boolean)
        .join(" "),
      "HTTP " + response.status,
    );
  }
  if (
    data?.ticket_id !== ticket_id ||
    !["completed", "escalated"].includes(data.status) ||
    typeof data.reply !== "string" ||
    typeof data.category !== "string" ||
    data.escalated !== (data.status === "escalated") ||
    ![
      data.latency_ms,
      data.model_requests,
      data.tool_executions,
      data.tool_rounds,
    ].every((n) => Number.isFinite(n) && n >= 0) ||
    ![data.tools_used, data.retrieved_policies, data.policy_sources].every(
      Array.isArray,
    )
  )
    throw Error("Unexpected API response.");
  return data as Result;
}
