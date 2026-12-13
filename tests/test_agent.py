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


def test_json_mode_instructions_and_safe_http_error(monkeypatch):
    import httpx

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    captured = {}

    def reject(url, **kwargs):
        captured.update(kwargs["json"])
        return httpx.Response(
            400, request=httpx.Request("POST", url), text="private provider payload"
        )

    monkeypatch.setattr(agent.httpx, "post", reject)
    c = case()
    agent.run(c, [], [], "requester:a", lambda: None)
    assert captured["response_format"]["type"] == "json_object"
    assert "JSON" in captured["messages"][0]["content"]
    assert "HTTP 400" in c["messages"][-1][1]
    assert "private provider payload" not in str(c)


def test_business_user_guidance_only_without_tools(monkeypatch):
    import httpx

    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    prompts = []

    def capture(url, **kwargs):
        prompts.append(kwargs["json"]["messages"][0]["content"])
        decision = agent.Decision(
            classification="bug",
            reason="Example",
            action="report",
            message="Evidence reviewed",
        )
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": decision.model_dump_json()}}]},
        )

    monkeypatch.setattr(agent.httpx, "post", capture)
    c = case()
    agent.run(c, [], [], "requester:a", lambda: None)
    assert c["status"] == "open" and c["messages"][-1] == ["AI", "Evidence reviewed"]
    agent.decide({"tools": tools.TOOLS})
    assert agent.NO_TOOLS in prompts[0] and agent.NO_TOOLS not in prompts[1]


def test_retry_uses_latest_human_evidence_without_changing_history():
    messages = [
        ["requester:a", "reply: Three entries"],
        ["AI", "Old question"],
        ["requester:a", "run: "],
    ]
    context = {
        "tools": {},
        "case": {"messages": messages, "decisions": [{"reason": "obsolete"}]},
    }
    prompt = agent.model_input(context)
    assert prompt.endswith('"Three entries"')
    assert "run:" not in prompt and "obsolete" not in prompt
    assert len(messages) == 3 and context["case"]["decisions"]
