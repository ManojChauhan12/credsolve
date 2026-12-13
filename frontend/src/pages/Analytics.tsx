import { useState } from "react";
import { api, failure, useGet } from "../api/client";
import { date, Empty, useWorkspace, Loading } from "../components/Common";
import type { EventRow, Metrics } from "../types";
type Report = {
  id: number;
  at: number;
  results: {
    scenario: string;
    expected: string[];
    actual?: string[];
    error?: string;
    metrics?: Metrics;
  }[];
};
const rate = (n: number, total: number) =>
  total ? ((100 * n) / total).toFixed(1) + "%" : "Not evaluated";
export function Evaluation() {
  const { pid, cases, revision, refresh } = useWorkspace(),
    [busy, set] = useState(false);
  const path = "projects/" + pid + "/evaluations",
    history = useGet<Report[]>(pid ? path : "", revision);
  const reports = history?.data || [],
    results = reports.flatMap((r) => r.results.filter((x) => x.actual));
  const metrics = cases.flatMap((c) => c.decisions.map((d) => d.metrics));
  const tools = cases.flatMap((c) =>
      c.evidence.filter((e) => e.result && e.tool),
    ),
    tests = tools.filter((e) => e.tool === "test");
  const costs = metrics.flatMap((m) =>
      m.cost_usd == null ? [] : [m.cost_usd],
    ),
    tokens = metrics.flatMap((m) =>
      m.usage?.total_tokens == null ? [] : [m.usage.total_tokens],
    );
  const failed = cases.filter((c) =>
    c.evidence.some((e) => e.tool === "test" && e.result?.exit_code),
  );
  const audit =
    useGet<EventRow[]>(pid ? "projects/" + pid + "/audit" : "", revision)
      ?.data || [];
  const approvals = audit.filter((e) =>
    ["approve", "accept", "reject", "revise"].includes(e.action),
  );
  const stats = {
    "Classification accuracy": rate(
      results.filter((x) => x.actual?.[0] === x.expected[0]).length,
      results.length,
    ),
    "Decision accuracy": rate(
      results.filter((x) => x.actual?.[1] === x.expected[1]).length,
      results.length,
    ),
    "Requirement quality": "Not evaluated",
    "Tool success": rate(
      tools.filter((e) => !e.result?.error && !e.result?.exit_code).length,
      tools.length,
    ),
    "Test success": rate(
      tests.filter((e) => e.result?.exit_code === 0).length,
      tests.length,
    ),
    "Test recovery": rate(
      failed.filter(
        (c) =>
          c.evidence.filter((e) => e.tool === "test").at(-1)?.result
            ?.exit_code === 0,
      ).length,
      failed.length,
    ),
    "Human approval": rate(
      approvals.filter((e) => ["approve", "accept"].includes(e.action)).length,
      approvals.length,
    ),
    "Verified completion": rate(
      cases.filter((c) => c.status === "closed").length,
      cases.length,
    ),
    Escalation: rate(
      cases.filter((c) => c.status === "escalated").length,
      cases.length,
    ),
    "Mean LLM latency": metrics.length
      ? Math.round(
          metrics.reduce((sum, m) => sum + m.latency_ms, 0) / metrics.length,
        ) + " ms"
      : "Not evaluated",
    "Reported tokens": tokens.length
      ? tokens.reduce((a, b) => a + b)
      : "Not evaluated",
    "Reported cost": costs.length
      ? "$" + costs.reduce((a, b) => a + b).toFixed(5)
      : "Not evaluated",
  };
  if (!pid) return <Empty>Select a project first.</Empty>;
  return (
    <>
      <section className="card">
        <h2>AI evaluation</h2>
        <p>
          Accuracy uses labelled decisions across completed evaluation calls.
          Operational metrics use project requests.
        </p>
        <button
          disabled={busy}
          className="primary"
          onClick={async () => {
            if (
              !confirm(
                "Run five isolated model calls? Provider charges may apply.",
              )
            )
              return;
            set(true);
            try {
              await api.post(path);
              refresh();
            } catch (e) {
              failure(e);
            } finally {
              set(false);
            }
          }}
        >
          {busy ? "Evaluating…" : "Run evaluation"}
        </button>
      </section>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {Object.entries(stats).map(([label, value]) => (
          <div className="card" key={label}>
            <small>{label}</small>
            <b>{value}</b>
          </div>
        ))}
      </div>
      <section className="card overflow-auto">
        <h2>Evaluation history</h2>
        {!reports.length ? (
          <Empty>No evaluations recorded.</Empty>
        ) : (
          <table>
            <thead>
              <tr>
                {[
                  "Run",
                  "Scenario",
                  "Expected",
                  "Actual",
                  "Outcome",
                  "Latency",
                  "Tokens",
                  "USD",
                ].map((t) => (
                  <th key={t}>{t}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {reports.map((r) =>
                r.results.map((x) => (
                  <tr key={r.id + x.scenario}>
                    <td>
                      #{r.id} · {date(r.at)}
                    </td>
                    <td>{x.scenario}</td>
                    <td>{x.expected.join(" / ")}</td>
                    <td>{x.actual?.join(" / ") || "—"}</td>
                    <td>
                      {x.error ||
                        (String(x.expected) === String(x.actual)
                          ? "Pass"
                          : "Fail · label mismatch")}
                    </td>
                    <td>{x.metrics?.latency_ms ?? "—"} ms</td>
                    <td>{x.metrics?.usage?.total_tokens ?? "—"}</td>
                    <td>{x.metrics?.cost_usd ?? "—"}</td>
                  </tr>
                )),
              )}
            </tbody>
          </table>
        )}
      </section>
    </>
  );
}
export function Audit() {
  const { pid, revision } = useWorkspace(),
    [filter, set] = useState(""),
    [day, pick] = useState("");
  const result = useGet<EventRow[]>(
    pid ? "projects/" + pid + "/audit" : "",
    revision,
    15000,
  );
  if (!pid) return <Empty>Select a project first.</Empty>;
  if (!result) return <Loading />;
  const rows = result.data?.filter(
    (e) =>
      JSON.stringify(e).toLowerCase().includes(filter.toLowerCase()) &&
      (!day || new Date(e.at * 1000).toISOString().startsWith(day)),
  );
  return (
    <section className="card">
      <h2>Audit logs</h2>
      <div className="flex gap-3">
        <input
          type="search"
          placeholder="Request ID, actor, action, tool or status"
          onChange={(e) => set(e.target.value)}
        />
        <input
          className="max-w-40"
          aria-label="UTC date"
          type="date"
          onChange={(e) => pick(e.target.value)}
        />
      </div>
      {!rows?.length ? (
        <Empty>No matching events.</Empty>
      ) : (
        rows.map((e, i) => (
          <div key={i} className="py-3">
            <small>
              {date(e.at)} · {e.actor} · {e.cid}
            </small>
            <b>
              {e.action} {e.step?.tool || e.step?.action} ·{" "}
              {e.step?.state || e.status}
            </b>
            <div>
              {e.step?.reason} {e.step?.error}
            </div>
            {e.step?.metrics && (
              <small>
                {e.step.metrics.latency_ms} ms ·{" "}
                {e.step.metrics.usage?.total_tokens ?? "—"} tokens
              </small>
            )}
          </div>
        ))
      )}
    </section>
  );
}
