"""Rebuild the scope-gate demonstration without credentials or model access."""
import json
from pathlib import Path
import re
import shutil
import shlex
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
REQUIREMENT = Path("examples/promo_code_requirement.txt")
GUARD = """
import runpy, sys
def offline(event, args):
    if event in {'socket.connect', 'socket.sendto', 'socket.getaddrinfo',
                 'subprocess.Popen', 'os.system', 'os.posix_spawn'}:
        raise RuntimeError('Unexpected external operation: ' + event)
sys.addaudithook(offline)
sys.argv = ['scrum_team', *sys.argv[1:]]
runpy.run_module('scrum_team', run_name='__main__')
"""
EXPECTED = [
    ("AC-1", "a basket of 20.00 and SAVE10", "2.00 is taken off"),
    ("AC-2", "a basket of exactly 30.00 and FRESH5", "5.00 is taken off"),
    ("AC-3", "a basket of 29.99 and FRESH5", "nothing is taken off"),
    ("AC-4", "a basket of 20.00 and NOPE", "status 422 and 'Unknown promo code: NOPE'"),
]


def cli(root, *args):
    result = subprocess.run([sys.executable, "-B", "-c", GUARD, *args], cwd=root,
                            env={"HOME": str(root), "PATH": ""}, text=True,
                            capture_output=True, timeout=90)
    if result.returncode or "Unexpected external operation:" in result.stderr:
        raise RuntimeError(result.stdout + result.stderr)
    return result.stdout


def verify(root):
    shutil.copytree(ROOT / "scrum_team", root / "scrum_team",
                    ignore=shutil.ignore_patterns("__pycache__"))
    (root / REQUIREMENT).parent.mkdir()
    shutil.copyfile(ROOT / REQUIREMENT, root / REQUIREMENT)
    lesson = (ROOT / "course/chapters/01-stop-before-anyone-writes-code.md").read_text()
    command, = re.findall(r"^(python -m scrum_team .*? run [^\n]+ --demo)$", lesson, re.M)
    output = cli(root, *shlex.split(command)[3:])
    excerpt, = re.findall(r"^```text\n(.*?)^```$", lesson, re.M | re.S)
    assert excerpt in output, output
    run_id = re.search(r"^Run (\d{8}-\d{6}-\d{6})$", output, re.M)[1]
    run = root / "preview" / run_id
    state = json.loads((run / "run.json").read_text())
    pending = state["pending"]
    assert state["demo"] is True and state["sandbox"] == "docker"
    assert state["status"] == "waiting" and pending["gate"] == "scope"
    assert pending["allowed"] == ["approve", "revise", "stop"]
    assert "=== Your decision: scope ===" in output and pending["summary"] in output
    events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]
    assert [(e["event"], e["role"], e["output"], e["tokens"]) for e in events] == [
        ("agent", "product_owner", "FeatureBrief", 0),
        ("agent", "business_analyst", "Backlog", 0),
    ]
    artefacts = run / "artefacts"
    assert {p.name for p in artefacts.iterdir()} == {"FeatureBrief.json", "Backlog.json"}
    brief = json.loads((artefacts / "FeatureBrief.json").read_text())
    assert brief["title"] == "Promo codes at checkout" and "Do codes expire?" in brief["open_questions"]
    stories = json.loads((artefacts / "Backlog.json").read_text())["stories"]
    assert [s["id"] for s in stories] == ["US-1", "US-2"]
    criteria = [c for story in stories for c in story["acceptance_criteria"]]
    assert [(c["id"], c["given"], c["then"]) for c in criteria] == EXPECTED
    assert all(c["when"] == "the customer applies the code" for c in criteria)
    assert any((run / "checkpoints").glob("*.json"))
    assert not list(run.rglob("*.py"))
    files = {p: p.read_bytes() for p in run.rglob("*") if p.is_file()}
    block, = re.findall(r"""^python - "\$run_dir" <<'PY'\n(.*?)^PY$""", lesson, re.M | re.S)
    def page_check():
        result = subprocess.run([sys.executable, "-B", "-", str(run)], input=block, cwd=root,
                                env={"HOME": str(root), "PATH": ""}, text=True,
                                capture_output=True, check=True, timeout=30)
        assert result.stdout.strip() == "Waiting at scope. Only the Product Owner and Business Analyst have acted."

    page_check()
    again = cli(root, "--output", "preview", "continue", run_id)
    page_check()
    assert pending["summary"] in again and "=== Your decision: scope ===" in again
    assert files == {p: p.read_bytes() for p in run.rglob("*") if p.is_file()}
    print("Scope gate verified: two agents, two stories, four acceptance criteria. Still waiting after continue.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        verify(Path(work))
