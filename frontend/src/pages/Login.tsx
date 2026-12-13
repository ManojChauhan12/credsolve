import { useState } from "react";
import { useForm } from "react-hook-form";
import {
  Eye,
  EyeOff,
  ArrowRight,
  GitPullRequest,
  MessagesSquare,
  ShieldCheck,
} from "lucide-react";
import { Link } from "react-router-dom";
import { Brand } from "../components/Common";
import { api, failure } from "../api/client";
export function Login({ signup, done }: { signup: boolean; done: () => void }) {
  const {
    register,
    handleSubmit,
    formState: { isSubmitting },
  } = useForm<{ email: string; password: string }>();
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
            await api.post(signup ? "signup" : "signin", values);
            done();
          } catch (e) {
            failure(e);
          }
        })}
      >
        <h1>{signup ? "Create your account" : "Welcome back"}</h1>
        <p>
          {signup
            ? "Join ResolveIQ as a standard user."
            : "Sign in to your ResolveIQ workspace."}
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
              ? "Create account"
              : "Sign in"}
          <ArrowRight />
        </button>
        <p className="text-center">
          {signup ? "Already registered?" : "New to ResolveIQ?"}{" "}
          <Link to={signup ? "/login" : "/register"}>
            {signup ? "Sign in" : "Create account"}
          </Link>
        </p>
      </form>
    </div>
  );
}
