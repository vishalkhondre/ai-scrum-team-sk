"""Reconstruct the handoff exercise from its published Markdown and run it offline."""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
GUARD = """
import runpy, sys
def offline(event, args):
    if event in {'socket.connect', 'socket.sendto', 'socket.getaddrinfo',
                 'subprocess.Popen', 'os.system', 'os.posix_spawn'}:
        print('Unexpected external operation:', event, file=sys.stderr)
        raise RuntimeError(event)
sys.addaudithook(offline)
"""


def check(folder, body, status=0, expected=()):
    run = subprocess.run([sys.executable, "-B", "-c", GUARD + body], cwd=folder,
                         env={"HOME": str(folder), "PATH": ""}, text=True,
                         capture_output=True, timeout=90)
    output = run.stdout + run.stderr
    if (run.returncode != status or "Unexpected external operation:" in output
            or any(item not in output for item in expected)):
        raise RuntimeError(output)
    return output


GRAPH_PROBE = """
import json, re
from pathlib import Path
from unittest.mock import patch
from scrum_team import demo
from scrum_team.__main__ import main
answer = demo.answer
roles = []
marker = 'Review refrigerated orders'
def observe(role, prompt):
    roles.append(role)
    output = answer(role, prompt)
    if role == 'product_owner':
        output = output.model_copy(update={'title':marker})
    elif role == 'business_analyst':
        encoded = re.search(r'<data-[a-f0-9]+ name="brief">\\n(.*?)\\n</data-[a-f0-9]+>', prompt, re.S)
        assert encoded and json.loads(encoded[1])['title'] == marker, prompt
    return output
with patch.object(demo, 'answer', observe):
    assert main(['run', 'examples/promo_code_requirement.txt', '--demo']) == 0
assert roles == ['product_owner','business_analyst']
run, = Path('output').iterdir()
assert json.loads((run/'artefacts/FeatureBrief.json').read_text())['title'] == marker
assert json.loads((run/'run.json').read_text())['pending']['gate'] == 'scope'
"""

HANDOFF_PROBE = """
import json
from handoff import build_backlog
from pydantic import ValidationError
from scrum_team.demo import answer
calls = []
def reply(role, prompt):
    calls.append((role,prompt))
    obj = answer(role,prompt)
    if role == 'product_owner':
        obj = obj.model_copy(update={'title':'Return chilled items'})
    return obj.model_dump_json()
brief, backlog = build_backlog('Brief for returns', reply=reply)
assert calls[0] == ('product_owner', 'Brief for returns')
assert [role for role, _ in calls] == ['product_owner', 'business_analyst']
assert json.loads(calls[1][1]) == brief.model_dump(mode='json')
assert brief.title == 'Return chilled items'
criteria = [c for story in backlog.stories for c in story.acceptance_criteria]
assert [(c.id,c.given,c.then) for c in criteria] == [
    ('AC-1','a basket of 20.00 and SAVE10','2.00 is taken off'),
    ('AC-2','a basket of exactly 30.00 and FRESH5','5.00 is taken off'),
    ('AC-3','a basket of 29.99 and FRESH5','nothing is taken off'),
    ('AC-4','a basket of 20.00 and NOPE',"status 422 and 'Unknown promo code: NOPE'")]
roles = []
def broken(role,prompt):
    roles.append(role)
    value = answer(role,prompt).model_dump()
    del value['open_questions']
    return json.dumps(value)
try:
    build_backlog('Broken brief', reply=broken)
except ValidationError as exc:
    assert 'open_questions' in str(exc)
else:
    raise AssertionError('Invalid brief accepted')
assert roles == ['product_owner']
"""


def verify_lesson(folder, blocks, text):
    if len(blocks) != 3:
        raise ValueError("Expected test, starter and final module")
    tests = folder / "test_handoff.py"
    module = folder / "handoff.py"
    tests.write_text(blocks[0])
    module.write_text(blocks[1])
    target = "test_handoff.HandoffTests.test_analyst_receives_the_validated_brief"
    def run_tests(target):
        return f"sys.argv = {['unittest','-v',target]!r}\nrunpy.run_module('unittest',run_name='__main__')"
    check(folder, run_tests(target), 1, ("Ran 1 test", "FAIL: test_analyst_receives_the_validated_brief", "AssertionError:", "FAILED (failures=1)"))
    module.write_text(blocks[2])
    check(folder, run_tests("test_handoff"), 0, ("Ran 4 tests","OK"))
    trace, = re.findall(r"^```text\n(.*?)^```$", text, re.M | re.S)
    observed = check(folder, "runpy.run_module('handoff',run_name='__main__')")
    if trace != observed:
        raise ValueError(f"CLI transcript differs from the page:\n{observed}")
    check(folder, HANDOFF_PROBE)
    for path in (module, tests):
        if path.read_bytes() != (ROOT / "course/checkpoints/02" / path.name).read_bytes():
            raise ValueError(f"Worked {path.name} differs from page")
    recovery = folder / "recovered"
    recovery.mkdir()
    shutil.copytree(folder / "scrum_team", recovery / "scrum_team")
    shutil.copytree(folder / "examples", recovery / "examples")
    for path in (module, tests):
        shutil.copyfile(ROOT / "course/checkpoints/02" / path.name, recovery / path.name)
    check(recovery, run_tests("test_handoff"), 0, ("Ran 4 tests", "OK"))
    if check(recovery, "runpy.run_module('handoff',run_name='__main__')") != trace:
        raise ValueError("Recovered CLI output differs from the page")
    check(folder, GRAPH_PROBE)
    print("Verified red and green, validated brief transfer, invalid brief rejection and the real scope graph")


def replay(folder):
    chapter, = (ROOT / "course/chapters").glob("02-*.md")
    text = chapter.read_text()
    blocks = re.findall(r"^```python\n(.*?)^```$", text, re.S | re.M)
    shutil.copytree(ROOT / "scrum_team", folder / "scrum_team", ignore=shutil.ignore_patterns("__pycache__"))
    requirement = Path("examples/promo_code_requirement.txt")
    (folder / requirement.parent).mkdir()
    shutil.copyfile(ROOT / requirement, folder / requirement)
    verify_lesson(folder, blocks, text)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        replay(Path(work))
