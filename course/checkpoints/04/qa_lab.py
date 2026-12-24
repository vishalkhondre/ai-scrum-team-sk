"""Capture the approved scripted QA handoff and check a learner's editable copy."""
import argparse
import ast
import json
import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch

from scrum_team import demo
from scrum_team.__main__ import main as scrum
from scrum_team.checks import check_tests
from scrum_team.models import Backlog, SourceFile, TestSuite

LAB = Path(__file__).resolve().parent
TEST_FILE = Path("tests/test_promo_api.py")
MISSING = "AC-3"


class SuiteReady(Exception):
    """End the practice run before the developer can return an implementation."""


def capture():
    if any((LAB / name).exists() for name in ("artefacts", "tests", "coverage.json", "events.jsonl")):
        raise SystemExit("Practice files already exist. Use a fresh lab folder for a new capture.")
    answer = demo.answer

    def before_feature(role, prompt):
        if role == "developer":
            raise SuiteReady
        return answer(role, prompt)

    with tempfile.TemporaryDirectory() as output:
        flags = ["--output", output]
        if scrum([*flags, "run", "examples/promo_code_requirement.txt", "--demo"]):
            raise SystemExit("Could not start the scripted run.")
        run, = Path(output).iterdir()
        with patch.object(demo, "answer", before_feature):
            try:
                scrum([*flags, "decide", run.name, "approve"])
            except SuiteReady:
                pass
            else:
                raise SystemExit("The run did not reach the developer as expected.")
        shutil.copytree(run / "artefacts", LAB / "artefacts")
        shutil.copyfile(run / "events.jsonl", LAB / "events.jsonl")

    suite = TestSuite.model_validate_json((LAB / "artefacts/TestSuite.json").read_text())
    file, = suite.files
    link, = [item for item in suite.coverage if item.criterion_id == MISSING]
    target, = link.test_functions
    function, = [node for node in ast.parse(file.content).body
                 if isinstance(node, ast.FunctionDef) and node.name == target]
    lines = file.content.splitlines(keepends=True)
    del lines[function.lineno - 1:function.end_lineno]
    (LAB / "tests").mkdir()
    (LAB / TEST_FILE).write_text("".join(lines))
    remaining = [item.model_dump() for item in suite.coverage if item.criterion_id != MISSING]
    (LAB / "coverage.json").write_text(json.dumps(remaining, indent=2) + "\n")
    print("Captured the QA suite. The practice copy is missing AC-3 and its test.")


def check():
    backlog = Backlog.model_validate_json((LAB / "artefacts/Backlog.json").read_text())
    suite = TestSuite(
        files=[SourceFile(path=TEST_FILE.as_posix(), content=(LAB / TEST_FILE).read_text())],
        coverage=json.loads((LAB / "coverage.json").read_text()),
    )
    problems = check_tests(suite, backlog)
    if problems:
        raise SystemExit("\n".join(problems))
    for link in sorted(suite.coverage, key=lambda item: item.criterion_id):
        print(f"{link.criterion_id} -> {', '.join(link.test_functions)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["capture", "check"])
    args = parser.parse_args()
    if args.command == "capture":
        capture()
    else:
        check()
