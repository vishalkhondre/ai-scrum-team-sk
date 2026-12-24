"""Keep both Docker rounds from an approved, scripted scope run."""
import argparse
import json
import shutil
from pathlib import Path
from unittest.mock import patch

from scrum_team import __main__ as cli
from scrum_team import demo
from scrum_team.checks import check_tests
from scrum_team.models import Backlog, SourceFile, TestSuite
from scrum_team.sandbox import docker_runner

LAB = Path(__file__).resolve().parent
TEST_PATH = Path("tests/test_promo_api.py")


def read_qa(folder, run):
    backlog = Backlog.model_validate_json((run / "artefacts/Backlog.json").read_text())
    suite = TestSuite(
        files=[SourceFile(path=TEST_PATH.as_posix(), content=(folder / TEST_PATH).read_text())],
        coverage=json.loads((folder / "coverage.json").read_text()),
    )
    problems = check_tests(suite, backlog)
    if problems:
        raise SystemExit("\n".join(problems))
    return suite


def run_lab(run_id, qa_folder):
    runs = LAB / "runs"
    if Path(run_id).name != run_id or not (runs / run_id / "run.json").is_file():
        raise SystemExit("Use the ID of a scope run in this lab's runs folder.")
    run = runs / run_id
    state = json.loads((run / "run.json").read_text())
    if not (state["demo"] and state["sandbox"] == "docker" and state["status"] == "waiting"
            and (state["pending"] or {}).get("gate") == "scope"):
        raise SystemExit("This exercise requires a scripted Docker run waiting at scope.")
    suite = read_qa(qa_folder, run) if qa_folder else None
    rounds = LAB / "rounds"
    if rounds.exists():
        raise SystemExit("This lab already contains a capture. Start a fresh lab to repeat it.")
    rounds.mkdir()
    answer = demo.answer
    real_runner = docker_runner()
    count = 0

    def scripted(role, prompt):
        return suite if role == "qa" and suite is not None else answer(role, prompt)

    def capture(workspace):
        nonlocal count
        count += 1
        snapshot = rounds / str(count)
        shutil.copytree(workspace, snapshot)
        result = real_runner(workspace)
        (snapshot / "pytest.log").write_text(result.log)
        report = {"passed": result.passed, "failed": result.failed, "skipped": result.skipped,
                  "passed_tests": sorted(result.passed_tests)}
        (snapshot / "result.json").write_text(json.dumps(report, indent=2) + "\n")
        print(f"Round {count}: {result.passed} passed, {result.failed} failed, {result.skipped} skipped", flush=True)
        return result

    with patch.object(demo, "answer", scripted), patch.object(cli, "docker_runner", return_value=capture):
        return cli.main(["--output", str(runs), "decide", run_id, "approve"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["approve"])
    parser.add_argument("run_id")
    parser.add_argument("--qa-lab", type=Path, help="use the tests and links from your completed chapter 4 lab")
    args = parser.parse_args()
    raise SystemExit(run_lab(args.run_id, args.qa_lab))
