import { useState, useEffect, useRef } from "react";
import { Link, useParams } from "react-router-dom";
import {
  Activity,
  Bot,
  Send,
  LoaderCircle,
  MessagesSquare,
} from "lucide-react";
import { toast } from "sonner";
import hljs from "highlight.js/lib/common";
import "highlight.js/styles/github-dark.css";
import {
  useWorkspace,
  RequestList,
  Badge,
  Loading,
  date,
  Empty,
} from "../components/Common";
import { api, failure, useGet } from "../api/client";
import type { Account, Case, DocumentRow } from "../types";
function code(text: string, diff = false) {
  return (
    <pre className="hljs">
      {diff ? (
        text.split("\n").map((line, i) => (
          <div
            key={i}
            className={
              line.startsWith("+")
                ? "added"
                : line.startsWith("-")
                  ? "removed"
                  : ""
            }
          >
            {line}
          </div>
        ))
      ) : (
        <code
          dangerouslySetInnerHTML={{
            __html: hljs.highlightAuto(text.slice(0, 20000), [
              "javascript",
              "typescript",
              "python",
              "json",
              "sql",
              "java",
              "bash",
            ]).value,
          }}
        />
      )}
    </pre>
  );
}
function fields(value: unknown): React.ReactNode {
  if (value === null || value === undefined) return "—";
  if (Array.isArray(value))
    return value.length ? (
      <ul className="list-disc pl-4">
        {value.map((v, i) => (
          <li key={i}>{fields(v)}</li>
        ))}
      </ul>
    ) : (
      "None recorded"
    );
  if (typeof value === "object")
    return Object.entries(value).map(([k, v]) => (
      <div key={k} className="my-2">
        <small className="capitalize">{k.replaceAll("_", " ")}</small>
        {fields(v)}
      </div>
    ));
  return String(value);
}
function Details({ c }: { c: Case }) {
  const { admin, pid } = useWorkspace();
  const members = useGet<Account[]>(
    admin && pid ? "projects/" + pid + "/members" : "",
  );
  const { refresh } = useWorkspace();
  const docs = useGet<DocumentRow[]>(
    admin && c.sources?.length ? "projects/" + pid + "/documents" : "",
  );
  return (
    <>
      <details open>
        <summary>Request details</summary>
        <p>{c.messages[0][1]}</p>
        {admin && members?.data && c.status !== "closed" && (
          <label>
            Assigned member
            <select
              className="w-full"
              value={c.assigned}
              onChange={async (e) => {
                if (
                  !confirm(
                    "Give this member access to the request and assign follow-ups?",
                  )
                )
                  return;
                try {
                  await api.post("cases/" + c.id + "/assign", {
                    version: c.version,
                    assigned: e.target.value,
                  });
                  refresh();
                } catch (e) {
                  failure(e);
                }
              }}
            >
              {members.data.map((m) => (
                <option key={m.actor} value={m.actor}>
                  {m.email}
                </option>
              ))}
            </select>
          </label>
        )}
        {c.classification} · {c.reason}
        <small>
          {c.repository} {c.branch} · {c.patch_attempts} repair attempts
        </small>
        {c.delivery && <p>Delivery evidence · {c.delivery}</p>}
        {c.pull_request && (
          <a href={c.pull_request.url} target="_blank" rel="noreferrer">
            PR #{c.pull_request.number} ·{" "}
            {c.pr_status?.merged ? "Merged" : c.pr_status?.state || "Submitted"}
          </a>
        )}
      </details>
      {!!c.sources?.length && (
        <details>
          <summary>Retrieved documents</summary>
          {c.sources.map((id) => (
            <p key={id}>
              #{id} {docs?.data?.find((d) => d.id === id)?.body}
            </p>
          ))}
        </details>
      )}
      {c.prds
        .slice()
        .reverse()
        .map((prd) => (
          <details key={prd.version} open={prd.version === c.prds.length}>
            <summary>
              PRD v{prd.version}{" "}
              {c.approved === prd.version ? "· Approved" : ""}
            </summary>
            {fields(prd.content)}
          </details>
        ))}
      {c.diff && (
        <details open>
          <summary>Proposed changes</summary>
          {code(c.diff, true)}
        </details>
      )}
      {c.evidence.map((e, i) => (
        <details key={i}>
          <summary>
            {e.tool || "Validation"} ·{" "}
            {e.state ||
              e.validation ||
              (e.result?.error || e.result?.exit_code
                ? "Failed"
                : "Recorded")}{" "}
            {e.path}
          </summary>
          {e.result?.output ? (
            <>
              Exit {e.result.exit_code ?? "—"}
              {code(e.result.output, e.tool === "diff")}
            </>
          ) : (
            fields(e.result)
          )}
        </details>
      ))}
      {Object.entries({
        "Decision history": c.decisions.map((d) => ({
          action: d.decision.action,
          summary: d.decision.reason,
        })),
        Agreements: c.agreements,
        Tickets: c.tickets,
        "Follow-ups": c.events.filter((e) => e.action === "follow-up"),
      }).map(([key, rows]) =>
        rows.length ? (
          <details key={key}>
            <summary>
              {key} · {rows.length}
            </summary>
            {fields(rows)}
          </details>
        ) : null,
      )}
    </>
  );
}
export default function AIWorkspace() {
  const { id } = useParams(),
    { cases, pid, account, engineering, product, refresh, revision } =
      useWorkspace();
  const [text, set] = useState(""),
    [busy, working] = useState(false),
    [details, view] = useState(false);
  const result = useGet<Case>(id ? "cases/" + id : "", revision, 3000),
    c = result?.data;
  const thread = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (thread.current) thread.current.scrollTop = thread.current.scrollHeight;
  }, [c?.messages.length]);
  if (!id)
    return (
      <section className="card">
        <h2>Choose a request</h2>
        <RequestList items={cases} />
      </section>
    );
  if (result?.error || (c && c.project_id !== pid))
    return (
      <Empty>
        Unavailable in this project. <Link to="/requests">View requests</Link>
      </Empty>
    );
  if (!c) return <Loading />;
  const owner = c.owner === account.actor,
    status = c.status,
    processing =
      busy ||
      (status === "investigating" && Date.now() / 1000 - c.updated < 120);
  const actions: Record<string, string> = {};
  if (status !== "closed") {
    if (
      !["conflict", "approval", "review", "pr approval"].includes(status) ||
      (status === "approval" && !c.prds.length)
    )
      actions.run = "Retry agent";
    if (product && status === "approval" && c.prds.length)
      actions.approve = "Approve PRD";
    if (product && status === "conflict") actions.resolve = "Resolve conflict";
    if (engineering && status === "review") actions.accept = "Approve changes";
    if (engineering && status === "pr approval")
      actions.pr = "Create pull request";
    if (actions.approve || actions.accept || actions.pr) {
      actions.reject = "Reject";
      actions.revise = "Request changes";
    }
    if (engineering && !["conflict", "escalated"].includes(status))
      actions.escalate = "Escalate";
    if (engineering && ["delivery", "blocked", "escalated"].includes(status))
      actions.deliver = "Record delivery";
    if (owner && status === "verification")
      actions.confirm = "Confirm resolution";
  }
  if (owner && ["verification", "closed"].includes(status))
    actions.reopen = "Reopen";
  async function submit(action: string) {
    if (!c) return;
    if (!text.trim() && !["run", "approve", "accept", "pr"].includes(action))
      return toast.error("Enter a comment or evidence first.");
    if (
      !["run", "reply"].includes(action) &&
      !window.confirm(actions[action] + " for version " + c.version + "?")
    )
      return;
    working(true);
    try {
      await api.post("cases/" + id + "/" + action, {
        text,
        version: c.version,
      });
      set("");
      toast.success("Request updated");
    } catch (e) {
      failure(e);
    } finally {
      working(false);
      refresh();
    }
  }
  return (
    <>
      <div className="flex gap-3 items-center flex-wrap">
        <Link to="/workspace">Requests /</Link>
        <b>{c.title}</b>
        <Badge value={status} />
        <small>v{c.version}</small>
      </div>
      <div className="grid gap-4 lg:grid-cols-[1.3fr_1fr]">
        <section className="card flex flex-col">
          <h2>
            <MessagesSquare />
            Conversation
          </h2>
          <div ref={thread} className="thread">
            {c.messages.map(([who, msg], i) => (
              <div
                key={i}
                className={"bubble " + (who === account.actor ? "mine" : "")}
              >
                <small>
                  {who === account.actor ? "You" : who} ·{" "}
                  {date(c.timestamps?.[i])}
                </small>
                {msg}
              </div>
            ))}
          </div>
          {processing && (
            <p className="flex gap-2">
              <LoaderCircle className="animate-spin" />
              Processing request…
            </p>
          )}
          {(status !== "closed" || owner) && (
            <>
              <textarea
                aria-label="Message"
                rows={3}
                value={text}
                onChange={(e) => set(e.target.value)}
                placeholder="Reply, add evidence or explain a decision…"
              />
              <div className="flex flex-wrap gap-2">
                {status !== "closed" && (
                  <button
                    disabled={processing}
                    className="primary"
                    onClick={() => submit("reply")}
                  >
                    <Send />
                    Send reply
                  </button>
                )}
                {Object.entries(actions).map(([action, label]) => (
                  <button
                    key={action}
                    disabled={processing}
                    onClick={() => submit(action)}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </>
          )}
        </section>
        <section className="card max-h-[80vh] overflow-auto">
          <div className="flex gap-2 mb-4">
            <button
              className={!details ? "primary" : ""}
              onClick={() => view(false)}
            >
              <Activity />
              Execution
            </button>
            <button
              className={details ? "primary" : ""}
              onClick={() => view(true)}
            >
              <Bot />
              Details & evidence
            </button>
          </div>
          {details ? (
            <Details c={c} />
          ) : (
            c.events
              .slice()
              .reverse()
              .map((e) => (
                <div className="event" key={e.version}>
                  <b>{e.step?.tool || e.step?.action || e.action}</b>{" "}
                  <Badge value={e.step?.state || e.status || "Recorded"} />
                  <small>
                    {date(e.at)} · {e.actor} · {e.classification}
                  </small>
                  {e.step?.error && <p>{e.step.error}</p>}
                  {e.step?.reason && <p>{e.step.reason}</p>}
                </div>
              ))
          )}
        </section>
      </div>
    </>
  );
}
