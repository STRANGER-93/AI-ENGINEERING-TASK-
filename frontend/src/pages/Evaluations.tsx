import { useState } from "react";
import { Activity, Radio, Clock3, ListChecks, ArrowRight } from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  ResponsiveContainer,
  CartesianGrid,
  Tooltip,
} from "recharts";
import type { Entry } from "../services/api";

export default function Evaluations({ entries }: { entries: Entry[] }) {
  const [filter, setFilter] = useState("All");
  const rows = entries.filter((e) => filter === "All" || e.outcome === filter);
  const timed = entries.filter((e) => e.latency !== undefined);
  const outcomes = ["Completed", "Escalated", "Failed"];
  return (
    <>
      <div className="intro">
        <h1>Evaluations</h1>
        <span className="badge teal">
          <Radio />
          Live API · This session
        </span>
      </div>
      {!entries.length ? (
        <section className="panel empty">
          <Activity />
          <h3>No live requests yet</h3>
          <p>
            Submit a ticket in Live API mode to see outcomes and response times
            here.
          </p>
          <a
            className="primary flex items-center gap-2 mt-4"
            href="#playground"
          >
            Open playground <ArrowRight />
          </a>
        </section>
      ) : (
        <>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            {["Requests", ...outcomes].map((name, i) => (
              <section key={name} className="panel pad">
                <p>{name}</p>
                <strong
                  className={
                    "text-3xl block mt-2 " +
                    ["blue", "green", "amber", "red"][i]
                  }
                >
                  {i
                    ? entries.filter((e) => e.outcome === name).length
                    : entries.length}
                </strong>
              </section>
            ))}
          </div>
          {timed.length > 0 && (
            <section className="panel mt-5">
              <h2>
                <Clock3 />
                Agent latency{" "}
                <small className="ml-auto">
                  Avg{" "}
                  {(
                    timed.reduce((sum, e) => sum + e.latency!, 0) / timed.length
                  ).toFixed(2)}{" "}
                  ms
                </small>
              </h2>
              <div className="pt-6 pr-5">
                <ResponsiveContainer width="100%" height={210}>
                  <BarChart data={timed.slice(-20)}>
                    <CartesianGrid stroke="#33425E" vertical={false} />
                    <XAxis
                      dataKey="id"
                      tickFormatter={(id) => "#" + id}
                      stroke="#9AACCB"
                      fontSize={12}
                    />
                    <YAxis
                      width={70}
                      stroke="#9AACCB"
                      fontSize={11}
                      unit=" ms"
                    />
                    <Tooltip
                      cursor={{ fill: "#1B263B" }}
                      contentStyle={{
                        background: "#101522",
                        borderColor: "#33425E",
                      }}
                      labelFormatter={(id) => "Request #" + id}
                    />
                    <Bar
                      dataKey="latency"
                      name="Latency"
                      unit=" ms"
                      maxBarSize={52}
                      fill="#73DACA"
                      radius={[5, 5, 0, 0]}
                      isAnimationActive={false}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <p className="px-6 pb-5 text-sm">
                Latest 20 timed responses. The average includes all timed
                responses shown in this session.
              </p>
            </section>
          )}
          <section className="panel mt-5">
            <h2>
              <ListChecks />
              Request history
              <select
                className="filter ml-auto text-sm"
                aria-label="Filter results"
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
              >
                {["All", ...outcomes].map((n) => (
                  <option key={n}>{n}</option>
                ))}
              </select>
            </h2>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    {[
                      "Request",
                      "Outcome",
                      "Details",
                      "Agent latency",
                      "Model calls",
                      "Tool executions",
                    ].map((n) => (
                      <th key={n}>{n}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows
                    .slice()
                    .reverse()
                    .map((e) => (
                      <tr key={e.id}>
                        <td>#{e.id}</td>
                        <td
                          className={
                            e.outcome === "Completed"
                              ? "green"
                              : e.outcome === "Failed"
                                ? "red"
                                : "amber"
                          }
                        >
                          {e.outcome}
                        </td>
                        <td>{e.detail.replaceAll("_", " ")}</td>
                        <td>{e.latency == null ? "—" : e.latency + " ms"}</td>
                        <td>{e.models ?? "—"}</td>
                        <td>{e.tools ?? "—"}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
              {!rows.length && <p className="pad">No matching requests.</p>}
            </div>
          </section>
          <div className="note">
            Only the last 100 live requests are kept in memory. Refreshing
            clears this history. Outcomes describe processing, not answer
            accuracy.
          </div>
        </>
      )}
    </>
  );
}
