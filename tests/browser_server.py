"""Ephemeral localhost server for the browser smoke test only."""

import os
import secrets
import tempfile
from pathlib import Path


def main():
    import uvicorn

    with tempfile.TemporaryDirectory() as directory:
        os.environ.update(
            DB_PATH=str(Path(directory) / "smoke.db"),
            COOKIE_SECURE="0",
            LOCAL_ADMIN_SIGNUP="1",
            OPENROUTER_API_KEY="",
        )
        from backend.main import app, accounts, store

        accounts.init()
        salt = secrets.token_bytes(16)
        password = os.environ.pop("SMOKE_PASSWORD")
        with store.connect(True) as db:
            db.execute(
                "INSERT INTO users VALUES(?,?,?,?,1)",
                (
                    "admin@example.test",
                    "admin:test",
                    salt,
                    accounts.digest(password, salt),
                ),
            )
        uvicorn.run(app, host="127.0.0.1", port=8024, log_level="warning")


if __name__ == "__main__":
    main()
