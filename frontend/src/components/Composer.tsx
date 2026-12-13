import { useForm } from "react-hook-form";
import { ArrowUpRight, Sparkles } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { Selector, useWorkspace } from "./Common";
import { api, failure } from "../api/client";
import type { Case } from "../types";
export function Composer({ full = false }: { full?: boolean }) {
  const { pid, projects, admin, refresh, account } = useWorkspace(),
    navigate = useNavigate();
  const {
    register,
    handleSubmit,
    formState: { isSubmitting },
  } = useForm<{ title: string; text: string }>();
  const user = account.actor.startsWith("requester:");
  const enabled = pid
    ? !projects.find((p) => p.id === pid)?.disconnected
    : user || admin;
  return (
    <form
      className="card composer"
      onSubmit={handleSubmit(async (body) => {
        try {
          const { data } = await api.post<Case>("cases?defer=true", {
            ...body,
            project_id: pid || undefined,
          });
          refresh();
          navigate("/workspace/" + data.id);
        } catch (e) {
          failure(e);
        }
      })}
    >
      <h1>
        <Sparkles />
        What can we resolve today?
      </h1>
      {full && (
        <label>
          Request title (optional)
          <input maxLength={180} {...register("title")} />
        </label>
      )}
      <textarea
        aria-label="Problem description"
        required
        rows={full ? 8 : 3}
        maxLength={30000}
        placeholder="Describe a problem, a new feature or an outcome you want to achieve…"
        {...register("text")}
      />
      <div className="flex gap-2 justify-between flex-wrap">
        {!user && <Selector />}
        <button className="primary ml-auto" disabled={!enabled || isSubmitting}>
          {isSubmitting ? "Starting…" : "Start AI Investigation"}
          <ArrowUpRight />
        </button>
      </div>
      {user && !pid && <small>Visible to you and workspace admins.</small>}
      {!enabled && (
        <p>
          {admin ? (
            <Link to="/applications">Connect an application to start →</Link>
          ) : (
            "This project is disconnected. Choose General requests in the header to continue."
          )}
        </p>
      )}
    </form>
  );
}
