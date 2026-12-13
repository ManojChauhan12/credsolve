# Architecture and decisions

## Request lifecycle

React Router uses one authenticated shell for every account. Axios sends session cookies. Vite proxies local requests and FastAPI serves compiled production assets. A selected project filters the list and metrics. Deep links derive project context from the authorized case. The API checks identity, membership, case ownership or assignment and action permissions independently of the interface.

SQLite holds users, expiring sessions, projects, memberships, project documents, cases and event history. Startup creates missing tables including management, integration_reviews and evaluations. Existing role identifiers and stored cases remain readable. New case fields include message timestamps, due dates and source document IDs. Older requests without creation timestamps are excluded from mean duration.

Submission saves a case before scheduling the initial model run. Subsequent actions use optimistic case versions. The agent receives up to 20 related project histories and 20 active documents, then selects one structured decision per iteration. Checkpoints persist model and tool states before and after execution. The UI polls active detail every three seconds, the queue every 15 seconds and projects every 30 seconds. Events record actor, time, version, classification and step metadata. A worker checks for reminders and PR changes every 30 seconds.

## Permission and review rules

| Stored role | Access |
| --- | --- |
| requester | Project membership plus ownership or assignment. Only the original requester confirms or reopens. |
| engineer | Existing engineering capabilities within member projects, including sandbox tools and delivery. |
| stakeholder | Existing product review and knowledge submission rights within member projects. |
| admin | User and reviewer capabilities plus project management, membership, audit and evaluation access. |

Management routes are restricted to administrators. Legacy specialists retain relevant case actions in the shared workspace. Admin sign-up creates an inactive identity. A current administrator can approve it in Users, or the operator can activate it locally. Project membership grants do not change roles. Assignment grants access to the selected request, so only an administrator may change it.

The server enforces current PRD approval before tickets, requires a stakeholder decision for unresolved conflicts and preserves earlier agreements. The repair budget is three patches. A passing test fingerprints the diff. Review and PR submission both recheck that hash. A missing, empty or truncated review diff escalates. The GitHub adapter creates a branch and PR without merging. Delivery, verification and confirmation are separate transitions.

## Trade-offs and limits

- SQLite and a process lock keep local setup small. Model calls can serialize unrelated writes. The background task is in-process and cannot survive a restart. Resume interrupted cases manually. Large installations need a persistent job queue, pagination and a database designed for concurrent writes.
- The model chooses actions dynamically. Retrieval uses recent records, without semantic indexing. Classification, completeness and conflict detection need human review. Ticket statuses are internal and reminders appear in the application. There is no external ticket synchronization or file attachment endpoint. Knowledge entries are text with active and archived states.
- External connection checks capture point-in-time reachability. There is no repository synchronization service. The default branch is resolved by Git when unspecified. A project cannot switch repositories after use. The GitHub adapter supports tracked text changes and public clones. A partially failed GitHub submission may require manual branch cleanup.
- Authorization and allowlists reduce exposure. The operator must vet file contents, GitHub projects, network destinations and Docker images. Redaction is best effort. SQLite case content is not encrypted by this application. Fernet protects stored GitHub credentials. Use a separate sandbox host for untrusted workloads.
- An administrator may approve their own integration request. Removal is logical and historical data stays in SQLite. There is no automatic permanent erasure. Approval and decision summaries are auditable in the application, without tamper-proof external storage.
- Metrics distinguish recorded outcomes from missing measurements. Verified closure includes human contributions. There is no independent label for autonomous success or requirement quality. Legacy timestamps may be absent. Charts group recorded closures by UTC day.
