"""Replay the fixed promo demo with real Docker. First build scrum-team-sandbox."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from replay_chapter_1 import ROOT, REQUIREMENT

PROBE = """
import json, re, sys
from pathlib import Path
from unittest.mock import patch
from scrum_team import demo
from scrum_team import __main__ as cli
from scrum_team.sandbox import docker_runner
def offline(event, args):
    if event in {'socket.connect', 'socket.sendto', 'socket.getaddrinfo'}:
        raise RuntimeError('Unexpected Python networking: ' + event)
    if event == 'subprocess.Popen':
        command = args[1]
        assert command[:2] == ['docker', 'run']
        assert command[command.index('--network') + 1] == 'none' and '--read-only' in command
sys.addaudithook(offline)
snapshots, results, prompts = [], [], []
real_answer = demo.answer
def track_answer(role, prompt):
    if role == 'developer':
        prompts.append(prompt)
    return real_answer(role, prompt)
def observed_docker():
    execute = docker_runner()
    def run(workspace):
        snapshots.append({p.relative_to(workspace).as_posix(): p.read_bytes()
                          for p in workspace.rglob('*.py')})
        result = execute(workspace)
        results.append(result)
        return result
    return run
cli_args = ['--output', 'runs']
with patch.object(demo,'answer',track_answer), patch.object(cli,'docker_runner',observed_docker):
    assert cli.main(cli_args + ['run','examples/promo_code_requirement.txt','--demo']) == 0
    run, = Path('runs').iterdir()
    assert cli.main(cli_args + ['decide',run.name,'approve']) == 0
assert len(results) == len(snapshots) == len(prompts) == 2
failed, passed = results
boundary = 'test_fresh5_applies_at_exactly_30'
all_names = {'test_save10_takes_ten_percent', boundary, 'test_fresh5_does_not_apply_below_30', 'test_unknown_code_is_rejected'}
assert (failed.passed,failed.failed,failed.skipped) == (3,1,0), failed
assert failed.passed_tests == all_names - {boundary}
assert 'FAILED tests/test_promo_api.py::' + boundary in failed.log, failed.log
assert (passed.passed,passed.failed,passed.skipped) == (4,0,0) and passed.passed_tests == all_names
assert 'name="feedback_to_address"' not in prompts[0] and 'name="feedback_to_address"' in prompts[1]
assert 'Tests: 3 passed, 1 failed, 0 skipped' in prompts[1] and failed.log in prompts[1]
first, second = snapshots
assert set(first) == set(second) == {'src/promo.py','src/promo_api.py','tests/test_promo_api.py'}
assert first['src/promo_api.py'] == second['src/promo_api.py']
assert first['tests/test_promo_api.py'] == second['tests/test_promo_api.py']
assert first['src/promo.py'].count(b'subtotal_cents > 3000') == 1
assert first['src/promo.py'].replace(b'subtotal_cents > 3000',b'subtotal_cents >= 3000') == second['src/promo.py']
snapshot = json.loads((run/'run.json').read_text())
assert snapshot['demo'] is True and snapshot['sandbox'] == 'docker'
assert snapshot['status'] == 'waiting' and snapshot['pending']['gate'] == 'release'
events = [json.loads(l) for l in (run/'events.jsonl').read_text().splitlines()]
assert [e['role'] for e in events if e['event']=='agent'] == [
    'product_owner','business_analyst','architect','qa','developer','developer','reviewer']
assert [e['action'] for e in events if e['event']=='decision'] == ['approve']
assert [e['passed'] for e in events if e['event']=='tests'] == [3,4]
print('Docker returned 3 passes and AC-2 failed, then 4 passes. Only the FRESH5 comparison changed. Release is waiting.')
"""


def replay(folder):
    if not shutil.which("docker"):
        raise SystemExit("Docker CLI required; no local runner substitution.")
    shutil.copytree(ROOT / "scrum_team", folder / "scrum_team", ignore=shutil.ignore_patterns("__pycache__"))
    (folder / REQUIREMENT.parent).mkdir()
    shutil.copyfile(ROOT / REQUIREMENT, folder / REQUIREMENT)
    subprocess.run([sys.executable, "-B", "-c", PROBE], cwd=folder, check=True,
                   env={"PATH": os.defpath + os.pathsep + str(Path(shutil.which("docker")).parent),
                        "HOME": str(folder)}, timeout=360)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        replay(Path(work))
