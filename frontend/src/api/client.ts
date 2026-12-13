import axios from "axios";
import { toast } from "sonner";
import { useEffect, useState } from "react";
const base = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
export const api = axios.create({
  baseURL: base.endsWith("/api") ? base : base + "/api",
  withCredentials: true,
  timeout: 600000,
});
api.interceptors.response.use(
  (r) => r,
  (error) => {
    if (
      error.response?.status === 401 &&
      !["signin", "account"].includes(error.config?.url)
    )
      window.dispatchEvent(new Event("expired"));
    return Promise.reject(error);
  },
);
export function failure(e: unknown) {
  if (!axios.isCancel(e))
    toast.error(
      axios.isAxiosError(e)
        ? e.response?.data?.detail || e.message
        : "Something went wrong. Please retry.",
    );
}
export function useGet<T>(path: string, revision = 0, poll = 0) {
  const [response, set] = useState<{
    path: string;
    data?: T;
    error?: boolean;
  }>();
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    let timer: number;
    async function load(retry = true) {
      try {
        const { data } = await api.get<T>(path, { signal: controller.signal });
        if (!controller.signal.aborted) set({ path, data });
      } catch (e) {
        if (controller.signal.aborted) return;
        if (
          retry &&
          axios.isAxiosError(e) &&
          (!e.response || e.response.status >= 500)
        ) {
          timer = window.setTimeout(() => load(false), 1200);
          return;
        }
        failure(e);
        set({ path, error: true });
        return;
      }
      if (poll && !controller.signal.aborted)
        timer = window.setTimeout(load, poll);
    }
    load();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [path, revision, poll]);
  return response?.path === path ? response : undefined;
}
