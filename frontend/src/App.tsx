import { useEffect, useState, lazy, Suspense } from "react";
import {
  Link,
  NavLink,
  Routes,
  Route,
  Navigate,
  useLocation,
  useNavigate,
} from "react-router-dom";
import {
  ShieldCheck,
  UserRound,
  LayoutDashboard,
  SquarePlus,
  Inbox,
  Bot,
  Blocks,
  ClipboardCheck,
  Kanban,
  Library,
  Users,
  ChartColumn,
  History,
  Settings,
  LogOut,
  PanelLeft,
  Bell,
  Sun,
  Moon,
  Search,
  X,
} from "lucide-react";
import { motion } from "framer-motion";
import { toast } from "sonner";
import { api, failure, useGet } from "./api/client";
import {
  Brand,
  Context,
  Loading,
  Selector,
  RequestList,
  pending,
  Empty,
} from "./components/Common";
import type { Account, Case, Project } from "./types";
import { Login } from "./pages/Login";
import { Composer } from "./components/Composer";
import { Applications, Knowledge, Members } from "./pages/Management";
import { Approvals, Tickets } from "./pages/Delivery";
import { Audit, Evaluation } from "./pages/Analytics";
const Dashboard = lazy(() => import("./pages/Dashboard"));
const Workspace = lazy(() => import("./pages/AIWorkspace"));
const links = [
  ["", "Overview", LayoutDashboard],
  ["new", "New Request", SquarePlus],
  ["requests", "My Requests", Inbox],
  ["workspace", "AI Workspace", Bot],
  ["applications", "Applications", Blocks],
  ["approvals", "Approvals", ClipboardCheck],
  ["tickets", "Engineering Tickets", Kanban],
  ["knowledge", "Knowledge Base", Library],
  ["users", "Users", Users],
  ["evaluation", "AI Evaluation", ChartColumn],
  ["audit", "Audit Logs", History],
  ["settings", "Settings", Settings],
] as const;
export default function App() {
  const [account, set] = useState<Account | null>(),
    navigate = useNavigate(),
    { pathname } = useLocation();
  const [dark, toggle] = useState(localStorage.theme === "dark");
  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.theme = dark ? "dark" : "light";
  }, [dark]);
  function load() {
    api
      .get<Account>("account")
      .then((r) => set(r.data))
      .catch((e) => {
        if (e.response?.status !== 401) failure(e);
        set(null);
      });
  }
  useEffect(() => {
    load();
    function expire() {
      set(null);
      toast.error("Session expired. Sign in again.");
    }
    window.addEventListener("expired", expire);
    return () => window.removeEventListener("expired", expire);
  }, []);
  if (account === undefined) return <Loading />;
  if (!account)
    return ["/register", "/login"].includes(pathname) ? (
      <Login
        key={pathname}
        signup={pathname === "/register"}
        done={() => {
          load();
          navigate("/");
        }}
      />
    ) : (
      <Navigate replace to="/login" />
    );
  return (
    <Shell
      account={account}
      dark={dark}
      theme={() => toggle(!dark)}
      reload={load}
      logout={async () => {
        try {
          await api.post("signout");
          set(null);
          navigate("/login");
        } catch (e) {
          failure(e);
        }
      }}
    />
  );
}
function Shell({
  account,
  dark,
  theme,
  logout,
  reload,
}: {
  account: Account;
  dark: boolean;
  theme: () => void;
  logout: () => void;
  reload: () => void;
}) {
  const [revision, bump] = useState(0),
    [selected, choose] = useState(""),
    [search, query] = useState(""),
    [open, menu] = useState(false),
    [alerts, bell] = useState(false);
  const { pathname } = useLocation(),
    navigate = useNavigate();
  const role = account.actor.split(":")[0],
    admin = role === "admin",
    engineering = admin || role === "engineer",
    product = admin || role === "stakeholder";
  const profile = admin
    ? "Admin / Reviewer"
    : role === "requester"
      ? "User"
      : "Reviewer · " + role;
  const projectsQuery = useGet<Project[]>("projects", revision, 30000);
  const data = useGet<{ cases: Case[] }>("cases", revision, 15000);
  const projects = projectsQuery?.data || [];
  const linked = pathname.startsWith("/workspace/")
    ? data?.data?.cases.find((c) => c.id === pathname.split("/")[2])?.project_id
    : undefined;
  const projectPage = [
    "/applications",
    "/knowledge",
    "/users",
    "/evaluation",
    "/audit",
  ].includes(pathname);
  const general = role === "requester" || (admin && !projectPage);
  const pid =
    linked ??
    projects.find((p) => p.id === selected)?.id ??
    (general ? "" : (projects[0]?.id ?? ""));
  useEffect(() => {
    if (linked !== undefined) choose(linked);
  }, [linked]);
  const cases = (data?.data?.cases || [])
    .filter((c) => c.project_id === pid)
    .sort((a, b) => b.updated - a.updated);
  const matches = cases.filter((c) =>
    [c.id, c.title, c.classification, c.status]
      .join(" ")
      .toLowerCase()
      .includes(search.toLowerCase()),
  );
  function refresh() {
    bump((n) => n + 1);
  }
  function select(id: string) {
    choose(id);
    query("");
    if (pathname.startsWith("/workspace")) navigate("/workspace");
  }
  const key = pathname.split("/")[1];
  const title =
    admin && key === "requests"
      ? "Requests"
      : links.find(([path]) => path === key)?.[1];
  const attention = cases.filter(
    (c) =>
      pending(c) ||
      ["needs context", "verification", "escalated", "blocked"].includes(
        c.status,
      ) ||
      (c.due && c.due < Date.now() / 1000),
  );
  useEffect(() => {
    menu(false);
    bell(false);
  }, [pathname]);
  return (
    <Context.Provider
      value={{
        account,
        admin,
        engineering,
        product,
        projects,
        pid,
        select,
        cases,
        refresh,
        revision,
        search,
      }}
    >
      <div className={"shell " + (open ? "toggled" : "")}>
        {open && (
          <button
            className="shade"
            aria-label="Close menu"
            onClick={() => menu(false)}
          />
        )}
        <aside>
          <Brand />
          <div className="role-label" title={profile}>
            {admin ? <ShieldCheck /> : <UserRound />}
            <span>{profile}</span>
          </div>
          {links.map(([path, name, Icon], i) =>
            !admin && i >= 4 && i <= 10 ? null : (
              <div key={name}>
                {[0, 4, 11].includes(i) && (
                  <small>
                    {i === 0 ? "Workspace" : i === 4 ? "Management" : "Account"}
                  </small>
                )}
                <NavLink title={name} to={"/" + path}>
                  <Icon />
                  <span>
                    {admin && path === "requests" ? "Requests" : name}
                  </span>
                </NavLink>
              </div>
            ),
          )}
          <button onClick={logout} title="Logout">
            <LogOut />
            <span>Logout</span>
          </button>
        </aside>
        <div className="min-w-0">
          <header>
            <button
              className="plain"
              aria-label="Toggle sidebar"
              onClick={() => menu(!open)}
            >
              <PanelLeft />
            </button>
            <div className="mr-auto">
              <small>
                {admin ? "Admin" : role === "requester" ? "User" : "Reviewer"}{" "}
                workspace /
              </small>
              <b>{title}</b>
            </div>
            <Selector />
            <div className="search">
              <Search />
              <input
                type="search"
                placeholder="Search requests"
                aria-label="Search requests"
                value={search}
                onChange={(e) => {
                  query(e.target.value);
                  if (key !== "requests") navigate("/requests");
                }}
              />
            </div>
            <button
              className="plain relative"
              aria-label="Notifications"
              onClick={() => bell(!alerts)}
            >
              <Bell />
              {!!attention.length && <i />}
            </button>
            <button className="plain" aria-label="Toggle theme" onClick={theme}>
              {dark ? <Sun /> : <Moon />}
            </button>
            <Link to="/settings" className="flex items-center gap-2">
              <span className="avatar">
                {account.email.slice(0, 2).toUpperCase()}
              </span>
              <div className="profile">
                {account.email}
                <small>{profile}</small>
              </div>
            </Link>
            {alerts && (
              <div className="card alerts">
                <button
                  className="float-right"
                  onClick={() => bell(false)}
                  aria-label="Close"
                >
                  <X />
                </button>
                <h2>Needs attention</h2>
                <RequestList items={attention} />
              </div>
            )}
          </header>
          <motion.main
            key={pathname + pid}
            initial={{ opacity: 0.5, y: 3 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.16 }}
          >
            <Suspense fallback={<Loading />}>
              {projectsQuery?.error || data?.error ? (
                <button onClick={refresh}>Retry loading workspace</button>
              ) : !projectsQuery || !data ? (
                <Loading />
              ) : (
                <Routes>
                  <Route
                    path="/"
                    element={<Dashboard attention={attention} />}
                  />
                  <Route path="/new" element={<Composer full />} />
                  <Route
                    path="/requests"
                    element={
                      <section className="card">
                        <h2>
                          {admin ? "Requests" : "My Requests"} ·{" "}
                          {matches.length}
                        </h2>
                        <RequestList items={matches} />
                      </section>
                    }
                  />
                  <Route path="/workspace/:id?" element={<Workspace />} />
                  {admin && (
                    <>
                      <Route path="/applications" element={<Applications />} />
                      <Route path="/approvals" element={<Approvals />} />
                      <Route path="/tickets" element={<Tickets />} />
                      <Route path="/knowledge" element={<Knowledge />} />
                      <Route
                        path="/users"
                        element={<Members reload={reload} />}
                      />
                      <Route path="/evaluation" element={<Evaluation />} />
                      <Route path="/audit" element={<Audit />} />
                    </>
                  )}
                  <Route
                    path="/settings"
                    element={
                      <section className="card">
                        <h2>Account settings</h2>
                        <p>
                          {account.email} · {profile}
                        </p>
                        <button onClick={theme}>
                          {dark ? "Light" : "Dark"} mode
                        </button>{" "}
                        <button onClick={logout}>Sign out</button>
                        {role !== "requester" && !pid && (
                          <Empty>No project access yet.</Empty>
                        )}
                      </section>
                    }
                  />
                  <Route path="*" element={<Navigate replace to="/" />} />
                </Routes>
              )}
            </Suspense>
          </motion.main>
        </div>
      </div>
    </Context.Provider>
  );
}
