import { useState } from "react";
import { useForm } from "react-hook-form";
import {
  UserRound,
  Eye,
  EyeOff,
  ArrowRight,
  GitPullRequest,
  MessagesSquare,
  ShieldCheck,
} from "lucide-react";
import { Link, useSearchParams, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { Brand } from "../components/Common";
import { api, failure } from "../api/client";
export function Login({ signup, done }: { signup: boolean; done: () => void }) {
  const {
    register,
    handleSubmit,
    formState: { isSubmitting },
  } = useForm<{ email: string; password: string }>();
  const [params, setParams] = useSearchParams();
  const admin = params.get("role") === "admin";
  const chooseAdmin = (enabled: boolean) =>
    setParams(enabled ? { role: "admin" } : {}, { replace: true });
  const navigate = useNavigate();
  const [visible, set] = useState(false);
  return (
    <div className="auth">
      <section>
        <Brand />
        <div>
          <h1>
            From open questions
            <br />
            to verified outcomes.
          </h1>
          <p>
            Keep business context, engineering evidence and human decisions
            together.
          </p>
          <div className="flex gap-5 mt-8">
            <MessagesSquare />
            <GitPullRequest />
            <ShieldCheck />
          </div>
        </div>
        <small>PRODUCT & ENGINEERING</small>
      </section>
      <form
        onSubmit={handleSubmit(async (values) => {
          try {
            if (signup && admin) {
              const { data } = await api.post("signup-admin", values);
              if (!data.pending) {
                done();
                return;
              }
              toast.success(
                "Ask an existing admin to approve your request under Users.",
              );
              navigate("/login?role=admin", { replace: true });
              return;
            }
            if (signup) await api.post("signup", values);
            else
              await api.post("signin", {
                ...values,
                portal: admin ? "admin" : "user",
              });
            done();
          } catch (e) {
            failure(e);
          }
        })}
      >
        <h1>{signup ? "Create your account" : "Welcome back"}</h1>
        <div className="portals" role="group" aria-label="Account type">
          <button
            type="button"
            disabled={isSubmitting}
            aria-pressed={!admin}
            onClick={() => chooseAdmin(false)}
          >
            <UserRound />
            User
          </button>
          <button
            type="button"
            disabled={isSubmitting}
            aria-pressed={admin}
            onClick={() => chooseAdmin(true)}
          >
            <ShieldCheck />
            Admin
          </button>
        </div>
        <p>
          {signup
            ? admin
              ? "Create an administrator account to manage your workspace."
              : "Join ResolveIQ as a standard user."
            : admin
              ? "Use an administrator account to manage applications, users and approvals."
              : "Submit requests, reply to the AI and track resolutions."}
        </p>
        <label>
          Email address
          <input
            type="email"
            placeholder="you@company.com"
            autoComplete="username"
            required
            {...register("email")}
          />
        </label>
        <label>
          Password
          <div className="relative">
            <input
              required
              placeholder="At least 10 characters"
              type={visible ? "text" : "password"}
              minLength={10}
              maxLength={128}
              autoComplete={signup ? "new-password" : "current-password"}
              {...register("password")}
            />
            <button
              className="plain absolute right-1 top-1"
              type="button"
              aria-label="Toggle password visibility"
              onClick={() => set(!visible)}
            >
              {visible ? <EyeOff /> : <Eye />}
            </button>
          </div>
        </label>
        <button className="primary w-full" disabled={isSubmitting}>
          {isSubmitting
            ? "Please wait…"
            : signup
              ? admin
                ? "Create admin account"
                : "Create account"
              : "Sign in"}
          <ArrowRight />
        </button>
        <p className="text-center">
          {signup ? "Already registered?" : "New to ResolveIQ?"}{" "}
          <Link
            to={
              (signup ? "/login" : "/register") + (admin ? "?role=admin" : "")
            }
          >
            {signup ? "Sign in" : admin ? "Sign up as Admin" : "Create account"}
          </Link>
        </p>
      </form>
    </div>
  );
}
