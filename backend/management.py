"""Project-scoped management operations. Only the operator controls evaluation inputs."""

import json
from typing import Literal
from pydantic import BaseModel
import time
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException
from . import accounts, projects, store, tools
from evaluations.run import evaluate

router = APIRouter(prefix="/api/projects/{pid}")


def admin(pid: str, actor=Depends(accounts.identity)):
    if not actor.startswith("admin:"):
        raise HTTPException(403, "Administrator required")
    projects.get(pid, actor)
    return actor


def record(db, pid, actor, action):
    db.execute(
        "INSERT INTO management VALUES(?,?,?,?)", (pid, time.time(), actor, action)
    )


@router.get("")
def configuration(pid: str, actor=Depends(admin)):
    return projects.get(pid, actor)


@router.put("")
def update(pid: str, body: projects.ProjectInput, actor=Depends(admin)):
    return projects.create(body, actor, pid)


@router.get("/reviews")
def pending_reviews(pid: str, actor=Depends(admin)):
    with store.connect() as db:
        return [
            dict(id=i, at=t, actor=a, operation=o)
            for i, t, a, o in db.execute(
                "SELECT id,at,actor,operation FROM integration_reviews WHERE pid=?",
                (pid,),
            )
        ]


@router.post("/disconnect")
def request_disconnect(pid: str, delete: bool = False, actor=Depends(admin)):
    operation = "delete" if delete else "disconnect"
    with store.connect(True) as db:
        row = db.execute(
            "INSERT OR IGNORE INTO integration_reviews(pid,at,actor,operation) VALUES(?,?,?,?)",
            (pid, time.time(), actor, operation),
        )
        if not row.rowcount:
            raise HTTPException(409, "An integration review is already pending")
        record(db, pid, actor, "Requested " + operation)
        return {"id": row.lastrowid}


class Review(BaseModel):
    decision: Literal["approve", "reject", "revise"]
    comment: str = ""


@router.post("/reviews/{review_id}")
def decide_review(pid: str, review_id: int, body: Review, actor=Depends(admin)):
    if body.decision != "approve" and not body.comment.strip():
        raise HTTPException(422, "Review comment required")
    with store.connect(True) as db:
        row = db.execute(
            "SELECT operation FROM integration_reviews WHERE id=? AND pid=?",
            (review_id, pid),
        ).fetchone()
        if not row:
            raise HTTPException(409, "This review is no longer pending")
        if body.decision == "approve":
            db.execute(
                "UPDATE projects SET config=json_set(config,'$.disconnected',1,'$.deleted',?),secret='' WHERE id=?",
                (int(row[0] == "delete"), pid),
            )
        db.execute("DELETE FROM integration_reviews WHERE id=?", (review_id,))
        record(db, pid, actor, f"{body.decision} {row[0]} {body.comment}")


@router.post("/validate")
def validate(pid: str, actor=Depends(admin)):
    config = projects.get(pid, actor)
    if config.get("disconnected"):
        raise HTTPException(409, "Reconnect before checking")
    checks = {}
    for key, tool in [
        ("repository", "clone"),
        ("database_path", "database"),
        ("log_path", "logs"),
        ("api_url", "api"),
    ]:
        if not config.get(key):
            continue
        try:
            if tool == "clone":
                result = tools.run(
                    [
                        "git",
                        "ls-remote",
                        "--exit-code",
                        "--",
                        config[key],
                        config.get("branch") or "HEAD",
                    ],
                    timeout=10,
                )
                if result["exit_code"]:
                    raise ValueError
            elif tool == "api":
                for i in range(len(config.get("api_urls") or [config[key]])):
                    tools.execute("", tool, {"index": i}, config)
            else:
                tools.execute(
                    "",
                    tool,
                    {"query": "SELECT name FROM sqlite_master LIMIT 1"},
                    config,
                )
            checks[key] = "Connected"
        except Exception:
            checks[key] = "Failed"
    with store.connect(True) as db:
        if projects.get(pid, actor) != config:
            raise HTTPException(409, "Configuration changed during validation")
        db.execute(
            "UPDATE projects SET config=json_set(config,'$.checks',json(?),'$.checked',?) WHERE id=?",
            (json.dumps(checks), time.time(), pid),
        )
        record(db, pid, actor, "Validated connections " + json.dumps(checks))
    return checks


@router.get("/members")
def members(pid: str, actor=Depends(admin)):
    with store.connect() as db:
        return [
            dict(actor=a, email=e)
            for a, e in db.execute(
                "SELECT u.actor,u.email FROM users u JOIN memberships m ON u.actor=m.actor WHERE m.pid=?",
                (pid,),
            )
        ]


@router.delete("/members/{target}")
def revoke(pid: str, target: str, actor=Depends(admin)):
    if target == actor:
        raise HTTPException(409, "Cannot revoke your own access")
    with store.connect(True) as db:
        db.execute("DELETE FROM memberships WHERE pid=? AND actor=?", (pid, target))
        record(db, pid, actor, "Revoked access " + target)


@router.get("/documents")
def documents(pid: str, actor=Depends(admin)):
    with store.connect() as db:
        return [
            dict(id=i, actor=a, at=t, body=b, active=bool(active))
            for i, a, t, b, active in db.execute(
                "SELECT id,actor,at,body,active FROM project_docs WHERE pid=? ORDER BY id DESC",
                (pid,),
            )
        ]


@router.post("/documents/{doc}")
def archive(pid: str, doc: int, actor=Depends(admin)):
    with store.connect(True) as db:
        if not db.execute(
            "UPDATE project_docs SET active=0 WHERE pid=? AND id=? AND active=1",
            (pid, doc),
        ).rowcount:
            raise HTTPException(404, "Active document unavailable")
        record(db, pid, actor, f"Archived document {doc}")


@router.get("/audit")
def audit(pid: str, actor=Depends(admin)):
    with store.connect() as db:
        items = [
            dict(at=t, actor=a, cid=cid, **json.loads(data))
            for t, a, cid, data in db.execute(
                "SELECT e.at,e.actor,e.cid,e.data FROM events e JOIN cases c ON c.id=e.cid WHERE json_extract(c.data,'$.project_id')=?",
                (pid,),
            )
        ]
        items.extend(
            dict(at=t, actor=a, cid="", action=s)
            for t, a, s in db.execute(
                "SELECT at,actor,action FROM management WHERE pid=?", (pid,)
            )
        )
        for item in items:
            item.pop("note", None)
        return sorted(items, key=lambda x: -x["at"])


@router.get("/evaluations")
def reports(pid: str, actor=Depends(admin)):
    with store.connect() as db:
        return [
            dict(id=i, at=t, **json.loads(data))
            for i, t, data in db.execute(
                "SELECT rowid,at,report FROM evaluations WHERE pid=? ORDER BY rowid DESC",
                (pid,),
            )
        ]


@router.post("/evaluations")
def run_suite(pid: str, actor=Depends(admin)):
    import os

    if not os.getenv("OPENROUTER_API_KEY"):
        raise HTTPException(503, "Configure OpenRouter before evaluating")
    result = evaluate(
        Path(__file__).resolve().parents[1] / "evaluations/scenarios.jsonl"
    )
    with store.connect(True) as db:
        db.execute(
            "INSERT INTO evaluations VALUES(?,?,?)",
            (pid, time.time(), json.dumps(result)),
        )
        record(db, pid, actor, "Ran isolated evaluation")
    return result
