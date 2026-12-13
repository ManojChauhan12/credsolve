import json
import os
import sqlite3
import time
from contextlib import contextmanager
from fastapi import HTTPException


@contextmanager
def connect(write=False):
    db = sqlite3.connect(os.getenv("DB_PATH", "resolve.db"), timeout=10)
    try:
        with db:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
    finally:
        db.close()


def init():
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS cases(id text primary key, data text, due real);
        CREATE TABLE IF NOT EXISTS events(id integer primary key, cid text, at real, actor text, data text);
        CREATE TABLE IF NOT EXISTS bundles(cid text, version integer, content blob, primary key(cid,version));
        CREATE TABLE IF NOT EXISTS docs(id integer primary key, actor text, at real, body text);
        """)


def listing(db):
    return [
        json.loads(x[0])
        for x in db.execute("SELECT data FROM cases ORDER BY rowid DESC")
    ]


def can_view_general(case, actor):
    return actor == case["owner"] or actor.startswith("admin:")


def get(db, cid, actor):
    row = db.execute("SELECT data FROM cases WHERE id=?", (cid,)).fetchone()
    case = json.loads(row[0]) if row else None
    if case and case.get("project_id") == "":
        if actor != "system" and not can_view_general(case, actor):
            raise HTTPException(404, "Unknown case")
        return case
    if (
        not case
        or (
            actor != "system"
            and not db.execute(
                "SELECT 1 FROM memberships WHERE pid=? AND actor=?",
                (case.get("project_id"), actor),
            ).fetchone()
        )
        or (
            actor.startswith("requester")
            and actor not in (case["owner"], case.get("assigned"))
        )
    ):
        raise HTTPException(404, "Unknown case")
    return case


def save(db, case, actor, action):
    case["version"] += 1
    now = time.time()
    case["updated"] = now
    if case["version"] == 1:
        case["created"] = now
    stamps = case.setdefault("timestamps", [None] * max(0, len(case["messages"]) - 1))
    stamps.extend([now] * (len(case["messages"]) - len(stamps)))
    due = (
        None
        if case["status"] == "closed"
        else now + float(os.getenv("REMIND_SECONDS", "86400"))
    )
    case["due"] = due
    db.execute(
        "INSERT INTO cases VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data,due=excluded.due",
        (case["id"], json.dumps(case), due),
    )
    db.execute(
        "INSERT INTO events(cid,at,actor,data) VALUES(?,?,?,?)",
        (
            case["id"],
            now,
            actor,
            json.dumps(
                dict(
                    action=action,
                    status=case["status"],
                    version=case["version"],
                    classification=case["classification"],
                    note=case["messages"][-1],
                    step=case.get("step") if action == "agent step" else None,
                )
            ),
        ),
    )


def remind():
    with connect(True) as db:
        for (cid,) in db.execute(
            "SELECT id FROM cases WHERE due<=?", (time.time(),)
        ).fetchall():
            case = get(db, cid, "system")
            case["messages"].append(
                [
                    "system",
                    f"Reminder for {case['assigned']} · {case['status']} — please provide an update.",
                ]
            )
            save(db, case, "system", "follow-up")
