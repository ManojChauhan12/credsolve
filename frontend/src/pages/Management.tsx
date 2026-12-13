import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link } from "react-router-dom";
import { Plus, Plug } from "lucide-react";
import { toast } from "sonner";
import { api, failure, useGet } from "../api/client";
import { date, Empty, Loading, useWorkspace } from "../components/Common";
import type { Account, DocumentRow, Project } from "../types";
const inputs = {
  organization: "Organization",
  name: "Application name",
  description: "Description",
  repository: "GitHub repository URL",
  github_token: "GitHub token",
  branch: "Branch",
  api_urls: "Approved API URLs (one per line)",
  database_path: "SQLite file under integration root",
  log_path: "Log file under integration root",
  test_image: "Docker image",
  test_command: "Test command",
  documentation: "Add business documentation",
};
type Values = Record<keyof typeof inputs, string>;
type Config = Omit<Values, "api_urls" | "github_token"> &
  Project & {
    api_urls?: string[];
    api_url?: string;
    has_token: boolean;
    checked?: number;
    checks?: Record<string, string>;
  };
function Editor({ config, close }: { config?: Config; close: () => void }) {
  const { select, refresh } = useWorkspace();
  const {
    register,
    handleSubmit,
    formState: { isSubmitting },
  } = useForm<Values>({
    defaultValues: {
      test_image: "python:3.12-slim",
      test_command: "python -m unittest discover",
      ...config,
      api_urls: config?.api_urls?.join("\n") || config?.api_url || "",
    },
  });
  const [clear, toggle] = useState(false);
  return (
    <form
      className="card"
      onSubmit={handleSubmit(async (values) => {
        if (
          !confirm(
            config
              ? "Save these integration changes?"
              : "Connect this application?",
          )
        )
          return;
        const body = {
          ...values,
          api_url: "",
          api_urls: values.api_urls
            .split("\n")
            .map((v) => v.trim())
            .filter(Boolean),
          clear_token: clear,
        };
        try {
          const r = config
            ? await api.put("projects/" + config.id, body)
            : await api.post("projects", body);
          refresh();
          select(r.data.id);
          close();
          toast.success("Application saved");
        } catch (e) {
          failure(e);
        }
      })}
    >
      <h2>{config ? "Edit configuration" : "Connect application"}</h2>
      <p>
        Only the application name is required. Use operator-approved sources and
        paths.
      </p>
      <div className="grid gap-x-5 md:grid-cols-2">
        {(Object.keys(inputs) as (keyof Values)[]).map((k) => (
          <label key={k}>
            {inputs[k]}
            {["api_urls", "documentation", "description"].includes(k) ? (
              <textarea {...register(k)} />
            ) : (
              <input
                type={
                  k === "github_token"
                    ? "password"
                    : k === "repository"
                      ? "url"
                      : "text"
                }
                placeholder={
                  k === "github_token" && config?.has_token
                    ? "•••••••• · Leave blank to retain"
                    : ""
                }
                autoComplete="off"
                required={k === "name"}
                {...register(k)}
              />
            )}
          </label>
        ))}
      </div>
      {config?.has_token && (
        <label>
          <input
            type="checkbox"
            checked={clear}
            onChange={(e) => toggle(e.target.checked)}
          />{" "}
          Remove saved token
        </label>
      )}
      <button disabled={isSubmitting} className="primary">
        Save application
      </button>{" "}
      <button type="button" onClick={close}>
        Cancel
      </button>
    </form>
  );
}
export function Applications() {
  const { projects, pid, select, revision, refresh } = useWorkspace();
  const [mode, edit] = useState(""),
    [busy, working] = useState(false);
  const path = "projects/" + pid,
    query = useGet<Config>(pid ? path : "", revision),
    config = query?.data;
  async function run(action: string) {
    if (
      !confirm(
        action === "validate"
          ? "Check the configured connections?"
          : action.includes("?")
            ? "Queue application deletion for approval?"
            : "Queue disconnection for approval?",
      )
    )
      return;
    working(true);
    try {
      await api.post(path + "/" + action);
      refresh();
      toast.success(
        action === "validate"
          ? "Connection checks complete"
          : "Review the pending action in Approvals",
      );
    } catch (e) {
      failure(e);
    } finally {
      working(false);
    }
  }
  if (mode || !pid)
    return (
      <Editor
        config={mode === "edit" ? config : undefined}
        close={() => edit("")}
      />
    );
  return (
    <>
      <button className="primary" onClick={() => edit("new")}>
        <Plus />
        Connect application
      </button>
      <div className="grid md:grid-cols-[1fr_2fr] gap-4">
        <section className="card">
          {projects.map((p) => (
            <button
              key={p.id}
              className={"w-full mb-2 " + (p.id === pid ? "primary" : "")}
              onClick={() => select(p.id)}
            >
              <Plug />
              {p.name}
            </button>
          ))}
        </section>
        {config ? (
          <section className="card">
            <h2>{config.name}</h2>
            <small>
              {config.organization} · {pid}
            </small>
            <p>{config.description}</p>
            {Object.entries({
              repository: config.repository,
              api_url: config.api_urls?.join(", ") || config.api_url,
              database_path: config.database_path,
              log_path: config.log_path,
            }).map(([k, v]) => (
              <div className="item justify-between" key={k}>
                <div>
                  {k.replace("_", " ")}
                  <small>{v || "Unconfigured"}</small>
                </div>
                {v &&
                  (config.disconnected
                    ? "Disconnected"
                    : config.checks?.[k] || "Unchecked")}
              </div>
            ))}
            <p>
              Token · {config.has_token ? "••••••••" : "None"} · Branch ·{" "}
              {config.branch || "Repository default"}
            </p>
            <p>Last connection check · {date(config.checked)}</p>
            <div className="flex flex-wrap gap-2">
              <button onClick={() => edit("edit")}>
                {config.disconnected ? "Reconnect" : "Edit"}
              </button>
              {!config.disconnected && (
                <>
                  <button disabled={busy} onClick={() => run("validate")}>
                    {busy ? "Checking…" : "Check connections"}
                  </button>
                  <button onClick={() => run("disconnect")}>Disconnect</button>
                </>
              )}
              <button
                className="danger"
                onClick={() => run("disconnect?delete=true")}
              >
                Delete
              </button>
            </div>
          </section>
        ) : query?.error ? (
          <button onClick={refresh}>Retry</button>
        ) : (
          <Loading />
        )}
      </div>
    </>
  );
}
export function Members({ reload }: { reload: () => void }) {
  const { account, pid, revision, refresh } = useWorkspace(),
    path = "projects/" + pid;
  const members = useGet<Account[]>(pid ? path + "/members" : "", revision);
  const pending =
    useGet<Account>("account", revision, 15000)?.data?.pending ??
    account.pending;
  async function mutate(url: string, email?: string, remove = false) {
    if (!confirm("Change access for this account?")) return;
    try {
      if (remove) await api.delete(url);
      else await api.post(url, { text: email });
      refresh();
      reload();
      toast.success("Access updated");
    } catch (e) {
      failure(e);
    }
  }
  return (
    <section className="card">
      <h2>Project members</h2>
      {pid ? (
        <>
          <form
            className="flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              mutate(
                path + "/grant",
                String(new FormData(e.currentTarget).get("email")),
              );
            }}
          >
            <input
              type="email"
              required
              placeholder="Registered email address"
              name="email"
            />
            <button>Grant access</button>
          </form>
          {members?.data?.map((m) => (
            <div key={m.actor} className="item justify-between">
              {m.email} · {m.actor.split(":")[0]}
              {m.actor !== account.actor && (
                <button
                  onClick={() =>
                    mutate(path + "/members/" + m.actor, undefined, true)
                  }
                >
                  Revoke
                </button>
              )}
            </div>
          ))}
        </>
      ) : (
        <Empty>Connect an application first.</Empty>
      )}
      {!!pending.length && <h2 className="mt-6">Pending account approvals</h2>}
      {pending.map(([id, email]) => (
        <button key={id} onClick={() => mutate("approve-user/" + id)}>
          Approve {id.split(":")[0]} · {email}
        </button>
      ))}
    </section>
  );
}
export function Knowledge() {
  const { pid, revision, refresh, cases } = useWorkspace(),
    path = "projects/" + pid + "/documents";
  const [text, set] = useState(""),
    [filter, find] = useState("");
  const docs = useGet<DocumentRow[]>(pid ? path : "", revision);
  if (!pid) return <Empty>Connect an application first.</Empty>;
  return (
    <>
      <section className="card">
        <h2>Project knowledge</h2>
        <textarea
          value={text}
          onChange={(e) => set(e.target.value)}
          placeholder="Include the source, effective date and approved guidance…"
        />
        <button
          className="primary"
          disabled={!text.trim()}
          onClick={async () => {
            try {
              await api.post("knowledge", { text, project_id: pid });
              set("");
              refresh();
              toast.success("Document saved");
            } catch (e) {
              failure(e);
            }
          }}
        >
          Add document
        </button>
      </section>
      <input
        type="search"
        placeholder="Search documents and requests"
        onChange={(e) => find(e.target.value.toLowerCase())}
      />
      {docs?.data
        ?.filter((d) => d.body.toLowerCase().includes(filter))
        .map((d) => (
          <section key={d.id} className="card">
            <small>
              #{d.id} · {d.actor} · {date(d.at)} ·{" "}
              {d.active ? "Current" : "Archived"}
            </small>
            <p className="whitespace-pre-wrap">{d.body}</p>
            {d.active && (
              <button
                onClick={async () => {
                  if (
                    confirm(
                      "Archive this document and exclude it from future retrieval?",
                    )
                  )
                    try {
                      await api.post(path + "/" + d.id);
                      refresh();
                    } catch (e) {
                      failure(e);
                    }
                }}
              >
                Archive
              </button>
            )}
          </section>
        ))}
      {docs?.data?.length === 0 && <Empty>No project documents yet.</Empty>}
      {cases
        .filter(
          (c) =>
            c.title.toLowerCase().includes(filter) &&
            (c.status === "closed" || c.prds.length),
        )
        .map((c) => (
          <Link key={c.id} to={"/workspace/" + c.id}>
            {c.title} · {c.prds.length} PRDs · {c.status}
          </Link>
        ))}
    </>
  );
}
