import hashlib
import os
import re
import secrets
import time
from typing import Literal

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from .store import connect

router = APIRouter(prefix="/api")
LIFETIME = 43200


def init():
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            email TEXT PRIMARY KEY, actor TEXT UNIQUE, salt BLOB, digest BLOB, active INTEGER);
        CREATE TABLE IF NOT EXISTS sessions(
            id TEXT PRIMARY KEY, actor TEXT, expires REAL);
        """)


class Login(BaseModel):
    email: str
    password: str


class Signin(Login):
    portal: Literal["admin", "user"] | None = None


class Signup(Login):
    role: Literal["requester"] = "requester"


def digest(password, salt):
    return hashlib.scrypt(
        password.encode(), salt=salt, n=2**15, r=8, p=3, maxmem=67108864
    )


def fingerprint(value):
    return hashlib.sha256(value.encode()).hexdigest()


def identity(session: str = Cookie(default="")):
    with connect() as db:
        row = db.execute(
            "SELECT actor FROM sessions WHERE id=? AND expires>?",
            (fingerprint(session), time.time()),
        ).fetchone()
    if not row:
        raise HTTPException(401, "Please sign in again.")
    return row[0]


def start(response, actor):
    session = secrets.token_urlsafe(32)
    with connect(True) as db:
        db.execute("DELETE FROM sessions WHERE expires<=?", (time.time(),))
        db.execute(
            "INSERT INTO sessions VALUES(?,?,?)",
            (fingerprint(session), actor, time.time() + LIFETIME),
        )
    response.set_cookie(
        "session",
        session,
        max_age=LIFETIME,
        httponly=True,
        secure=os.getenv("COOKIE_SECURE") == "1",
        samesite="strict",
    )
    return {"actor": actor}


@router.post("/signup")
def signup(body: Signup, response: Response):
    return register(body, response, "requester")


@router.post("/signup-admin")
def signup_admin(body: Login, response: Response, request: Request):
    from urllib.parse import urlsplit

    local_hosts = {"localhost", "127.0.0.1", "::1"}
    origin = request.headers.get("origin")
    immediate = (
        os.getenv("LOCAL_ADMIN_SIGNUP") == "1"
        and os.getenv("COOKIE_SECURE") != "1"
        and request.client is not None
        and request.client.host in local_hosts
        and request.url.hostname in local_hosts
        and (not origin or urlsplit(origin).hostname in local_hosts)
    )
    return register(body, response, "admin", immediate=immediate)


def register(
    body: Login,
    response: Response,
    role: Literal["requester", "admin"],
    *,
    immediate: bool = False,
):
    email = body.email.strip().lower()
    if len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(422, "Enter a valid email address.")
    if not 10 <= len(body.password) <= 128:
        raise HTTPException(422, "Use 10 to 128 characters for your password.")
    salt = secrets.token_bytes(16)
    hashed = digest(body.password, salt)
    actor = role + ":" + secrets.token_hex(6)
    active = role == "requester" or immediate
    with connect(True) as db:
        if db.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            raise HTTPException(409, "Email already registered. Sign in instead.")
        db.execute(
            "INSERT INTO users VALUES(?,?,?,?,?)", (email, actor, salt, hashed, active)
        )
    if not active:
        return {"pending": True}
    return start(response, actor)


@router.post("/signin")
def signin(body: Signin, response: Response):
    with connect() as db:
        row = db.execute(
            "SELECT actor,salt,digest,active FROM users WHERE email=?",
            (body.email.strip().lower(),),
        ).fetchone()
    hashed = digest(body.password[:129], row[1] if row else bytes(16))
    if not row or not secrets.compare_digest(hashed, row[2]):
        raise HTTPException(401, "Email or password is incorrect.")
    if not row[3]:
        raise HTTPException(403, "This role is awaiting administrator approval.")
    if body.portal == "admin" and not row[0].startswith("admin:"):
        raise HTTPException(
            403, "This account has no admin access. Choose User to sign in."
        )
    if body.portal == "user" and row[0].startswith("admin:"):
        raise HTTPException(403, "Choose Admin to sign in with this account.")
    return start(response, row[0])


@router.post("/signout")
def signout(response: Response, session: str = Cookie(default="")):
    with connect(True) as db:
        db.execute("DELETE FROM sessions WHERE id=?", (fingerprint(session),))
    response.delete_cookie("session")
    return {}


@router.get("/account")
def account(actor=Depends(identity)):
    with connect() as db:
        email = db.execute(
            "SELECT email FROM users WHERE actor=?", (actor,)
        ).fetchone()[0]
        pending = (
            db.execute("SELECT actor,email FROM users WHERE active=0").fetchall()
            if actor.startswith("admin:")
            else []
        )
    return dict(actor=actor, email=email, pending=pending)


@router.post("/approve-user/{target}")
def approve_user(target: str, actor=Depends(identity)):
    if not actor.startswith("admin:"):
        raise HTTPException(403, "Administrator required.")
    with connect(True) as db:
        if not db.execute(
            "UPDATE users SET active=1 WHERE actor=? AND active=0", (target,)
        ).rowcount:
            raise HTTPException(409, "No pending registration for this account.")
    return {}


if __name__ == "__main__":
    import sys
    from dotenv import load_dotenv

    load_dotenv()
    init()
    from getpass import getpass

    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m backend.accounts admin@example.com")
    email = sys.argv[1].strip().lower()
    with connect(True) as db:
        if db.execute(
            "UPDATE users SET active=1 WHERE email=? AND actor LIKE 'admin:%' AND active=0",
            (email,),
        ).rowcount:
            db.commit()
            sys.exit(0)
        if db.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            raise SystemExit(
                "Use an unused administrator email. Existing roles are preserved."
            )
        password = getpass("New admin password (10–128 characters): ")
        if (
            not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email)
            or not 10 <= len(password) <= 128
            or password != getpass("Confirm password: ")
        ):
            raise SystemExit("Invalid email, password length or password confirmation.")
        salt = secrets.token_bytes(16)
        db.execute(
            "INSERT INTO users VALUES(?,?,?,?,1)",
            (email, "admin:" + secrets.token_hex(6), salt, digest(password, salt)),
        )
