import {
  ArrowDown,
  GitBranch,
  Server,
  ShieldCheck,
  Cpu,
  FileCheck2,
  Logs,
  Terminal,
  BookOpen,
  FlaskConical,
} from "lucide-react";
const steps = [
  [
    Server,
    "POST /triage",
    "FastAPI validates the ticket before the rolling limits apply.",
    "422 invalid · 429 limited",
  ],
  [
    ShieldCheck,
    "Shared triage service",
    "Normalizes the ticket and checks for human requests or unverified policy exceptions.",
    "Early human review",
  ],
  [
    Cpu,
    "Gemini agent",
    "Gemini selects tools and receives their results over up to five tool rounds.",
    "↔ Business tools + RAG",
  ],
  [
    FileCheck2,
    "Response validation",
    "Checks tool completion, evidence, reply text and category confidence.",
    "Draft or human review",
  ],
  [
    Logs,
    "Request logging",
    "API outcomes, including rejections and technical errors, go to a private JSONL file.",
    "HTTP status + timing",
  ],
] as const;
export default function Architecture() {
  return (
    <>
      <div className="intro">
        <div>
          <h1>System architecture</h1>
          <p>From customer ticket to grounded reply or human review.</p>
        </div>
      </div>
      <div className="workspace arch">
        <section className="panel">
          <h2>
            <GitBranch />
            Request flow
          </h2>
          <div className="pad flow">
            <span className="badge teal">Customer ticket</span>
            {steps.map(([Icon, title, body, branch], i) => (
              <div key={title}>
                <ArrowDown />
                <article>
                  <h3>
                    <Icon />
                    {title}
                  </h3>
                  <p>{body}</p>
                  <code className={i < 2 ? "amber" : "teal"}>{branch}</code>
                </article>
              </div>
            ))}
          </div>
        </section>
        <div className="space-y-5">
          <section className="panel">
            <h2>
              <Terminal />
              Function calling
            </h2>
            <div className="pad space-y-4">
              <p>
                Python validates arguments, executes registered tools and reuses
                duplicate results within a ticket.
              </p>
              {Object.entries({
                classify_ticket_category:
                  "Match keywords to billing, shipping, bug or other.",
                lookup_order_status: "Read a simulated order from A123–A127.",
                check_refund_eligibility:
                  "Apply eligibility rules to the order status.",
                search_policy_docs:
                  "Rank chunks from six policy files by cosine similarity.",
              }).map(([name, text]) => (
                <div key={name}>
                  <code>{name}</code>
                  <p>{text}</p>
                </div>
              ))}
            </div>
          </section>
          <section className="panel">
            <h2>
              <BookOpen />
              Agentic RAG & safety
            </h2>
            <div className="pad space-y-4">
              <p>
                The agent chooses when to search. Gemini embeds the query and
                policy chunks. Document embeddings are cached locally. Citation
                checks match retrieved source IDs, evidence text and claims in
                the draft.
              </p>
              <p>
                Input errors, rate limits and preflight escalations skip Gemini.
                After execution, weak evidence or confidence below 0.70 can
                trigger human review. Confidence uses tool execution and ticket
                cues. It is a heuristic, separate from retrieval similarity.
              </p>
              <p>
                Review flags do not contact a support queue. Technical failures
                return sanitized HTTP errors. The request log excludes message
                bodies and tool arguments.
              </p>
            </div>
          </section>
          <section className="panel">
            <h2>
              <FlaskConical />
              Evaluation method
            </h2>
            <div className="pad">
              <p>
                Evaluations tracks outcomes, tool executions and latency for
                live requests in this tab. Recorded demos are excluded.
                Measuring accuracy requires independently labeled tickets.
              </p>
              <a className="blue inline-block mt-3" href="#evaluations">
                View live outcomes →
              </a>
            </div>
          </section>
        </div>
      </div>
    </>
  );
}
