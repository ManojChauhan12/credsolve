import pytest
from fastapi import HTTPException
from cryptography.fernet import Fernet
from backend import store, projects, accounts


@pytest.fixture
def db(monkeypatch, tmp_path):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("INTEGRATION_KEY", Fernet.generate_key().decode())
    store.init()
    accounts.init()
    projects.init()


def test_project_isolation(db):
    a = projects.create(
        projects.ProjectInput(
            name="A", repository="https://github.com/a/repo", github_token="test-secret"
        ),
        "admin:a",
    )
    b = projects.create(
        projects.ProjectInput(name="B", repository="https://github.com/b/repo"),
        "admin:b",
    )
    assert (
        projects.get(a["id"], "admin:a")["repository"]
        != projects.get(b["id"], "admin:b")["repository"]
    )
    assert "github_token" not in projects.get(a["id"], "admin:a")
    assert projects.get(a["id"], "admin:a", True)["github_token"] == "test-secret"
    with pytest.raises(HTTPException):
        projects.get(a["id"], "admin:b")
    with store.connect() as conn:
        assert (
            "test-secret"
            not in conn.execute(
                "SELECT secret FROM projects WHERE id=?", (a["id"],)
            ).fetchone()[0]
        )


def test_unapproved_endpoint(db):
    with pytest.raises(HTTPException):
        projects.create(
            projects.ProjectInput(name="A", api_url="http://localhost:1234"), "admin:a"
        )


def test_requester_cannot_create_project(db):
    with pytest.raises(HTTPException):
        projects.create(projects.ProjectInput(name="A"), "requester:a")
