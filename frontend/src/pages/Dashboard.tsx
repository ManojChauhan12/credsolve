import {
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  Tooltip,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
} from "recharts";
import { Link } from "react-router-dom";
import {
  Layers,
  FolderOpen,
  ScanSearch,
  MessageCircle,
  Clock,
  CheckCircle,
  TriangleAlert,
} from "lucide-react";
import {
  useWorkspace,
  Empty,
  RequestList,
  pending,
  date,
} from "../components/Common";
import { Composer } from "../components/Composer";
import type { Case } from "../types";
const colors = [
  "#4f46e5",
  "#14b8a6",
  "#f59e0b",
  "#60a5fa",
  "#e879f9",
  "#ef4444",
  "#64748b",
];
function Distribution({ name, values }: { name: string; values: string[] }) {
  const data = [...new Set(values)].map((name) => ({
    name,
    value: values.filter((x) => x === name).length,
  }));
  return (
    <section className="card">
      <h2>{name}</h2>
      {!values.length ? (
        <Empty>No requests to chart</Empty>
      ) : (
        <div className="flex flex-wrap items-center gap-3">
          <PieChart width={138} height={156}>
            <Pie
              data={data}
              dataKey="value"
              innerRadius={44}
              outerRadius={65}
              paddingAngle={3}
            >
              {data.map((d, i) => (
                <Cell key={d.name} fill={colors[i % 7]} />
              ))}
            </Pie>
            <Tooltip />
          </PieChart>
          <div className="grow">
            {data.map((d, i) => (
              <div
                key={d.name}
                className="flex gap-2 items-center capitalize text-xs my-2"
              >
                <span className="dot" style={{ background: colors[i % 7] }} />
                {d.name}
                <b className="ml-auto">{d.value}</b>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
export default function Dashboard({ attention }: { attention: Case[] }) {
  const { cases } = useWorkspace(),
    closed = cases.filter((c) => c.status === "closed"),
    timed = closed.filter((c) => c.created);
  const count = (s: string) => cases.filter((c) => c.status === s).length;
  const stats = [
    ["Total requests", cases.length, Layers],
    ["Open", cases.length - closed.length, FolderOpen],
    ["Investigating", count("investigating"), ScanSearch],
    ["Needs context", count("needs context"), MessageCircle],
    ["Approvals", cases.filter(pending).length, Clock],
    ["Resolved", closed.length, CheckCircle],
    ["Escalated", count("escalated"), TriangleAlert],
  ] as const;
  const days = closed.map((c) =>
    new Date(c.updated * 1000).toISOString().slice(0, 10),
  );
  const trend = [...new Set(days)]
    .sort()
    .map((day) => ({ day, resolved: days.filter((d) => d === day).length }));
  return (
    <>
      <Composer />
      <div className="stats">
        {stats.map(([name, n, Icon], i) => (
          <div className="card" key={name}>
            <Icon style={{ color: colors[i] }} />
            <strong>{n}</strong>
            <small>{name}</small>
          </div>
        ))}
      </div>
      <div className="grid gap-4 xl:grid-cols-3">
        <Distribution
          name="Classification"
          values={cases.map((c) => c.classification)}
        />
        <Distribution
          name="Request status"
          values={cases.map((c) => c.status)}
        />
        <section className="card">
          <h2>Resolution trend</h2>
          {trend.length ? (
            <ResponsiveContainer width="100%" height={135}>
              <LineChart data={trend}>
                <CartesianGrid vertical={false} />
                <XAxis dataKey="day" tick={{ fontSize: 10 }} />
                <YAxis allowDecimals={false} width={22} />
                <Tooltip />
                <Line dataKey="resolved" stroke="#4F46E5" strokeWidth={3} />
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <Empty>No verified resolutions yet</Empty>
          )}
          <small>
            Mean resolution ·{" "}
            {timed.length
              ? (
                  timed.reduce((sum, c) => sum + c.updated - c.created!, 0) /
                  timed.length /
                  3600
                ).toFixed(2) + " h"
              : "—"}{" "}
            · Escalation ·{" "}
            {cases.length
              ? Math.round((count("escalated") / cases.length) * 100) + "%"
              : "—"}
          </small>
        </section>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <section className="card">
          <h2>Recent requests</h2>
          <RequestList items={cases.slice(0, 5)} />
        </section>
        <section className="card">
          <h2>Pending actions</h2>
          <RequestList items={attention.slice(0, 4)} />
        </section>
        {["Recent activity", "Upcoming follow-ups"].map((label, i) => (
          <section className="card" key={label}>
            <h2>{label}</h2>
            {(i
              ? cases.filter((c) => c.due).sort((a, b) => a.due! - b.due!)
              : cases
            )
              .slice(0, 5)
              .map((c) => (
                <Link className="item" key={c.id} to={"/workspace/" + c.id}>
                  <div>
                    {c.title}
                    <small>
                      {i ? date(c.due) : c.messages.at(-1)?.[1].slice(0, 140)}
                    </small>
                  </div>
                </Link>
              ))}
            {!cases.some((c) => !i || c.due) && (
              <Empty>Nothing scheduled or recorded</Empty>
            )}
          </section>
        ))}
      </div>
    </>
  );
}
