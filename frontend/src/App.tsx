import { lazy, Suspense, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  SquareTerminal,
  ChartNoAxesCombined,
  Workflow,
  ExternalLink,
} from "lucide-react";
import { health, type Entry } from "./services/api";
import Playground from "./pages/Playground";
import Architecture from "./pages/Architecture";
import "@fontsource-variable/inter";
import "./styles.css";
const Evaluations = lazy(() => import("./pages/Evaluations"));
const links = [
  ["Playground", SquareTerminal],
  ["Evaluations", ChartNoAxesCombined],
  ["Architecture", Workflow],
] as const;
function App() {
  const [entries, setEntries] = useState<Entry[]>([]);
  const [hash, setHash] = useState(location.hash);
  const [status, setStatus] = useState("Checking API");
  const page =
    links.find(([name]) => "#" + name.toLowerCase() === hash)?.[0] ??
    "Playground";
  useEffect(() => {
    const change = () => {
      setHash(location.hash);
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", change);
    const check = () => health().then(setStatus);
    check();
    window.addEventListener("focus", check);
    return () => {
      window.removeEventListener("focus", check);
      window.removeEventListener("hashchange", change);
    };
  }, []);
  return (
    <>
      <header>
        <div className="wrap flex items-center">
          <a className="brand" href="#playground">
            <img width="34" alt="" src="/pilot.svg" />
            TicketPilot
          </a>
          <nav>
            {links.map(([name, Icon]) => (
              <a
                key={name}
                aria-current={page === name ? "page" : undefined}
                href={"#" + name.toLowerCase()}
              >
                <Icon />
                {name}
              </a>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-5">
            <button
              className="connection"
              title="Recheck backend health"
              onClick={async () => {
                setStatus("Checking API");
                setStatus(await health());
              }}
            >
              <i className={status === "API online" ? "green" : "amber"} />
              {status}
            </button>
            <a
              className="github"
              aria-label="GitHub repository"
              href="https://github.com/STRANGER-93/AI-ENGINEERING-TASK-"
              target="_blank"
              rel="noreferrer"
            >
              <svg viewBox="0 0 24 24" fill="currentColor">
                <path d="M12 .7a11.6 11.6 0 0 0-3.7 22.6c.6.1.8-.3.8-.6v-2.2c-3.3.7-4-1.4-4-1.4-.5-1.4-1.3-1.7-1.3-1.7-1.1-.8.1-.8.1-.8 1.2.1 1.8 1.3 1.8 1.3 1.1 1.9 2.8 1.4 3.5 1.1.1-.8.4-1.4.8-1.7-2.6-.3-5.4-1.3-5.4-5.8 0-1.3.5-2.4 1.2-3.2-.1-.3-.5-1.5.1-3.1 0 0 1-.3 3.2 1.2a11 11 0 0 1 5.8 0C17 4.9 18 5.2 18 5.2c.6 1.6.2 2.8.1 3.1.8.8 1.2 1.9 1.2 3.2 0 4.5-2.8 5.5-5.4 5.8.5.4.8 1.1.8 2.2v3.2c0 .3.2.7.8.6A11.6 11.6 0 0 0 12 .7Z" />
              </svg>
              <span>GitHub</span>
              <ExternalLink size={14} />
            </a>
          </div>
        </div>
      </header>
      <main className="wrap">
        <div hidden={page !== "Playground"}>
          <Playground
            onEntry={(entry) =>
              setEntries((prev) => [
                ...prev.slice(-99),
                { ...entry, id: (prev.at(-1)?.id ?? 0) + 1 },
              ])
            }
          />
        </div>
        {page === "Evaluations" && (
          <Suspense fallback="Loading evaluations…">
            <Evaluations entries={entries} />
          </Suspense>
        )}
        {page === "Architecture" && <Architecture />}
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
