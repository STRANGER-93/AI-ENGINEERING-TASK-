import { useRef, useState, type FormEvent } from "react";
import {
  Radio,
  History,
  Ticket,
  ChevronDown,
  Layers,
  RotateCcw,
  Play,
  Info,
  LoaderCircle,
  Bot,
  TriangleAlert,
} from "lucide-react";
import { tickets } from "../data/recordings.json";
import {
  triage,
  RequestFailure,
  type Entry,
  type Draft,
  type Result,
} from "../services/api";
import Output from "../components/Output";
const blank = { subject: "", body: "", order_id: "" };
function example(index: number, live: boolean): Draft {
  if (index < 0) return blank;
  const { subject, body, order_id = "" } = tickets[index];
  const id = live
    ? ({ A999999: "A125", A999998: "A123" } as Record<string, string>)[
        order_id
      ] || order_id
    : order_id;
  return {
    subject,
    body: order_id ? body.replace(order_id, id) : body,
    order_id: id,
  };
}
export default function Playground({
  onEntry,
}: {
  onEntry: (entry: Omit<Entry, "id">) => void;
}) {
  const [live, setLive] = useState(false);
  const [index, setIndex] = useState(0);
  const [draft, setDraft] = useState(example(0, false));
  const [result, setResult] = useState<Result | null>(tickets[0].output);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const savedLive = useRef<{ draft: Draft; index: number } | null>(null);
  const output = useRef<HTMLDivElement>(null);
  function choose(i: number, mode = live) {
    setIndex(i);
    setDraft(example(i, mode));
    setResult(null);
    setError("");
  }
  function edit(field: keyof Draft, value: string) {
    setDraft({ ...draft, [field]: value });
    setIndex(-1);
    setResult(null);
    setError("");
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (!draft.subject.trim() || !draft.body.trim()) {
      setError(
        live
          ? "Enter a subject and description."
          : "Choose an example ticket first.",
      );
      return;
    }
    setError("");
    setResult(null);
    if (live) setBusy(true);
    output.current?.focus({ preventScroll: true });
    if (window.innerWidth < 900)
      output.current?.scrollIntoView({ block: "start" });
    try {
      if (!live) {
        setResult(tickets[index].output);
        return;
      }
      const response = await triage(draft);
      setResult(response);
      onEntry({
        outcome: response.escalated ? "Escalated" : "Completed",
        detail: response.escalation_reason || response.category,
        latency: response.latency_ms,
        models: response.model_requests,
        tools: response.tool_executions,
      });
    } catch (err) {
      if (err instanceof RequestFailure)
        onEntry({ outcome: "Failed", detail: err.detail });
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <div className="intro">
        <div>
          <h1>Agent playground</h1>
          <p>Analyze a support ticket and inspect the agent’s decisions.</p>
        </div>
        <div className="switch">
          {["Recorded demo", "Live API"].map((label, i) => (
            <button
              key={label}
              disabled={busy}
              aria-pressed={live === !!i}
              onClick={() => {
                if (live !== !!i) {
                  if (live) savedLive.current = { draft, index };
                  setLive(!!i);
                  if (i && savedLive.current?.index === -1) {
                    choose(-1, true);
                    setDraft(savedLive.current.draft);
                  } else choose(Math.max(index, 0), !!i);
                }
              }}
            >
              {i ? <Radio /> : <History />}
              {label}
            </button>
          ))}
        </div>
      </div>
      <div className="workspace">
        <div>
          <form className="panel" onSubmit={submit}>
            <h2>
              <Ticket />
              Ticket input
            </h2>
            <fieldset disabled={busy} className="pad space-y-5">
              <label>
                Example ticket
                <div className="select">
                  <Layers />
                  <select
                    value={index}
                    onChange={(e) => choose(+e.target.value)}
                  >
                    <option value="-1">
                      {live ? "Custom ticket" : "Select a ticket"}
                    </option>
                    {tickets.map((t, i) => (
                      <option key={i} value={i}>
                        {t.subject}
                      </option>
                    ))}
                  </select>
                  <ChevronDown />
                </div>
              </label>
              <hr />
              <label>
                Subject
                <input
                  required
                  readOnly={!live}
                  maxLength={200}
                  value={draft.subject}
                  placeholder="Short summary"
                  onChange={(e) => edit("subject", e.target.value)}
                />
              </label>
              <label>
                Ticket description
                <textarea
                  required
                  readOnly={!live}
                  maxLength={5000}
                  rows={5}
                  placeholder="Describe the issue…"
                  value={draft.body}
                  onChange={(e) => edit("body", e.target.value)}
                />
                <small className="block text-right">
                  {draft.body.length} / 5000
                </small>
              </label>
              <label>
                Order ID <span className="muted font-normal">(optional)</span>
                <input
                  readOnly={!live}
                  maxLength={100}
                  placeholder={live ? "e.g. A123" : "No order ID"}
                  value={draft.order_id}
                  onChange={(e) => edit("order_id", e.target.value)}
                />
              </label>
              <div className="flex gap-3 pt-1">
                <button className="primary grow" disabled={!live && index < 0}>
                  {busy ? (
                    <LoaderCircle className="animate-spin" />
                  ) : (
                    <Play fill="currentColor" size={15} />
                  )}
                  {busy ? "Analyzing…" : "Analyze ticket"}
                </button>
                <button
                  className="outlineBtn"
                  type="button"
                  onClick={() => choose(-1)}
                >
                  <RotateCcw />
                  Reset
                </button>
              </div>
            </fieldset>
          </form>
          <div className="note">
            <Info />
            {live
              ? "Use synthetic data only. Live requests may send ticket text to Gemini. Try orders A123–A127."
              : "Recorded demo shows saved replies. Switch to Live API to edit a ticket."}
          </div>
        </div>
        <div
          tabIndex={-1}
          ref={output}
          aria-live="polite"
          className="panel output"
        >
          <h2>
            <Bot />
            Agent output
            {result && (
              <span className={"badge ml-auto " + (live ? "teal" : "purple")}>
                {live ? <Radio /> : <History />}
                {live ? "Live" : "Recorded"}
              </span>
            )}
          </h2>
          {result ? (
            <Output key={result.ticket_id} result={result} />
          ) : (
            <div className="empty">
              {busy ? (
                <>
                  <LoaderCircle className="animate-spin" />
                  Analyzing ticket…
                  <p>Cold starts and model calls can take up to 90 seconds.</p>
                </>
              ) : error ? (
                <div role="alert" className="red">
                  <TriangleAlert />
                  Analysis failed<p>{error}</p>
                </div>
              ) : (
                <>
                  <Bot />
                  Ready for analysis
                  <p>
                    {live
                      ? "Submit a ticket to call the API."
                      : "Analyze an example to see its recorded output."}
                  </p>
                </>
              )}
            </div>
          )}
        </div>
      </div>
    </>
  );
}
