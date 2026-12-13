"""Run live decisions on independently labelled, user-supplied JSONL cases.
Each line: {"context": <agent context>, "expected_classification": "...",
"expected_action": "..."}. Decisions only. Does not execute tools.
"""

import argparse, json
from pathlib import Path
from dotenv import load_dotenv
from backend.agent import decide


def main():
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    parser.add_argument("--output", type=Path, default=Path("evaluation-results.json"))
    args = parser.parse_args()
    report = evaluate(args.cases)
    args.output.write_text(json.dumps(report, indent=2))
    print(json.dumps({k: v for k, v in report.items() if k != "results"}, indent=2))


def evaluate(path):
    results = []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        result = dict(
            scenario=item.get("scenario", "Custom"),
            expected=[item["expected_classification"], item["expected_action"]],
        )
        try:
            decision, metrics = decide(item["context"])
            result.update(
                actual=[decision.classification, decision.action], metrics=metrics
            )
        except Exception as exc:
            result["error"] = type(exc).__name__
        results.append(result)
    measured = [r for r in results if "actual" in r]

    def accuracy(index):
        return (
            sum(r["actual"][index] == r["expected"][index] for r in measured)
            / len(measured)
            if measured
            else None
        )

    return dict(
        count=len(results),
        measured=len(measured),
        classification_accuracy=accuracy(0),
        action_accuracy=accuracy(1),
        results=results,
    )


if __name__ == "__main__":
    main()
