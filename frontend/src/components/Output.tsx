import { useState } from "react";
import {
  Check,
  Copy,
  MessageSquareText,
  SquareTerminal,
  BookOpen,
  ShieldCheck,
  ChevronDown,
  CircleCheck,
  UserRound,
  Clock3,
  Cpu,
  Wrench,
  Repeat2,
} from "lucide-react";
import type { Result } from "../services/api";
const label = (s?: string | null) => s?.replaceAll("_", " ") || "—";
export default function Output({ result: r }: { result: Result }) {
  const [copy, setCopy] = useState("Copy");
  async function copyReply() {
    try {
      await navigator.clipboard.writeText(r.reply);
      setCopy("Copied");
    } catch {
      setCopy("Select text to copy");
    }
    setTimeout(() => setCopy("Copy"), 2500);
  }
  return (
    <div className="pad space-y-6">
      <div className="classification">
        <div>
          <small>Status</small>
          {r.escalated ? (
            <strong className="amber">
              <UserRound />
              Escalated
            </strong>
          ) : (
            <strong className="green">
              <CircleCheck />
              Completed
            </strong>
          )}
        </div>
        <div>
          <small>Category</small>
          <strong className="blue capitalize">
            {r.category === "escalate_to_human"
              ? "Human review"
              : label(r.category)}
          </strong>
        </div>
        <div title={label(r.confidence_basis)}>
          <small>Confidence</small>
          <strong>
            {r.confidence == null ? (
              "—"
            ) : (
              <>
                {Math.round(r.confidence * 100)}%
                <meter value={r.confidence} max="1" />
              </>
            )}
          </strong>
        </div>
      </div>
      {r.escalated && (
        <p className="amber">
          Human review required · {label(r.escalation_reason)}
        </p>
      )}
      <section>
        <h3>
          <MessageSquareText />
          Drafted reply
          <button className="copy ml-auto" onClick={copyReply}>
            {copy === "Copied" ? <Check /> : <Copy />}
            {copy}
          </button>
        </h3>
        <p className="reply">{r.reply}</p>
      </section>
      <section>
        <h3>
          <SquareTerminal />
          Tool execution trace
        </h3>
        <div className="terminal">
          {r.tools_used.length
            ? r.tools_used.map((tool) => (
                <div key={tool}>
                  <span className="purple">›</span>
                  {tool}
                  <span className="green ml-auto">
                    <Check /> success
                  </span>
                </div>
              ))
            : "No successful tools"}
        </div>
      </section>
      <div className="metrics">
        {(
          [
            [
              Clock3,
              "Latency",
              r.latency_ms < 1000
                ? r.latency_ms + " ms"
                : (r.latency_ms / 1000).toFixed(2) + " s",
            ],
            [Cpu, "Model requests", r.model_requests],
            [Wrench, "Executions", r.tool_executions],
            [Repeat2, "Tool rounds", r.tool_rounds],
          ] as const
        ).map(([Icon, name, value]) => (
          <div key={name}>
            <small>
              <Icon />
              {name}
            </small>
            <b title={value == null ? "Not recorded" : undefined}>
              {value ?? "—"}
            </b>
          </div>
        ))}
      </div>
      {r.model_requests == null && (
        <small className="block -mt-4">
          — Counts unavailable in the saved report
        </small>
      )}
      <details>
        <summary>
          <BookOpen />
          Policy grounding
          <span className="badge teal ml-auto">{label(r.policy_status)}</span>
          <ChevronDown />
        </summary>
        <h4>Retrieved chunks · {r.retrieved_policies.length}</h4>
        {r.retrieved_policies.map((p) => (
          <div className="chunk" key={p.chunk_id}>
            {p.source}
            <code>{p.chunk_id}</code>
            {p.similarity != null && (
              <small>Similarity {p.similarity.toFixed(4)}</small>
            )}
          </div>
        ))}
        <h4>
          <ShieldCheck />
          Validated citations · {r.policy_sources.length}
        </h4>
        {r.policy_sources.map((p, i) => (
          <article key={i}>
            <code>
              {p.source} · {p.chunk_id}
            </code>
            <p>
              <b>Claim </b>
              {p.claim}
            </p>
            <p>
              <b>Evidence </b>
              {p.evidence}
            </p>
          </article>
        ))}
      </details>
    </div>
  );
}
