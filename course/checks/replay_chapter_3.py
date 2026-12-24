"""Verify scope decisions in disposable runs. No credentials or external processes."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from replay_chapter_1 import REQUIREMENT, ROOT
from replay_chapter_2 import check

NOTE = "Add an example for an expired FRESH5 code."
STOP = "Expiry policy is still open."
WRAPPER = """
import sys
def offline(event, args):
    if event in {'socket.connect', 'socket.sendto', 'socket.getaddrinfo', 'subprocess.Popen',
                 'os.posix_spawn', 'os.system'}:
        print('Unexpected external operation:', event, file=sys.stderr)
        raise RuntimeError(event)
sys.addaudithook(offline)
from scrum_team import demo
from scrum_team.__main__ import main
from unittest.mock import patch
mode, note, *args = sys.argv[1:]
original = demo.answer
seen = []
def observe(role, prompt):
    if role == 'architect' and mode == 'approval':
        print('REPLAY BOUNDARY: architect received work', flush=True)
        raise RuntimeError('Intentional replay stop before design')
    assert role in ('product_owner', 'business_analyst'), role
    if mode == 'revision':
        assert note in prompt and 'feedback_to_address' in prompt
        assert ('previous_brief' if role == 'product_owner' else 'previous_backlog') in prompt
    seen.append(role)
    return original(role, prompt)
with patch.object(demo, 'answer', observe):
    status = main(args)
if mode == 'revision':
    assert seen == ['product_owner', 'business_analyst']
sys.exit(status)
"""


def command(folder, *args, mode="normal", status=0):
    result = subprocess.run([sys.executable, "-B", "-c", WRAPPER, mode, NOTE, "--output", "preview", *args],
                            env={"HOME": str(folder), "PATH": ""}, cwd=folder,
                            capture_output=True, text=True, timeout=90)
    output = result.stdout + result.stderr
    if ("Unexpected external operation:" in output
            or (result.returncode != status if status is not None else result.returncode == 0)):
        raise RuntimeError(output)
    return output


def start(folder):
    printed = command(folder, "run", str(REQUIREMENT), "--demo")
    return folder / "preview" / re.search(r"^Run ([\d-]+)$", printed, re.M)[1]


def state(run):
    return json.loads((run / "run.json").read_text())


def events(run):
    return [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]


def artefacts(run):
    return {p.name: p.read_bytes() for p in (run / "artefacts").iterdir()}


def verify_page(folder, page):
    starter, replacement = re.findall(r"^```python\n(.*?)^```$", page, re.S | re.M)
    test = folder / "test_scope_approval.py"
    test.write_text(starter)
    suite = "sys.argv=['unittest','-v','test_scope_approval'];runpy.run_module('unittest',run_name='__main__')"
    check(folder, suite, 1, ("AssertionError: Lists differ: [] != ['architect']", "FAILED (failures=1)"))
    original = '                result = main([*cli, "continue", run.name])\n'
    if starter.count(original) != 1:
        raise ValueError("Could not find the starter's continue line")
    test.write_text(starter.replace(original, replacement))
    assert test.read_bytes() == (ROOT / "course/checkpoints/03" / test.name).read_bytes()
    check(folder, suite, 0, ("architect ...", "BudgetExceeded: End of exercise", "Ran 1 test", "OK"))


def replay(folder):
    shutil.copytree(ROOT / "scrum_team", folder / "scrum_team", ignore=shutil.ignore_patterns("__pycache__"))
    (folder / REQUIREMENT.parent).mkdir()
    shutil.copyfile(ROOT / REQUIREMENT, folder / REQUIREMENT)
    chapter, = (ROOT / "course/chapters").glob("03-*.md")
    page = chapter.read_text()
    verify_page(folder, page)
    run = start(folder)
    pending = state(run)["pending"]
    originals = artefacts(run)
    assert set(originals) == {"FeatureBrief.json", "Backlog.json"}
    before = events(run)
    command(folder, "continue", run.name)
    assert state(run)["pending"] == pending and events(run) == before
    rejected = command(folder, "decide", run.name, "revise", status=1)
    assert "Say what to change with -m." in rejected and events(run) == before
    revised = command(folder, "decide", run.name, "revise", "-m", NOTE, mode="revision")
    new_pending = state(run)["pending"]
    assert new_pending["gate"] == "scope" and new_pending["id"] != pending["id"]
    assert pending["summary"] == new_pending["summary"] and new_pending["summary"] in revised
    assert artefacts(run) == originals
    block, = re.findall(r"""^python - "\$run_dir" <<'PY'\n(.*?)^PY$""", page, re.M | re.S)
    observed = check(folder, f"sys.argv = {['-', str(run)]!r}\n" + block)
    if originals["Backlog.json"] == (run / "artefacts/Backlog.json").read_bytes():
        observed += "Backlog unchanged\n"
    trace, = re.findall(r"^```text\n(.*?)^```$", page, re.S | re.M)
    assert observed == trace, observed
    command(folder, "decide", run.name, "stop", "-m", STOP)
    assert state(run)["status"] == "stopped" and state(run)["pending"] is None
    history = events(run)
    assert [(e["event"],e.get("role") or e.get("action") or e.get("status")) for e in history] == [
        ("agent","product_owner"), ("agent","business_analyst"), ("decision","revise"),
        ("agent","product_owner"), ("agent","business_analyst"), ("decision","stop"), ("finished","stopped")]
    for index, note in [(2,NOTE),(5,STOP)]:
        assert history[index]["gate"] == "scope" and history[index]["comment"] == note and history[index]["by"]
    assert history[-1]["reason"] == STOP
    assert "already finished: stopped" in command(folder,"continue",run.name)
    assert history == events(run) and not (run / "feature").exists()
    approval = start(folder)
    output = command(folder, "decide", approval.name, "approve", mode="approval", status=None)
    assert "REPLAY BOUNDARY: architect received work" in output
    assert [e["action"] for e in events(approval) if e["event"] == "decision"] == ["approve"]
    assert artefacts(approval) == originals and not (approval / "feature").exists()
    assert not any(e["event"] == "tests" for e in events(approval))
    print("Verified waiting, revise, stop and continue. Approval reached the architect; the replay stopped before design.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        replay(Path(work))
