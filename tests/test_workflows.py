"""API workflows in disposable SQLite databases with explicit model boundaries."""

import secrets
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from backend import accounts, agent, store, tools
from backend.main import app

user = {"email": "user@example.test", "password": "long-test-password"}
admin = {**user, "email": "admin@example.test"}


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("INTEGRATION_ROOT", str(tmp_path))
    monkeypatch.setenv("INTEGRATION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("COOKIE_SECURE", "0")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with TestClient(app) as client:
        salt = secrets.token_bytes(16)
        with store.connect(True) as db:
            db.execute(
                "INSERT INTO users VALUES(?,?,?,?,1)",
                (
                    admin["email"],
                    "admin:test",
                    salt,
                    accounts.digest(admin["password"], salt),
                ),
            )
        assert client.get("/api/cases").status_code == 401
        assert (
            client.post("/api/signup", json={**user, "role": "admin"}).status_code
            == 422
        )
        assert client.post("/api/signup", json=user).status_code == 200
        assert (
            client.post("/api/projects", json={"name": "Disallowed"}).status_code == 403
        )
        client.post("/api/signin", json=admin)
        yield client


def project(client):
    pid = client.post(
        "/api/projects", json={"name": "Sandbox", "github_token": "private-value"}
    ).json()["id"]
    url = "/api/projects/" + pid
    client.post(url + "/grant", json={"text": user["email"]})
    return pid, url


def test_project_lifecycle(client, tmp_path):
    pid, url = project(client)
    assert "private-value" not in client.get(url).text
    assert client.get(url).json()["has_token"]
    (tmp_path / "events.log").write_text("test")
    assert (
        client.put(
            url,
            json={"name": "Updated", "log_path": "events.log", "documentation": "v1"},
        ).status_code
        == 200
    )
    assert client.post(url + "/validate").json() == {"log_path": "Connected"}
    doc = client.get(url + "/documents").json()[0]
    assert client.post(url + "/documents/" + str(doc["id"])).status_code == 200
    assert not client.get(url + "/documents").json()[0]["active"]
    assert client.post(url + "/evaluations").status_code == 503
    assert client.get(url + "/evaluations").json() == []
    assert client.get(url + "/audit").json()
    review = client.post(url + "/disconnect").json()["id"]
    assert client.get(url).json()["has_token"]
    decision = url + "/reviews/" + str(review)
    assert client.post(decision, json={"decision": "approve"}).status_code == 200
    assert client.post(decision, json={"decision": "approve"}).status_code == 409
    assert not client.get(url).json()["has_token"]
    assert (
        client.post(
            "/api/cases", json={"project_id": pid, "text": "Report"}
        ).status_code
        == 409
    )
    review = client.post(url + "/disconnect?delete=true").json()["id"]
    client.post(url + "/reviews/" + str(review), json={"decision": "approve"})
    assert client.get("/api/projects").json() == []


def test_access_failure_and_isolation(client):
    pid, url = project(client)
    private = client.post("/api/projects", json={"name": "Other"}).json()["id"]
    client.post("/api/signin", json=user)
    assert client.get("/api/cases").json()["cases"] == []
    for suffix in ["", "/members", "/audit", "/documents", "/evaluations"]:
        assert client.get(url + suffix).status_code == 403
    assert (
        client.post(
            "/api/cases", json={"project_id": private, "text": "Test"}
        ).status_code
        == 404
    )
    c = client.post(
        "/api/cases?defer=true", json={"project_id": pid, "text": "Test"}
    ).json()
    result = client.get("/api/cases/" + c["id"]).json()
    assert (
        result["status"] == "blocked"
        and result["events"][-1]["step"]["state"] == "Failed"
    )
    client.post("/api/signout")
    assert client.get("/api/account").status_code == 401


def test_product_approval_delivery_and_reopen(client, monkeypatch):
    pid, url = project(client)

    def choose(action, **fields):
        d = agent.Decision(
            classification="feature",
            reason="Test decision",
            action=action,
            message="Test response",
            **fields,
        )
        monkeypatch.setattr(agent, "decide", lambda context: (d, {}))

    choose(
        "prd",
        prd=dict.fromkeys(
            "problem users requirements acceptance metrics alternatives dependencies risks open_questions".split(),
            "Test",
        ),
    )
    client.post("/api/signin", json=user)
    c = client.post("/api/cases", json={"text": "New report", "project_id": pid}).json()
    route = "/api/cases/" + c["id"] + "/"

    def act(name, **kwargs):
        return client.post(
            route + name,
            json={"text": "Review evidence", "version": c["version"], **kwargs},
        )

    assert act("approve").status_code == 403
    client.post("/api/signin", json=admin)
    choose(
        "tickets",
        tickets=[
            dict(title="Report", details="Connect report", acceptance="Data matches")
        ],
    )
    response = act("approve")
    assert act("approve").status_code == 409
    c = response.json()
    assert len(c["tickets"]) == 1 and c["status"] == "delivery"
    c = act("ticket", ticket_id=1, ticket_status="in_progress").json()
    choose("verify")
    c = act("deliver").json()
    assert c["status"] == "verification" and act("confirm").status_code == 403
    client.post("/api/signin", json=user)
    c = act("confirm").json()
    assert c["status"] == "closed"
    choose("ask")
    assert act("reopen").json()["status"] == "needs context"


def test_patch_gate_and_conflict(client, monkeypatch):
    pid, _ = project(client)
    c = client.post("/api/cases", json={"text": "Issue", "project_id": pid}).json()
    route = "/api/cases/" + c["id"] + "/"
    c.update(status="review", tested=True, tested_hash="original")
    with store.connect(True) as db:
        store.save(db, c, "admin:test", "test fixture")
    monkeypatch.setattr(tools, "fingerprint", lambda cid: "original")
    assert client.post(route + "pr", json={"version": c["version"]}).status_code == 403
    c = client.post(route + "accept", json={"version": c["version"]}).json()
    assert c["status"] == "pr approval"
    monkeypatch.setattr(tools, "fingerprint", lambda cid: "changed")
    assert client.post(route + "pr", json={"version": c["version"]}).status_code == 409
    c.update(status="conflict", unresolved_conflict=True)
    with store.connect(True) as db:
        store.save(db, c, "admin:test", "test fixture")
    assert (
        client.post(
            route + "deliver", json={"version": c["version"], "text": "Deliver"}
        ).status_code
        == 409
    )


def test_evaluation_isolation(client, monkeypatch):
    from evaluations import run

    pid, url = project(client)
    monkeypatch.setenv("OPENROUTER_API_KEY", "offline-test")

    def unavailable(context):
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr(run, "decide", unavailable)
    report = client.post(url + "/evaluations").json()
    assert report["measured"] == 0 and report["classification_accuracy"] is None
    assert len(client.get(url + "/evaluations").json()[0]["results"]) == 5
    assert client.get("/api/cases").json()["cases"] == []


def test_repeated_failure_escalates(monkeypatch):
    from backend.agent import Decision

    actions = iter(["patch", "test"] * 3)

    def model(context):
        return Decision(
            classification="bug",
            action="tool",
            message="test",
            reason="repair",
            tool=next(actions),
        ), {}

    monkeypatch.setattr(agent, "decide", model)
    monkeypatch.setattr(
        tools,
        "execute",
        lambda cid, tool, args, config: {"exit_code": int(tool == "test")},
    )
    case = dict(
        id="a",
        messages=[],
        decisions=[],
        evidence=[],
        prds=[],
        agreements=[],
        tickets=[],
        patch_attempts=0,
        tested=False,
    )
    agent.run(case, [], [], "admin:test", lambda: None)
    assert case["status"] == "escalated" and not case["tested"]
    assert len(case["evidence"]) == 6 and "pull_request" not in case


def test_assignment_and_revocation(client):
    pid, url = project(client)
    c = client.post("/api/cases", json={"text": "Assignment", "project_id": pid}).json()
    path = "/api/cases/" + c["id"]
    member = next(
        m["actor"]
        for m in client.get(url + "/members").json()
        if m["email"] == user["email"]
    )
    client.post("/api/signin", json=user)
    assert client.get(path).status_code == 404
    client.post("/api/signin", json=admin)
    assert (
        client.post(
            path + "/assign", json={"version": c["version"], "assigned": member}
        ).status_code
        == 200
    )
    client.post("/api/signin", json=user)
    assert client.get(path).status_code == 200
    client.post("/api/signin", json=admin)
    assert client.delete(url + "/members/" + member).status_code == 200
    client.post("/api/signin", json=user)
    assert client.get(path).status_code == 404


def test_collection_example():
    from sandbox.collections_report import investigate

    report = investigate()
    assert report["dashboard"] == 3100
    assert report["expected"] == 2000
    assert report["settled_only"] == 2800
    assert not report["test_passed"]


def test_login_portals(client):
    client.post("/api/signout")
    for credentials, portal in [(user, "admin"), (admin, "user")]:
        assert (
            client.post(
                "/api/signin", json={**credentials, "portal": portal}
            ).status_code
            == 403
        )
        assert client.get("/api/account").status_code == 401
    for credentials, portal in [(user, "user"), (admin, "admin")]:
        assert (
            client.post(
                "/api/signin", json={**credentials, "portal": portal}
            ).status_code
            == 200
        )
        client.post("/api/signout")


def test_admin_registration_requires_approval(client, monkeypatch):
    monkeypatch.setenv("LOCAL_ADMIN_SIGNUP", "0")
    applicant = {**user, "email": "reviewer@example.test"}
    client.post("/api/signout")
    assert client.post("/api/signup-admin", json=applicant).json() == {"pending": True}
    assert client.get("/api/account").status_code == 401
    assert client.post("/api/signin", json=applicant).status_code == 403
    client.post("/api/signin", json=admin)
    actor, email = client.get("/api/account").json()["pending"][0]
    assert email == applicant["email"] and actor.startswith("admin:")
    path = "/api/approve-user/" + actor
    client.post("/api/signin", json=user)
    assert client.post(path).status_code == 403
    client.post("/api/signin", json=admin)
    assert client.post(path).status_code == 200
    assert client.post(path).status_code == 409
    client.post("/api/signout")
    assert (
        client.post("/api/signin", json={**applicant, "portal": "admin"}).json()[
            "actor"
        ]
        == actor
    )
    assert client.get("/api/projects").json() == []


def test_local_admin_immediate_session(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCAL_ADMIN_SIGNUP", "1")
    monkeypatch.setenv("COOKIE_SECURE", "0")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "local.db"))
    with TestClient(
        app, base_url="http://localhost", client=("127.0.0.1", 51000)
    ) as browser:
        result = browser.post("/api/signup-admin", json=admin)
        assert result.json()["actor"].startswith("admin:")
        assert browser.get("/api/account").json()["pending"] == []
        assert browser.post("/api/projects", json={"name": "Local"}).status_code == 200
        browser.post("/api/signout")
        assert browser.post(
            "/api/signup-admin", json=user, headers={"Origin": "https://example.org"}
        ).json() == {"pending": True}
        assert browser.get("/api/account").status_code == 401


def test_personal_investigation_without_projects(client, monkeypatch):
    contexts = []

    def decide(context):
        contexts.append(context)
        return agent.Decision(
            classification="bug",
            reason="Duplicate payments",
            action="ask",
            message="Which payments?",
        ), {}

    monkeypatch.setattr(agent, "decide", decide)
    client.post("/api/signin", json=user)
    assert client.get("/api/projects").json() == []
    case = client.post(
        "/api/cases?defer=true", json={"text": "Payment counted twice"}
    ).json()
    path = "/api/cases/" + case["id"]
    current = client.get(path).json()
    assert current["status"] == "needs context" and current["project_id"] == ""
    assert client.get("/api/cases").json()["cases"][0]["id"] == case["id"]
    assert (
        client.post(
            path + "/reply", json={"text": "Retry", "version": current["version"]}
        ).status_code
        == 200
    )
    assert (
        len(contexts) == 2 and not contexts[0]["tools"] and not contexts[0]["documents"]
    )
    client.post("/api/signup", json={**user, "email": "another@example.test"})
    assert client.get(path).status_code == 404
    assert client.get("/api/cases").json()["cases"] == []
    client.post("/api/cases", json={"text": "Different problem"})
    assert contexts[-1]["history"] == []
    client.post("/api/signin", json=admin)
    assert client.get(path).status_code == 200
    assert len(client.get("/api/cases").json()["cases"]) == 2
    latest = client.get(path).json()
    result = client.post(
        path + "/reply",
        json={"version": latest["version"], "text": "Check the retry count"},
    )
    assert result.status_code == 200
    assert contexts[-1]["history"] == [] and not contexts[-1]["tools"]
    client.post("/api/signin", json=user)
    assert len(client.get("/api/cases").json()["cases"]) == 1
    assert client.get(path).json()["messages"][-2][1] == "Check the retry count"
