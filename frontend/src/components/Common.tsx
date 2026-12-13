import { createContext, useContext } from "react";
import type { Account, Case, Project } from "../types";
import { Link, useLocation } from "react-router-dom";
import { Layers3, Inbox, ArrowUpRight } from "lucide-react";
export const Context = createContext<{
  account: Account;
  admin: boolean;
  engineering: boolean;
  product: boolean;
  projects: Project[];
  pid: string;
  select: (id: string) => void;
  cases: Case[];
  refresh: () => void;
  revision: number;
  search: string;
}>(null!);
export const useWorkspace = () => useContext(Context);
export const date = (v?: number) =>
  v
    ? new Date(v * 1000).toLocaleString(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
      })
    : "—";
export const pending = (c: Case) =>
  ["approval", "conflict", "review", "pr approval"].includes(c.status);
export function Brand() {
  return (
    <div className="brand">
      <span>
        <Layers3 size={23} />
      </span>
      <div>
        ResolveIQ<small>Autonomous AI Workspace</small>
      </div>
    </div>
  );
}
export function Empty({ children }: { children: React.ReactNode }) {
  return (
    <div className="empty">
      <Inbox size={24} />
      {children}
    </div>
  );
}
export function Loading() {
  return (
    <div aria-label="Loading" className="space-y-3 animate-pulse">
      {[1, 2, 3].map((v) => (
        <div key={v} className="card h-24" />
      ))}
    </div>
  );
}
export function Badge({ value }: { value: string }) {
  return (
    <span className="badge" data-value={value}>
      {value.replaceAll("_", " ")}
    </span>
  );
}
export function Selector() {
  const { projects, select, pid, account, admin } = useWorkspace();
  const { pathname } = useLocation();
  const general =
    admin &&
    ![
      "/applications",
      "/knowledge",
      "/users",
      "/evaluation",
      "/audit",
    ].includes(pathname);
  const personal = account.actor.startsWith("requester:");
  if (personal && !projects.length) return null;
  return (
    <select
      aria-label="Project"
      value={pid}
      onChange={(e) => select(e.target.value)}
    >
      {(personal || general) && <option value="">General requests</option>}
      {!general && !projects.length && <option>No projects</option>}
      {projects.map((p) => (
        <option key={p.id} value={p.id}>
          {p.name}
          {p.disconnected ? " (disconnected)" : ""}
        </option>
      ))}
    </select>
  );
}
export function RequestList({ items }: { items: Case[] }) {
  return !items.length ? (
    <Empty>No requests here yet.</Empty>
  ) : (
    items.map((c) => (
      <Link className="item" to={"/workspace/" + c.id} key={c.id}>
        <div className="flex-1 min-w-0">
          <b className="line-clamp-2">{c.title}</b>
          <small>
            {c.classification} · {date(c.updated)}
          </small>
        </div>
        <Badge value={c.status} />
        <ArrowUpRight size={16} />
      </Link>
    ))
  );
}
