import json, uuid, threading
from contextlib import asynccontextmanager
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()
from fastapi import BackgroundTasks, FastAPI, Depends, HTTPException
import os, re
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.exceptions import RequestValidationError
from . import management


class PublicJSON(JSONResponse):
    def render(self, content):
        def clean(value):
            if isinstance(value, dict):
                return {
                    k: clean(v)
                    for k, v in value.items()
                    if str(k).lower()
                    not in {
                        "password",
                        "token",
                        "authorization",
                        "github_token",
                        "api_key",
                        "reasoning",
                        "chain_of_thought",
                        "secret",
                    }
                }
            if isinstance(value, list) or isinstance(value, tuple):
                return [clean(v) for v in value]
            if isinstance(value, str):
                return re.sub(
                    r'(?i)(?:bearer\s+|sk-or-|ghp_|github_pat_|(?:password|secret|api[_-]?key|token)["\x27]?\s*[:=]\s*["\x27]?)[^\s",}]+',
                    "[redacted]",
                    value,
                )
            return value

        return super().render(clean(content))


from pydantic import BaseModel, Field
from . import accounts, store, agent, tools, projects
from .accounts import identity

lock = threading.RLock()


@asynccontextmanager
async def lifespan(app):
    store.init()
    accounts.init()
    projects.init()
    stop = threading.Event()

    def worker():
        while not stop.wait(30):
            with lock:
                store.remind()
                monitor()

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    yield
    stop.set()
    thread.join()


app = FastAPI(title="ResolveIQ", lifespan=lifespan, default_response_class=PublicJSON)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv(
        "FRONTEND_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(","),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type"],
)
app.include_router(management.router)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse(
        {"detail": ", ".join(str(e["loc"][-1]) + " " + e["msg"] for e in exc.errors())},
        status_code=422,
    )


app.include_router(accounts.router)


class Input(BaseModel):
    text: str = Field(default="", max_length=30000)
    title: str = Field(default="", max_length=180)
    version: int = 0
    project_id: str = ""
    assigned: str = ""
    ticket_id: int = 0
    ticket_status: str = ""


def require(ok, message, code=409):
    if not ok:
        raise HTTPException(code, message)


def save(c, actor, action):
    with store.connect(True) as db:
        store.save(db, c, actor, action)


def visible(c, actor):
    if actor.startswith("requester:"):
        c = {
            **c,
            "evidence": [
                {
                    "tool": e.get("tool"),
                    "state": "Failed"
                    if e.get("result", {}).get("error")
                    or e.get("result", {}).get("exit_code")
                    else "Recorded",
                }
                for e in c["evidence"]
            ],
            "decisions": [],
        }
        c.pop("diff", None)
    else:
        c = {
            **c,
            "decisions": [
                {
                    "decision": {
                        key: entry["decision"].get(key)
                        for key in ("action", "reason", "classification")
                    },
                    "metrics": entry.get("metrics", {}),
                }
                for entry in c["decisions"]
            ],
        }
    return c


def advance(c, actor):
    with store.connect() as db:
        history = [
            {
                k: h.get(k)
                for k in (
                    "id",
                    "title",
                    "classification",
                    "status",
                    "prds",
                    "agreements",
                    "delivery",
                    "reason",
                )
            }
            for h in store.listing(db)
            if h["id"] != c["id"]
            and h.get("project_id") == c["project_id"]
            and (
                h["owner"] == c["owner"]
                if not c["project_id"]
                else not actor.startswith("requester:") or h["owner"] == actor
            )
        ][:20]
        docs = (
            db.execute(
                "SELECT id,at,body FROM project_docs WHERE pid=? AND active=1 ORDER BY id DESC LIMIT 20",
                (c["project_id"],),
            ).fetchall()
            if c["project_id"]
            else []
        )
    try:
        config = projects.get(c["project_id"], actor, True) if c["project_id"] else {}
        agent.run(c, history, docs, actor, lambda: save(c, actor, "agent step"), config)
    except Exception:
        c["status"] = "blocked"
        c["messages"].append(
            [
                "system",
                "Investigation stopped. Check integration configuration and retry.",
            ]
        )
        save(c, actor, "execution failed")


@app.get("/api/cases")
def cases(actor=Depends(identity)):
    allowed = {p["id"] for p in projects.listing(actor)}
    with store.connect() as db:
        return {
            "actor": actor,
            "cases": [
                visible(c, actor)
                for c in store.listing(db)
                if (c.get("project_id") == "" and store.can_view_general(c, actor))
                or c.get("project_id") in allowed
                and (
                    not actor.startswith("requester:")
                    or actor in (c["owner"], c.get("assigned"))
                )
            ],
        }


def start_investigation(cid, actor, version):
    with lock:
        with store.connect() as db:
            case = store.get(db, cid, actor)
        if case["version"] == version:
            advance(case, actor)


@app.post("/api/cases")
def create(
    body: Input,
    background: BackgroundTasks,
    defer: bool = False,
    actor=Depends(identity),
):
    require(body.text.strip(), "Describe the problem", 422)
    with lock:
        require(
            (not body.project_id and actor.startswith(("requester:", "admin:")))
            or not projects.get(body.project_id, actor).get("disconnected"),
            "Reconnect application first",
        )
        c = dict(
            project_id=body.project_id,
            id=str(uuid.uuid4()),
            title=body.title.strip() or body.text[:180],
            owner=actor,
            assigned=actor,
            version=0,
            status="investigating",
            classification="unknown",
            messages=[[actor, body.text]],
            prds=[],
            agreements=[],
            tickets=[],
            evidence=[],
            decisions=[],
            patch_attempts=0,
            tested=False,
        )
        save(c, actor, "created")
        if defer:
            background.add_task(start_investigation, c["id"], actor, c["version"])
        else:
            advance(c, actor)
        return visible(c, actor)


@app.get("/api/cases/{cid}")
def detail(cid: str, actor=Depends(identity)):
    with store.connect() as db:
        c = store.get(db, cid, actor)
        c["events"] = [
            dict(at=t, actor=a, **json.loads(d))
            for t, a, d in db.execute(
                "SELECT at,actor,data FROM events WHERE cid=? ORDER BY id", (cid,)
            )
        ]
        for event in c["events"]:
            event.pop("note", None)
        if c["project_id"] and not actor.startswith("requester:"):
            project = projects.get(c["project_id"], actor)
            c.update(repository=project["repository"], branch=project.get("branch"))
        return visible(c, actor)


@app.post("/api/knowledge")
def knowledge(body: Input, actor=Depends(identity)):
    require(actor.split(":")[0] in ("admin", "stakeholder"), "Permission denied", 403)
    require(body.text.strip(), "Document required", 422)
    import time

    projects.get(body.project_id, actor)
    with store.connect(True) as db:
        management.record(db, body.project_id, actor, "Added knowledge document")
        return {
            "id": db.execute(
                "INSERT INTO project_docs(pid,actor,at,body) VALUES(?,?,?,?)",
                (body.project_id, actor, time.time(), body.text),
            ).lastrowid
        }


@app.post("/api/cases/{cid}/{action}")
def change(cid: str, action: str, body: Input, actor=Depends(identity)):
    with lock:
        with store.connect() as db:
            c = store.get(db, cid, actor)
        require(c["version"] == body.version, "Refresh case first")
        role = actor.split(":")[0]
        owner = actor == c["owner"]
        status = c["status"]
        require(
            not c["project_id"]
            or not projects.get(c["project_id"], actor).get("disconnected"),
            "Reconnect this project before making changes",
        )
        require(status != "closed" or action == "reopen", "Reopen closed request first")
        if c.get("unresolved_conflict"):
            require(
                action in ("resolve", "reply"), "Resolve the requirement conflict first"
            )
        if action == "assign":
            require(role == "admin", "Administrator required", 403)
            with store.connect() as db:
                member = db.execute(
                    "SELECT 1 FROM memberships WHERE pid=? AND actor=?",
                    (c["project_id"], body.assigned),
                ).fetchone()
            require(member, "Choose a project member", 422)
            c["assigned"] = body.assigned
            c["messages"].append([actor, "Assigned to " + body.assigned])
            save(c, actor, action)
            return visible(c, actor)
        if action in ("reject", "revise", "escalate", "accept"):
            engineering = role in ("admin", "engineer")
            product = role in ("admin", "stakeholder")
            require(
                (
                    engineering
                    and (status in ("review", "pr approval") or action == "escalate")
                )
                or (
                    product and status == "approval" and action in ("reject", "revise")
                ),
                "Reviewer required",
                403,
            )
            if action == "accept":
                require(
                    status == "review"
                    and c["tested"]
                    and c.get("tested_hash") == tools.fingerprint(cid),
                    "Tested patch required",
                )
                c["status"] = "pr approval"
            else:
                require(body.text.strip(), "Enter reviewer feedback", 422)
                c["status"] = {
                    "reject": "rejected",
                    "revise": "changes requested",
                    "escalate": "escalated",
                }[action]
                c["tested"] = False
            c["messages"].append([actor, action + ": " + body.text])
            save(c, actor, action)
            return visible(c, actor)
        if action == "approve":
            require(c.get("approved") != len(c["prds"]), "Already approved")
            require(
                role in ("stakeholder", "admin") and status == "approval" and c["prds"],
                "Approval unavailable",
                403,
            )
            c["approved"] = len(c["prds"])
            c["agreements"].append(
                {
                    "approved_version": c["approved"],
                    "actor": actor,
                    "content": c["prds"][-1]["content"],
                }
            )
        elif action == "resolve":
            require(
                role in ("stakeholder", "admin")
                and status == "conflict"
                and body.text.strip(),
                "Stakeholder decision required",
                403,
            )
            c["agreements"].append({"actor": actor, "decision": body.text})
            c["approved"] = None
            c["unresolved_conflict"] = False
        elif action == "ticket":
            require(role in ("engineer", "admin"), "Engineer required", 403)
            require(
                body.ticket_status in ("ready", "in_progress", "blocked", "done"),
                "Invalid ticket status",
                422,
            )
            ticket = next((t for t in c["tickets"] if t["id"] == body.ticket_id), None)
            require(
                ticket is not None and ticket["version"] == c.get("approved"),
                "Ticket not found",
                404,
            )
            require(body.text.strip(), "Provide progress evidence", 422)
            require(
                ticket["status"] != body.ticket_status, "Ticket already in this status"
            )
            ticket.update(
                status=body.ticket_status,
                update=body.text,
                owner=actor,
                blocker=body.text if body.ticket_status == "blocked" else None,
            )
            c["messages"].append(
                [actor, f"Ticket {body.ticket_id} {body.ticket_status}: {body.text}"]
            )
            save(c, actor, "ticket")
            return visible(c, actor)
        elif action == "deliver":
            require(
                status in ("delivery", "escalated", "blocked")
                and not c.get("unresolved_conflict"),
                "Delivery unavailable",
            )
            require(
                not c["prds"] or c.get("approved") == len(c["prds"]),
                "Approve the current PRD first",
            )
            require(
                role in ("engineer", "admin") and body.text.strip(),
                "Delivery evidence required",
                403,
            )
            require(
                not any(
                    t.get("version") == c.get("approved") and t["status"] == "blocked"
                    for t in c["tickets"]
                ),
                "Resolve blocked tickets before delivery",
            )
            c["delivery"] = body.text
            for t in c["tickets"]:
                if t["version"] == c.get("approved"):
                    t["status"] = "done"
        elif action == "confirm":
            require(
                owner
                and body.text.strip()
                and status == "verification"
                and c.get("delivery"),
                "Requester verification required",
                403,
            )
            c["status"] = "closed"
            c["messages"].append([actor, "Confirmed resolution: " + body.text])
            save(c, actor, action)
            return visible(c, actor)
        elif action == "reopen":
            require(
                owner and status in ("verification", "closed") and body.text.strip(),
                "Requester feedback required",
                403,
            )
            c["delivery"] = None
            c["status"] = "open"
            c["patch_attempts"] = 0
            c["tested"] = False
        elif action == "pr":
            require(
                role in ("engineer", "admin")
                and status == "pr approval"
                and c["tested"],
                "Tested patch and engineer review required",
                403,
            )
            require(
                c.get("tested_hash") == tools.fingerprint(cid),
                "Patch changed since testing",
            )
            config = projects.get(c["project_id"], actor, True)
            require(config.get("github_token"), "Configure a GitHub token first", 422)
            try:
                result = tools.submit_pr(cid, config)
            except Exception:
                c["messages"].append(
                    [
                        "system",
                        "Pull request submission failed. Check credentials and branch state.",
                    ]
                )
                save(c, actor, "PR submission failed")
                raise HTTPException(
                    502, "GitHub submission failed. Check the branch before retrying."
                )
            c["pull_request"] = result
            c["evidence"].append({"tool": "pull_request", "result": result})
            c["status"] = "delivery"
            c["messages"].append([actor, "Pull request submitted for review"])
            save(c, actor, action)
            return visible(c, actor)
        elif action == "reply":
            require(body.text.strip(), "Message required", 422)
            if c["prds"] and status in ("approval", "changes requested", "rejected"):
                c["approved"] = None
        elif action == "run":
            require(
                status not in ("approval", "conflict", "pr approval", "review")
                or (status == "approval" and not c["prds"]),
                "Resolve pending human decision first",
            )
        else:
            raise HTTPException(404, "Unknown action")
        if not c.get("unresolved_conflict"):
            c["status"] = "investigating"
        if action != "run" or body.text.strip():
            c["messages"].append(
                [
                    actor,
                    body.text
                    if action in ("reply", "run")
                    else action + ": " + body.text,
                ]
            )
        save(c, actor, action)
        advance(c, actor)
        return visible(c, actor)


@app.get("/api/projects")
def list_projects(actor=Depends(identity)):
    return projects.listing(actor)


@app.post("/api/projects")
def create_project(body: projects.ProjectInput, actor=Depends(identity)):
    return projects.create(body, actor)


@app.post("/api/projects/{pid}/grant")
def grant_project(pid: str, body: Input, actor=Depends(identity)):
    projects.grant(pid, actor, body.text)
    with store.connect(True) as db:
        management.record(db, pid, actor, "Granted access " + body.text)
    return {}


def monitor():
    with store.connect() as db:
        cases = store.listing(db)
    for c in cases:
        if c["status"] == "closed" or not c.get("pull_request"):
            continue
        try:
            config = projects.get(c["project_id"], c["owner"], True)
            status = tools.pr_status(config, c["pull_request"]["number"])
            if status != c.get("pr_status"):
                c["pr_status"] = status
                c["messages"].append(
                    ["system", "Pull request update: " + json.dumps(status)]
                )
                save(c, "system", "PR status")
        except Exception:
            # Keep monitoring other requests; do not claim a successful check.
            continue


DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"


@app.get("/{path:path}", include_in_schema=False)
def frontend(path: str):
    if path.startswith("api/"):
        raise HTTPException(404, "Unknown API route")
    file = (DIST / path).resolve()
    if file.is_relative_to(DIST) and file.is_file():
        return FileResponse(file)
    if not (DIST / "index.html").exists():
        raise HTTPException(503, "Run npm run build in frontend")
    return FileResponse(DIST / "index.html")
