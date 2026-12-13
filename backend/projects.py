"""Project-scoped integration settings; secrets never returned to the browser."""

import os, json, re, uuid
from pathlib import Path
from cryptography.fernet import Fernet
from fastapi import HTTPException
from pydantic import BaseModel, Field
from .store import connect


class ProjectInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    organization: str = ""
    description: str = ""
    branch: str = ""
    documentation: str = ""
    api_urls: list[str] = Field(default_factory=list, max_length=10)
    clear_token: bool = False
    repository: str = ""
    github_token: str = ""
    api_url: str = ""
    log_path: str = ""
    database_path: str = ""
    test_image: str = "python:3.12-slim"
    test_command: str = "python -m unittest discover"


def init():
    with connect() as db:
        db.executescript("""CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, name TEXT, config TEXT, secret TEXT);
        CREATE TABLE IF NOT EXISTS integration_reviews(id INTEGER PRIMARY KEY AUTOINCREMENT,pid TEXT UNIQUE,at REAL,actor TEXT,operation TEXT);
        CREATE TABLE IF NOT EXISTS management(pid TEXT,at REAL,actor TEXT,action TEXT);
        CREATE TABLE IF NOT EXISTS evaluations(pid TEXT,at REAL,report TEXT);
        CREATE TABLE IF NOT EXISTS memberships(pid TEXT, actor TEXT, PRIMARY KEY(pid,actor));
        CREATE TABLE IF NOT EXISTS project_docs(id INTEGER PRIMARY KEY,pid TEXT,actor TEXT,at REAL,body TEXT,active INTEGER DEFAULT 1);""")


def cipher():
    key = os.getenv("INTEGRATION_KEY")
    if not key:
        raise HTTPException(422, "Set INTEGRATION_KEY before storing credentials")
    return Fernet(key.encode())


def create(body, actor, pid=None):
    if not actor.startswith("admin:"):
        raise HTTPException(403, "Administrator required")
    if body.repository and not re.fullmatch(
        r"https://github\.com/[\w.-]+/[\w.-]+", body.repository
    ):
        raise HTTPException(422, "Use a GitHub HTTPS repository URL")
    if not body.name.strip():
        raise HTTPException(422, "Enter an application name")
    if body.branch and (
        not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_./-]*", body.branch)
        or ".." in body.branch
    ):
        raise HTTPException(422, "Invalid branch")
    if body.repository and any(x in (".", "..") for x in body.repository.split("/")):
        raise HTTPException(422, "Invalid repository")
    old = None
    if pid:
        old = get(pid, actor)
    # Local paths are restricted to an operator-managed directory.
    root = Path(os.getenv("INTEGRATION_ROOT", "integrations")).resolve()
    for name in ("log_path", "database_path"):
        value = getattr(body, name)
        if value and not (root / value).resolve().is_relative_to(root):
            raise HTTPException(422, "Path outside integration root")
        if value:
            setattr(body, name, str((root / value).resolve().relative_to(root)))
    # Explicit endpoint allowlist protects against SSRF; no model-selected URLs.
    from urllib.parse import urlsplit

    urls = list(dict.fromkeys(([body.api_url] if body.api_url else []) + body.api_urls))
    for url in urls:
        if (
            url not in os.getenv("ALLOWED_API_URLS", "").split(",")
            or urlsplit(url).scheme not in ("http", "https")
            or urlsplit(url).username
            or urlsplit(url).query
        ):
            raise HTTPException(
                422,
                "Use an operator-approved API URL without credentials or query parameters",
            )
    body.api_urls = urls
    body.api_url = urls[0] if urls else ""
    pid = pid or str(uuid.uuid4())
    config = body.model_dump(
        exclude={"github_token", "name", "documentation", "clear_token"}
    )
    secret = (
        cipher().encrypt(body.github_token.encode()).decode()
        if body.github_token
        else ""
    )
    import time

    with connect(True) as db:
        if old:
            db.execute("DELETE FROM integration_reviews WHERE pid=?", (pid,))
            if (
                old["repository"] != body.repository
                or old.get("branch", "") != body.branch
            ):
                from .store import listing as cases

                if any(c.get("project_id") == pid for c in cases(db)):
                    raise HTTPException(
                        409,
                        "Create a new project to change repository or branch after requests exist",
                    )
            elif not secret and not body.clear_token:
                secret = db.execute(
                    "SELECT secret FROM projects WHERE id=?", (pid,)
                ).fetchone()[0]
            db.execute(
                "UPDATE projects SET name=?,config=?,secret=? WHERE id=?",
                (body.name, json.dumps(config), secret, pid),
            )
        else:
            db.execute(
                "INSERT INTO projects VALUES(?,?,?,?)",
                (pid, body.name, json.dumps(config), secret),
            )
            db.execute("INSERT INTO memberships VALUES(?,?)", (pid, actor))
        if body.documentation.strip():
            db.execute(
                "INSERT INTO project_docs(pid,actor,at,body) VALUES(?,?,?,?)",
                (pid, actor, time.time(), body.documentation),
            )
        db.execute(
            "INSERT INTO management VALUES(?,?,?,?)",
            (
                pid,
                time.time(),
                actor,
                "Updated application" if old else "Connected application",
            ),
        )
    return {"id": pid, "name": body.name}


def get(pid, actor, internal=False):
    with connect() as db:
        row = db.execute(
            "SELECT name,config,secret FROM projects WHERE id=? AND EXISTS(SELECT 1 FROM memberships WHERE pid=? AND actor=?)",
            (pid, pid, actor),
        ).fetchone()
    if not row:
        raise HTTPException(404, "Project not available")
    result = {**json.loads(row[1]), "id": pid, "name": row[0]}
    result["has_token"] = bool(row[2])
    if result.get("deleted"):
        raise HTTPException(404, "Application removed")
    if internal and result.get("disconnected"):
        raise HTTPException(409, "Application disconnected")
    if internal:
        result["github_token"] = (
            cipher().decrypt(row[2].encode()).decode() if row[2] else ""
        )
    return result


def listing(actor):
    with connect() as db:
        return [
            {
                "id": r[0],
                "name": r[1],
                "disconnected": json.loads(r[2]).get("disconnected", False),
            }
            for r in db.execute(
                "SELECT p.id,p.name,p.config FROM projects p JOIN memberships m ON p.id=m.pid WHERE m.actor=?",
                (actor,),
            )
            if not json.loads(r[2]).get("deleted")
        ]


def grant(pid, actor, email):
    get(pid, actor)
    if not actor.startswith("admin:"):
        raise HTTPException(403, "Administrator required")
    with connect(True) as db:
        row = db.execute(
            "SELECT actor FROM users WHERE email=? AND active=1",
            (email.strip().lower(),),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Active account not found")
        db.execute("INSERT OR IGNORE INTO memberships VALUES(?,?)", (pid, row[0]))
