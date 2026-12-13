# Testing decisions and workflows

## Local checks without a provider

Run `python -m pytest -q` and `python -m sandbox.collections_report`. The latter is an isolated reporting example. It sums four synthetic events, filters by settlement and compares the proposed filter with distinct settlement IDs. It demonstrates why filtering alone fails. It never inserts application records.

Build the frontend and run `node smoke.mjs` from frontend with Chrome installed. The smoke test uses a temporary database, generated credentials and a disabled API key. It tests a real model outage path. Python workflow tests use explicit model and tool doubles to exercise deterministic gates. These tests do not establish model accuracy.

## Live labelled decisions

The file evaluations/scenarios.jsonl contains five editable example contexts and provisional expectations. The runtime agent never reads the labels. For an independent evaluation have reviewers agree on labels before testing and keep an unseen holdout file. Ambiguity can make multiple choices reasonable.

Run the following from the root with OPENROUTER_API_KEY set.

```sh
python -m evaluations.run evaluations/scenarios.jsonl --output evaluation-results.json
```

The administrator AI Evaluation button runs the same five cases against OpenRouter, which may incur charges. The server only accepts the bundled suite. It never executes tools, reads production case context for scoring or writes requests. It stores a project-scoped report and audit event. The CLI can also accept a private JSONL path and writes its report locally.

Each line contains scenario, context, expected_classification and expected_action. Outcomes compare the first decision with the two expected labels. Calls with provider or schema errors are recorded separately and excluded from accuracy denominators. Zero valid calls yield unavailable accuracy. Compare measured count with total count. Dashboard tool success uses recorded results without errors or nonzero exit codes. Test recovery counts cases with a nonzero test exit followed by a final passing test. Latency, cost and tokens are drawn from recorded model responses where available. No score estimates autonomous success from ticket creation or a merge.

## End-to-end demonstrations

Use a separate operator-authorized project and a disposable repository for technical runs. Use the sample prompts as input, not as answers. Inspect the event log and evidence after each action.

1. Report incorrect collection numbers. Provide the affected period and source only when asked. Compare actual records and check that the next action follows evidence.
2. Request AI for agent productivity. Check whether the agent identifies affected users, measurable goals and alternatives. Approve only after reviewing the PRD. Inspect generated tickets.
3. Report calls blocked after 7 PM. Supply approved policy or configuration evidence if available. Check whether the classification changes and uncertainty remains explicit when evidence is absent.
4. Use two authorized reviewers with conflicting requirements. Check version history, prior agreements, the explicit conflict decision and renewed approval.
5. Use an authorized disposable repository with a failing regression test. Inspect the actual failing output, revised hypothesis, patch budget and escalation. Verify that failed repairs cannot create PRs.

Keep provider reports and evidence private. Record unavailable integrations as untested.
