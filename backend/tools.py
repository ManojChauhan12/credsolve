import os
import re
import subprocess
from pathlib import Path

ROOT = Path(os.getenv("WORKSPACE_ROOT", "./workspaces")).resolve()


def run(args, cwd=None, timeout=30):
    result = subprocess.run(
        args,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=timeout,
        env={
            "PATH": os.environ.get("PATH", ""),
            "HOME": "/tmp",
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_CONFIG_NOSYSTEM": "1",
        },
    )
    return {
        "exit_code": result.returncode,
        "output": (result.stdout + result.stderr)[-16000:],
    }


def workspace(case_id):
    if not re.fullmatch(r"[a-f0-9-]{36}", str(case_id)):
        raise ValueError("Invalid case ID")
    return ROOT / str(case_id)


def safe_path(root, name):
    p = (root / name).resolve()
    if (
        not p.is_relative_to(root.resolve())
        or ".git" in p.relative_to(root.resolve()).parts
    ):
        raise ValueError("Path not permitted")
    return p


TOOLS = {
    "clone": "Clone administrator-configured public GitHub repository; no arguments",
    "list": "List tracked repository files; no arguments",
    "read": "Read tracked source file; path",
    "search": "Search tracked code; query",
    "history": "Read recent commit history; no arguments",
    "patch": "Replace exact text in tracked file; path, old, new",
    "diff": "Read code diff; no arguments",
    "test": "Run administrator-configured test command in restricted Docker container; no arguments",
}


def execute(case_id, name, args, config):
    root = workspace(case_id)
    if name == "clone":
        url = config.get("repository", "")
        if not re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+(?:\.git)?", url):
            raise ValueError("Configure a permitted public GitHub repository")
        ROOT.mkdir(parents=True, exist_ok=True)
        if root.exists():
            raise ValueError("Workspace already exists")
        return run(
            [
                "git",
                "-c",
                "core.hooksPath=/dev/null",
                "clone",
                "--depth",
                "50",
                "--no-recurse-submodules",
                *(["--branch", config["branch"]] if config.get("branch") else []),
                "--",
                url,
                str(root),
            ],
            timeout=120,
        )
    if not root.is_dir():
        raise ValueError("Clone repository first")
    if name == "list":
        return run(["git", "ls-files"], root)
    if name == "history":
        return run(["git", "log", "-20", "--oneline"], root)
    if name == "search":
        return run(["git", "grep", "-n", "-F", "-e", args["query"], "--"], root)
    if name == "diff":
        return run(
            ["git", "--no-pager", "diff", "--no-ext-diff", "--no-textconv"], root
        )
    if name in ("read", "patch"):
        path = safe_path(root, args["path"])
        if any(
            x in path.name.lower()
            for x in (".env", "secret", "credential", "token", "private_key")
        ):
            raise ValueError("Sensitive file blocked")
        if (
            run(
                [
                    "git",
                    "ls-files",
                    "--error-unmatch",
                    "--",
                    str(path.relative_to(root)),
                ],
                root,
            )["exit_code"]
            != 0
        ):
            raise ValueError("Only tracked files permitted")
        if path.stat().st_size > 500_000:
            raise ValueError("File too large")
        content = path.read_text()
        if name == "read":
            return {"output": content[:20000]}
        old, new = args["old"], args["new"]
        if not old or content.count(old) != 1:
            raise ValueError("Patch must match exactly once")
        path.write_text(content.replace(old, new, 1))
        return {"output": "Patch applied in isolated workspace"}
    if name == "test":
        import shlex

        command = shlex.split(config["test_command"])
        image = config["test_image"]
        if image not in os.getenv("ALLOWED_TEST_IMAGES", "python:3.12-slim").split(
            ","
        ) or image.startswith("-"):
            raise ValueError("Test image not allowlisted")
        return run(
            [
                "docker",
                "run",
                "--rm",
                "--network=none",
                "--memory=512m",
                "--cpus=1",
                "--pids-limit=128",
                "--cap-drop=ALL",
                "--security-opt=no-new-privileges",
                "--read-only",
                "--tmpfs",
                "/tmp:rw,size=128m",
                "--user",
                "65534:65534",
                "-e",
                "PYTHONDONTWRITEBYTECODE=1",
                "-v",
                f"{root}:/repo:ro",
                "-w",
                "/repo",
                image,
                *command,
            ],
            timeout=120,
        )
    raise ValueError("Unknown tool")


TOOLS.update(
    {
        "logs": "Read administrator configured local log file; no arguments",
        "api": "GET configured endpoint by zero-based index argument index (default 0)",
        "database": "Read administrator configured SQLite database using SELECT; query",
        "rollback": "Restore tracked workspace changes; no arguments",
    }
)
_repository_execute = execute


def execute(case_id, name, args, config):
    if name in ("logs", "database"):
        key = "log_path" if name == "logs" else "database_path"
        base = Path(os.getenv("INTEGRATION_ROOT", "integrations")).resolve()
        path = (base / config.get(key, "")).resolve()
        if not path.is_relative_to(base) or not path.is_file():
            raise ValueError("Integration file unavailable")
        config = {**config, key: str(path)}
    if name == "logs":
        path = Path(config["log_path"])
        with path.open("rb") as f:
            f.seek(max(0, path.stat().st_size - 16000))
            return {"output": f.read(16000).decode(errors="replace")}
    if name == "api":
        import httpx

        url = (config.get("api_urls") or [config["api_url"]])[int(args.get("index", 0))]
        if not url or url not in os.getenv("ALLOWED_API_URLS", "").split(","):
            raise ValueError("Endpoint unavailable")
        with httpx.stream("GET", url, timeout=15, follow_redirects=False) as r:
            r.raise_for_status()
            data = b""
            for chunk in r.iter_bytes():
                data += chunk
                if len(data) >= 16000:
                    break
            return {
                "status": r.status_code,
                "output": data[:16000].decode(errors="replace"),
            }
    if name == "database":
        import sqlite3
        from urllib.parse import quote

        db = sqlite3.connect(
            "file:" + quote(str(Path(config["database_path"]).resolve())) + "?mode=ro",
            uri=True,
        )
        try:
            db.set_authorizer(
                lambda action, *_: (
                    sqlite3.SQLITE_OK
                    if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ)
                    else sqlite3.SQLITE_DENY
                )
            )
            import time

            deadline = time.monotonic() + 2
            db.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
            cursor = db.execute(args["query"])
            return {
                "columns": [x[0] for x in cursor.description],
                "rows": cursor.fetchmany(100),
            }
        finally:
            db.close()
    if name == "rollback":
        return run(["git", "restore", "--worktree", "--", "."], workspace(case_id))
    return _repository_execute(case_id, name, args, config)


def submit_pr(case_id, config):
    import httpx, base64

    root = workspace(case_id)
    url = config["repository"]
    repo = url.removeprefix("https://github.com/").removesuffix(".git")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise ValueError("Invalid repository")
    token = config["github_token"]
    branch = "resolveiq/" + case_id
    with httpx.Client(
        base_url="https://api.github.com",
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
        },
        timeout=30,
    ) as client:

        def call(method, path, **kwargs):
            r = client.request(method, "/repos/" + repo + path, **kwargs)
            r.raise_for_status()
            return r.json()

        base = config.get("branch") or call("GET", "")["default_branch"]
        sha = run(["git", "rev-parse", "HEAD"], root)["output"].strip()
        if not re.fullmatch("[a-f0-9]{40}", sha):
            raise ValueError("Invalid base commit")
        changed = run(["git", "diff", "--name-only"], root)["output"].splitlines()
        if not changed:
            raise ValueError("No changes")
        tree = []
        for name in changed:
            p = safe_path(root, name)
            if not p.is_file() or p.stat().st_size > 500000:
                raise ValueError("Unsupported change")
            blob = call(
                "POST",
                "/git/blobs",
                json={
                    "content": base64.b64encode(p.read_bytes()).decode(),
                    "encoding": "base64",
                },
            )
            tree.append(
                {"path": name, "mode": "100644", "type": "blob", "sha": blob["sha"]}
            )
        base_tree = call("GET", "/git/commits/" + sha)["tree"]["sha"]
        new_tree = call(
            "POST", "/git/trees", json={"base_tree": base_tree, "tree": tree}
        )
        commit = call(
            "POST",
            "/git/commits",
            json={
                "message": "ResolveIQ proposed repair",
                "tree": new_tree["sha"],
                "parents": [sha],
            },
        )
        call(
            "POST",
            "/git/refs",
            json={"ref": "refs/heads/" + branch, "sha": commit["sha"]},
        )
        pr = call(
            "POST",
            "/pulls",
            json={
                "title": "ResolveIQ repair " + case_id,
                "head": branch,
                "base": base,
                "body": "Sandbox-tested proposed repair. Human review required.",
            },
        )
        return {"url": pr["html_url"], "number": pr["number"]}


def fingerprint(case_id):
    import hashlib

    root = workspace(case_id)
    result = run(["git", "diff", "--binary", "--no-ext-diff", "--no-textconv"], root)
    if result["exit_code"] or not result["output"]:
        raise ValueError("No patch to review")
    # Hash full diff, not the truncated display output.
    data = subprocess.check_output(
        ["git", "diff", "--binary", "--no-ext-diff", "--no-textconv"], cwd=root
    )
    return hashlib.sha256(data).hexdigest()


def pr_status(config, number):
    import httpx

    repo = config["repository"].removeprefix("https://github.com/").removesuffix(".git")
    response = httpx.get(
        f"https://api.github.com/repos/{repo}/pulls/{int(number)}",
        headers={"Authorization": "Bearer " + config["github_token"]},
        timeout=15,
    )
    response.raise_for_status()
    data = response.json()
    return {"state": data["state"], "merged": data["merged"], "url": data["html_url"]}
