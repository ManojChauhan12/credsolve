import { useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { api, failure, useGet } from "../api/client";
import {
  useWorkspace,
  Empty,
  date,
  Badge,
  pending,
} from "../components/Common";
export function Approvals() {
  const { cases, projects, pid, revision, refresh } = useWorkspace(),
    items = cases.filter(pending);
  const path = "projects/" + pid + "/reviews";
  const reviews =
    useGet<{ id: number; actor: string; at: number; operation: string }[]>(
      pid ? path : "",
      revision,
      15000,
    )?.data || [];
  return (
    <>
      <h1>Review queue</h1>
      {reviews.map((r) => (
        <section className="card" key={r.id}>
          <h2>
            {r.operation} · {projects.find((p) => p.id === pid)?.name}
          </h2>
          <small>
            #{r.id} · {r.actor} · {date(r.at)}
          </small>
          <p>
            Approval clears the stored token and stops project integrations.
            Deletion also hides the project and retains historical records.
          </p>
          {["approve", "reject", "revise"].map((decision) => (
            <button
              key={decision}
              className="capitalize"
              onClick={async () => {
                const comment =
                  decision === "approve" ? "" : prompt("Enter review comments");
                if (comment === null || !confirm(decision + " this action?"))
                  return;
                try {
                  await api.post(path + "/" + r.id, { comment, decision });
                  refresh();
                } catch (e) {
                  failure(e);
                }
              }}
            >
              {decision}
            </button>
          ))}
        </section>
      ))}
      {!reviews.length && !items.length && <Empty>No pending decisions.</Empty>}
      {items.map((c) => (
        <section key={c.id} className="card">
          <Badge value={c.status} />
          <h2>{c.title}</h2>
          <small>
            {projects.find((p) => p.id === pid)?.name} · v{c.version} ·{" "}
            {date(c.updated)}
          </small>
          <p>{c.reason}</p>
          <p>{c.messages.at(-1)?.[1]}</p>
          <Link to={"/workspace/" + c.id}>Review evidence and decide →</Link>
        </section>
      ))}
    </>
  );
}
export function Tickets() {
  const { cases, refresh } = useWorkspace(),
    [board, toggle] = useState(true);
  const tickets = cases.flatMap((c) => c.tickets.map((t) => ({ c, t })));
  const states = ["ready", "in_progress", "blocked", "done"];
  return (
    <>
      <button onClick={() => toggle(!board)}>
        {board ? "List" : "Kanban"} view
      </button>
      {!tickets.length ? (
        <Empty>No tickets generated from an approved PRD.</Empty>
      ) : (
        <div
          className={
            board ? "grid gap-3 md:grid-cols-2 xl:grid-cols-4" : "grid gap-3"
          }
        >
          {(board ? states : ["All tickets"]).map((status) => (
            <section key={status}>
              <h2 className="capitalize">{status.replace("_", " ")}</h2>
              {tickets
                .filter(({ t }) => !board || t.status === status)
                .map(({ c, t }) => (
                  <section className="card mb-3" key={c.id + t.id}>
                    <Link to={"/workspace/" + c.id}>{c.title}</Link>
                    <h3>
                      #{t.id} {String(t.title)}
                    </h3>
                    <small>
                      PRD v{t.version} · {String(t.owner || "Unassigned")} ·{" "}
                      {String(t.priority || "No priority")}
                    </small>
                    <p>{String(t.details)}</p>
                    <p>Acceptance · {JSON.stringify(t.acceptance)}</p>
                    {t.dependencies != null && (
                      <p>Dependencies · {JSON.stringify(t.dependencies)}</p>
                    )}
                    <Badge value={t.status} />
                    <p>{t.update}</p>
                    <small>
                      {c.due && c.due < Date.now() / 1000
                        ? "Overdue"
                        : "Follow-up"}{" "}
                      · {date(c.due)}
                    </small>
                    {c.status !== "closed" && t.version === c.approved && (
                      <select
                        aria-label="Ticket status"
                        value={t.status}
                        onChange={async (e) => {
                          const ticket_status = e.target.value,
                            text = prompt("Describe progress or blockers");
                          if (!text?.trim()) return;
                          try {
                            await api.post("cases/" + c.id + "/ticket", {
                              ticket_status,
                              ticket_id: t.id,
                              version: c.version,
                              text,
                            });
                            toast.success("Ticket updated");
                          } catch (e) {
                            failure(e);
                          } finally {
                            refresh();
                          }
                        }}
                      >
                        {states.map((s) => (
                          <option key={s}>{s}</option>
                        ))}
                      </select>
                    )}
                  </section>
                ))}
            </section>
          ))}
        </div>
      )}
    </>
  );
}
