import { useForm } from "react-hook-form";
import { ArrowUpRight, Sparkles } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { Selector, useWorkspace } from "./Common";
import { api, failure } from "../api/client";
import type { Case } from "../types";
export function Composer({ full = false }: { full?: boolean }) {
  const { pid, projects, admin, refresh } = useWorkspace(),
    navigate = useNavigate();
  const {
    register,
    handleSubmit,
    formState: { isSubmitting },
  } = useForm<{ title: string; text: string }>();
  const enabled = pid && !projects.find((p) => p.id === pid)?.disconnected;
  return (
    <form
      className="card composer"
      onSubmit={handleSubmit(async (body) => {
        try {
          const { data } = await api.post<Case>("cases?defer=true", {
            ...body,
            project_id: pid,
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
        <Selector />
        <button className="primary" disabled={!enabled || isSubmitting}>
          {isSubmitting ? "Starting…" : "Start AI Investigation"}
          <ArrowUpRight />
        </button>
      </div>
      {!enabled && (
        <p>
          {admin ? (
            <Link to="/applications">Connect an application to start →</Link>
          ) : (
            "Ask your administrator for access to an active project."
          )}
        </p>
      )}
    </form>
  );
}
