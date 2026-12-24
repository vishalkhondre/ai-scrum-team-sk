"""Verify real Docker release evidence and two independent human decisions."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from replay_chapter_5 import replay as reach_release

NAMES = {
    "AC-1": "test_save10_takes_ten_percent",
    "AC-2": "test_fresh5_applies_at_exactly_30",
    "AC-3": "test_fresh5_does_not_apply_below_30",
    "AC-4": "test_unknown_code_is_rejected",
}
REVIEWER = "course-reviewer"


def read(path):
    return json.loads(path.read_text())


def records(run):
    return [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]


def cli(folder, args, status, expected):
    # The release decision itself needs no executable, credentials or network access.
    guard = """
import runpy, sys
def offline(event, args):
    if event in {'subprocess.Popen','os.posix_spawn','os.system','socket.getaddrinfo','socket.connect','socket.sendto'}:
        raise RuntimeError('Unexpected external operation: ' + event)
sys.addaudithook(offline)
sys.argv = ['scrum_team','--output','runs',*sys.argv[1:]]
runpy.run_module('scrum_team',run_name='__main__')
"""
    result = subprocess.run([sys.executable, "-B", "-c", guard, *args],
                            cwd=folder, env={"PATH": "", "HOME": str(folder), "LOGNAME": REVIEWER},
                            capture_output=True, text=True, timeout=90)
    output = result.stdout + result.stderr
    if result.returncode != status or expected not in output:
        raise RuntimeError(output)


def snapshot(run):
    return {p.relative_to(run): p.read_bytes() for p in run.rglob("*") if p.is_file()}


def verify_evidence(run):
    # reach_release already matched every final passing JUnit name to this suite.
    artefacts = run / "artefacts"
    state = read(run / "run.json")
    pending = state["pending"]
    assert state["status"] == "waiting" and pending["gate"] == "release"
    assert pending["allowed"] == ["approve", "revise", "fix-tests", "stop"]
    assert [c["id"] for s in read(artefacts / "Backlog.json")["stories"]
            for c in s["acceptance_criteria"]] == list(NAMES)
    links = read(artefacts / "TestSuite.json")["coverage"]
    assert [(row["criterion_id"], row["test_functions"]) for row in links] == [(k, [v]) for k, v in NAMES.items()]
    design = read(artefacts / "Design.json")
    review = read(artefacts / "Review.json")
    assert design["risks"] == ["Codes are hard-coded until code management is in scope"]
    assert review == {"summary": "Meets AC-1 to AC-4.", "findings": []}
    assert all(phrase in pending["summary"] for phrase in
               ("4 passed, 0 failed, 0 skipped", review["summary"], "Minor findings: none", *design["risks"]))
    assert read(artefacts / "FeatureBrief.json")["open_questions"] == ["Do codes expire?"]
    history = records(run)
    assert history[-1]["role"] == "reviewer" and history[-1]["output"] == "Review"
    assert not any(e.get("gate") == "release" for e in history)
    return pending["summary"]


def verify_decision(root, action):
    root.mkdir()
    reach_release(root)
    run, = (root / "runs").iterdir()
    summary = verify_evidence(run)
    before = snapshot(run)
    cli(root, ["continue", run.name], 0, summary)
    assert before == snapshot(run)
    status = "released" if action == "approve" else "stopped"
    note = ("Reviewed four linked tests; expiry is outside this exercise." if action == "approve"
            else "Expiry policy needs a decision before release.")
    previous = records(run)
    cli(root, ["decide", run.name, action, "-m", note], 0, f"Run {run.name}: {status}")
    state = read(run / "run.json")
    assert state["status"] == status and state["pending"] is None
    history = records(run)
    assert history[:-2] == previous
    decision, finish = history[-2:]
    assert {k: decision[k] for k in ("event","gate","action","comment","by")} == {
        "event":"decision", "gate":"release", "action":action, "comment":note, "by":REVIEWER}
    assert finish["event"] == "finished" and finish["status"] == status
    assert finish["reason"] == ("" if action == "approve" else note)
    final = snapshot(run)
    cli(root, ["continue", run.name], 0, f"This run already finished: {status}")
    cli(root, ["decide", run.name, action, "-m", note], 1, f"not waiting for a decision (status: {status})")
    assert final == snapshot(run)
    print(f"{status}: saved decision, reason and local user verified; repeat commands left evidence unchanged.")


if __name__ == "__main__":
    if not shutil.which("docker"):
        raise SystemExit("Docker is required. Build scrum-team-sandbox before running this replay.")
    with tempfile.TemporaryDirectory() as work:
        for action in ("approve", "stop"):
            verify_decision(Path(work) / action, action)
