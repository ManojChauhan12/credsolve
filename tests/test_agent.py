from backend import agent, tools


def case():
    return dict(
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


def test_model_unavailable(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    c = case()
    agent.run(c, [], [], "requester:a", lambda: None)
    assert c["status"] == "blocked"


def test_approval_gate(monkeypatch):
    d = agent.Decision(
        classification="feature", reason="test", action="tickets", message="test"
    )
    monkeypatch.setattr(agent, "decide", lambda _: (d, {}))
    c = case()
    agent.run(c, [], [], "stakeholder:a", lambda: None)
    assert c["status"] == "approval" and not c["tickets"]


def test_requester_cannot_execute_tools(monkeypatch):
    d = agent.Decision(
        classification="bug", reason="test", action="tool", message="test", tool="patch"
    )
    monkeypatch.setattr(agent, "decide", lambda _: (d, {}))
    monkeypatch.setattr(
        tools,
        "execute",
        lambda *_: (_ for _ in ()).throw(AssertionError("must not execute")),
    )
    c = case()
    agent.run(c, [], [], "requester:a", lambda: None)
    assert "Engineer" in c["evidence"][0]["result"]["error"]
