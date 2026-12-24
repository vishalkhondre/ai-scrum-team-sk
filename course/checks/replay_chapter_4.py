"""Verify QA coverage in disposable demo runs without model or sandbox services."""
import ast
import json
import re
from pathlib import Path
import shutil
import tempfile

from replay_chapter_1 import ROOT, REQUIREMENT
from replay_chapter_2 import check

CASES = {
    "AC-1": ("test_save10_takes_ten_percent", 2000, "SAVE10", {"discount_cents": 200, "total_cents": 1800}),
    "AC-2": ("test_fresh5_applies_at_exactly_30", 3000, "FRESH5", {"discount_cents": 500, "total_cents": 2500}),
    "AC-3": ("test_fresh5_does_not_apply_below_30", 2999, "FRESH5", {"discount_cents": 0, "total_cents": 2999}),
    "AC-4": ("test_unknown_code_is_rejected", 2000, "NOPE", None),
}

GRAPH = """
from pathlib import Path
from unittest.mock import patch
from scrum_team.__main__ import main
from scrum_team import demo
from scrum_team.workflow import BudgetExceeded
root = Path(label)
cli = ['--output', label]
assert main(cli + ['run', 'examples/promo_code_requirement.txt', '--demo']) == 0
run, = root.iterdir()
roles = []
answer = demo.answer
def observe(role, prompt):
    roles.append(role)
    if role == 'architect':
        assert 'name="brief"' in prompt and 'name="backlog"' in prompt
    if role == 'developer':
        assert 'name="tests_read_only"' in prompt and 'test_fresh5_does_not_apply_below_30' in prompt
        raise BudgetExceeded('Review stops before implementation')
    if role == 'qa':
        assert 'name="backlog"' in prompt and 'name="design"' in prompt
        if roles.count('qa') > 1:
            assert 'AC-3 has no test' in prompt
    value = answer(role, prompt)
    if role == 'qa' and label == 'rejected':
        value.coverage = [link for link in value.coverage if link.criterion_id != 'AC-3']
    return value
with patch.object(demo, 'answer', observe):
    assert main(cli + ['decide', run.name, 'approve']) == 1
assert roles == (['architect','qa','developer'] if label == 'accepted' else ['architect','qa','qa','qa']), roles
"""


def inspect_suite(folder, suite):
    links = {c["criterion_id"]: c["test_functions"] for c in suite["coverage"]}
    assert links == {key: [case[0]] for key, case in CASES.items()}
    source, = suite["files"]
    tree = ast.parse(source["content"])
    defs = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
    for name, amount, code, expected in CASES.values():
        node = defs[name]
        post, = [n for n in ast.walk(node) if isinstance(n, ast.Call)
                 and isinstance(n.func, ast.Name) and n.func.id == "post"]
        assert [ast.literal_eval(arg) for arg in post.args] == [amount, code]
        if expected is not None:
            expr, = [n.test for n in node.body if isinstance(n, ast.Assert)]
            assert ast.unparse(expr.left).endswith(".json()") and isinstance(expr.ops[0], ast.Eq)
            assert ast.literal_eval(expr.comparators[0]) == expected
        else:
            assert [ast.unparse(n.test) for n in node.body if isinstance(n, ast.Assert)] == [
                "response.status_code == 422", "response.json()['detail'] == 'Unknown promo code: NOPE'"]
    # Collect the fixed demo suite in a separate folder with an import-only FastAPI app.
    scratch = folder / "collection"
    scratch.mkdir()
    assert source["path"] == "tests/test_promo_api.py"
    (scratch / "test_promo_api.py").write_text(source["content"])
    (scratch / "promo_api.py").write_text("from fastapi import FastAPI\napp = FastAPI()\n")
    import_only = """import os
os.environ['PYTEST_DISABLE_PLUGIN_AUTOLOAD'] = '1'
import pytest
sys.exit(pytest.main(['--collect-only','-q','test_promo_api.py']))"""
    check(scratch, import_only, expected=tuple("test_promo_api.py::" + c[0] for c in CASES.values()))


def repair_practice(text, folder, lab, coverage, test_path, tool):
    inspect, edit, recover = re.findall(r"""^python - "\$lab[^"]*" <<'PY'\n(.*?)^PY$""", text, re.S | re.M)
    def example(source, argument):
        return check(folder, f"sys.argv = {['-',str(argument)]!r}\n" + source)
    handoff = example(inspect, lab)
    assert "scope decision: approve\narchitect wrote Design\nqa wrote TestSuite" in handoff
    assert "developer wrote Implementation" not in handoff
    example(edit, coverage)
    red, green = re.findall(r"^```text\n(.*?)^```$", text, re.S | re.M)
    assert tool("check", 1) == red
    function, = re.findall(r"^```python\n(.*?)^```$", text, re.S | re.M)
    test_path.write_text(test_path.read_text().rstrip() + "\n\n\n" + function)
    assert tool("check") == green
    repaired = test_path.read_text()
    test_path.write_text(repaired.replace('post(2999, "FRESH5")', 'post(3000, "FRESH5")'))
    assert test_path.read_text() != repaired and tool("check") == green
    test_path.write_text(repaired)
    assert tool("check") == green
    original = example(recover, lab / "artefacts/TestSuite.json")
    assert 'post(2999, "FRESH5")' in original


def verify_practice(folder):
    chapter, = (ROOT / "course/chapters").glob("04-*.md")
    text = chapter.read_text()
    lab = folder / "practice"
    lab.mkdir()
    helper = lab / "qa_lab.py"
    shutil.copyfile(ROOT / "course/checkpoints/04" / helper.name, helper)

    def tool(command, status=0, expected=()):
        body = f"sys.argv = {['qa_lab.py', command]!r}\nrunpy.run_path({str(helper)!r},run_name='__main__')"
        return check(folder, body, status, expected)

    tool("capture", expected=("Captured the QA suite.",))
    coverage = lab / "coverage.json"
    test_path = lab / "tests/test_promo_api.py"
    tool("check", 1, ("AC-3 has no test",))
    saved = json.loads((lab / "artefacts/TestSuite.json").read_text())
    before = (lab / "artefacts/TestSuite.json").read_bytes()
    repair_practice(text, folder, lab, coverage, test_path, tool)
    assert (lab / "artefacts/TestSuite.json").read_bytes() == before
    assert json.loads(coverage.read_text()) == saved["coverage"] or {
        row["criterion_id"]: row["test_functions"] for row in json.loads(coverage.read_text())
    } == {row["criterion_id"]: row["test_functions"] for row in saved["coverage"]}


def replay(folder):
    shutil.copytree(ROOT / "scrum_team", folder / "scrum_team", ignore=shutil.ignore_patterns("__pycache__"))
    (folder / REQUIREMENT.parent).mkdir()
    shutil.copyfile(ROOT / REQUIREMENT, folder / REQUIREMENT)
    for label in ("accepted", "rejected"):
        check(folder, f"label = {label!r}\n" + GRAPH)
        run, = (folder / label).iterdir()
        events = [json.loads(l) for l in (run / "events.jsonl").read_text().splitlines()]
        roles = [e["role"] for e in events if e["event"] == "agent"]
        assert roles == ["product_owner", "business_analyst", "architect"] + ["qa"] * (1 if label == "accepted" else 3)
        artefacts = run / "artefacts"
        assert not (run / "feature").exists() and not (artefacts / "Implementation.json").exists()
        assert not any(e["event"] == "tests" for e in events)
        if label == "rejected":
            assert not (artefacts / "TestSuite.json").exists()
            assert all(e["problems"] == ["AC-3 has no test"] for e in events if e.get("role") == "qa")
        else:
            inspect_suite(folder, json.loads((artefacts / "TestSuite.json").read_text()))
    verify_practice(folder)
    print("Verified both graph paths, three rejected QA replies and four collected tests. No endpoint test ran.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        replay(Path(work))
