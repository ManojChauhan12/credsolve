# ResolveIQ

ResolveIQ brings product requests, AI investigations, engineering reviews and requester verification into one project-scoped workspace. The React app talks to FastAPI using an HTTP-only session cookie. The normal database starts without business fixtures.

## Start in VS Code

Open the repository root. Use Python 3.11+, Node 22.12+ and npm. Git is required for repositories. Docker is required for repository tests. Run the following in a terminal on macOS or Linux.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
test -f .env || cp .env.example .env
python -m backend.accounts admin@example.com
```

Choose an unused administrator email and enter a password when prompted. Alternatively, choose Admin → Sign up as Admin in the browser. For trusted local development, LOCAL_ADMIN_SIGNUP=1 in the root .env signs new admins in immediately over loopback with COOKIE_SECURE=0. Restart FastAPI after changing this setting. Anyone with access to the local app can register as an admin. Keep this disabled on shared or deployed servers, including behind proxies. Otherwise an active admin approves registrations in Users. For the first admin only, the server operator can activate the pending registration with the same command using the registered email. Verify the applicant before approval. Standard users can sign in immediately. Existing roles are preserved.

Set OPENROUTER_API_KEY and optionally OPENROUTER_MODEL in the root .env for live decisions. Without a key, requests are saved and show a retryable failure. To store a GitHub token, generate a Fernet key once and put it in INTEGRATION_KEY. Keep it with your database backups. Replacing it makes existing tokens unreadable.

```sh
python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
uvicorn backend.main:app --reload
```

In a second terminal start Vite.

```sh
cd frontend
npm install
npm run dev
```

Open [localhost:5173](http://localhost:5173). Vite proxies /api to the local backend. The optional frontend/.env variable VITE_API_BASE_URL accepts /api or a backend origin with an optional /api suffix. Keep the same hostname for cookie-based development. For direct cross-origin use, add the exact frontend origin to FRONTEND_ORIGINS. Never put secrets in Vite variables.

## General requests

Standard users can select Overview or New Request, enter a description and start an investigation immediately. The title is optional. General requests appear in the submitting user’s workspace and the Admin inbox. All active admins on this installation can review them, including earlier submissions. Other standard users cannot access them. General requests use no project documents, repositories or integrations. Choose General requests in the header to return to this inbox. If you have project access, select an application in the header before submitting to use its shared context instead.

## First project workflow

1. Select Admin on the sign-in screen and use the locally provisioned administrator account. Standard users and legacy specialists select User. Open Applications and connect an application. A name is sufficient for product requests. Check connections after adding integrations.
2. Register standard users and grant access using their email in Users. Admins see projects where they are members. A standard user sees submitted or assigned requests in those projects.
3. Enter a problem on Overview. In AI Workspace, answer questions and inspect Execution and Details & evidence. An admin or legacy engineer must start a technical run for tool execution. A blocked run can be retried after its cause is fixed.
4. In Approvals, open the request and inspect the current PRD or diff. Record reviewer feedback in the message box before rejecting, requesting changes or resolving a conflict. PRD approval invokes the model to create tickets. A tested change needs change approval and a separate GitHub submission decision.
5. Record ticket updates and blockers in Engineering Tickets. Record delivery evidence in the workspace. After the agent requests verification, the original requester confirms with evidence or reopens with feedback. A merged PR alone cannot close a request.
6. Disconnect and delete actions require a decision in Approvals. Both clear the token. Delete hides the application and preserves historical records. The same authorized admin may decide the action. Editing its configuration invalidates a pending integration review.

## Integration boundaries

- Use a public HTTPS GitHub repository with an optional branch. A token is only needed for PR submission and monitoring. Repository and branch are fixed once a request exists. There is no automatic merge or deployment.
- Place approved, sanitized log and SQLite files beneath INTEGRATION_ROOT. Use relative paths. Each configured API URL must be an exact member of the comma-separated ALLOWED_API_URLS and have no credentials or query string. Only allow trusted read-only endpoints. Connection checks issue real GETs.
- The configured test image must appear in ALLOWED_TEST_IMAGES. The test command runs as an argument list inside a network-disabled container with a read-only repository. Use a dedicated isolated host for untrusted code.
- Use only data authorized for the configured model provider. Project documents, history and evidence can enter model context. Do not paste credentials or sensitive customer records. Built-in redaction only recognizes common patterns.

## Build and validation

```sh
cd frontend
npm ci
npm run typecheck
npm run lint
npm run build
node smoke.mjs
cd ..
python -m pytest -q
python -m sandbox.collections_report
```

The browser smoke test requires Google Chrome, an available loopback port 8024 and .venv/bin/python or an absolute PYTHON override. It creates disposable accounts, disables the model key and discards its SQLite file on exit. The standalone collections example computes the effect of a failed repair outside the application. [Evaluation instructions](docs/evaluation.md) cover the five example inputs, live costs and scoring.

For one-server deployment, run the frontend build, then run `uvicorn backend.main:app --host 127.0.0.1 --port 8000` from the root. Open [localhost:8000](http://localhost:8000). FastAPI serves only frontend/dist and falls back to index.html for React routes. Use a TLS reverse proxy, COOKIE_SECURE=1 and one worker for deployment. Back up the database, integration key and workspaces before upgrades.

See [architecture and limitations](docs/architecture.md) and [local validation](docs/local-test-results.txt).

[Desktop screenshot](docs/overview.png) · [Mobile screenshot](docs/mobile.png)
# credsolve
# credsolve
