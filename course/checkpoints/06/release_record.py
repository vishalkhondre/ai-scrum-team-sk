"""Read the decision and test evidence for this course's two-round grocery run."""
import argparse
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def verify(run, expected):
    state = read(run / "run.json")
    require(state["demo"] and state["sandbox"] == "docker", "Choose a scripted Docker run.")
    events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]
    rounds = run.parent.parent / "rounds"
    results = [read(rounds / str(n) / "result.json") for n in (1, 2)]
    def counts(result):
        return result["passed"], result["failed"], result["skipped"]
    logged = [counts(e) for e in events if e["event"] == "tests"]
    require(logged == [counts(r) for r in results] == [(3, 1, 0), (4, 0, 0)],
            "Expected the first failure and the four passing tests in this run.")
    artefacts = run / "artefacts"
    backlog = read(artefacts / "Backlog.json")
    suite = read(artefacts / "TestSuite.json")
    ids = {c["id"] for story in backlog["stories"] for c in story["acceptance_criteria"]}
    passed = set(results[1]["passed_tests"])
    covered = {row["criterion_id"] for row in suite["coverage"]
               if row["test_functions"] and set(row["test_functions"]) <= passed}
    require(ids == covered == {"AC-1", "AC-2", "AC-3", "AC-4"}, "A criterion lacks a passing test.")
    for item in suite["files"]:
        source = Path(item["path"])
        require(not source.is_absolute() and ".." not in source.parts and source.parts[0] == "tests",
                "Unexpected QA test path.")
        require(all((base / source).read_bytes() == item["content"].encode("utf-8")
                    for base in (rounds / "1", rounds / "2", run / "feature")), "Test files differ.")
    review = read(artefacts / "Review.json")
    require(not any(f["severity"] == "blocker" for f in review["findings"]), "Review has a blocker.")
    decisions = [e for e in events if e["event"] == "decision"]
    steps = [(e["gate"], e["action"]) for e in decisions]
    if expected == "released":
        require(state["status"] == "released", f"Release has not been recorded. Status: {state['status']}.")
        require(state["pending"] is None and steps == [("scope", "approve"), ("release", "approve")],
                "Expected two separate approvals and no pending decision.")
        require(events[-1]["event"] == "finished" and events[-1]["status"] == "released",
                "The event log does not end in release.")
    else:
        require(state["status"] == "waiting" and (state["pending"] or {}).get("gate") == "release"
                and steps == [("scope", "approve")], "Choose the run still waiting for release approval.")
    for e in decisions:
        print(f"{e['gate']} | {e['action']} | {e['by']} | {e['comment']}")
    print(f"Four criteria have passing tests. Workflow status: {state['status']}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--expect", choices=["waiting", "released"], required=True)
    args = parser.parse_args()
    verify(args.run, args.expect)
