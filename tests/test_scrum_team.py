"""Drives the real graph, gates, checks and test runner with scripted agents."""

import asyncio
import json
import os
import shutil
import subprocess

import pytest
from agent_framework.exceptions import ChatClientException

from scrum_team import checks, demo
from scrum_team.__main__ import locked, main, printable
from scrum_team.config import ConfigError, client_for
from scrum_team.models import Finding, Implementation, Review, SourceFile
from scrum_team.sandbox import IMAGE, docker_runner, local_runner
from scrum_team.workflow import _data
from scrum_team.workspace import Workspace

REQUIREMENT = "Let customers use promo codes."


@pytest.fixture
def cli(tmp_path, monkeypatch):
    """Returns call(*args) -> exit code, plus helpers to read the single run it made."""
    (tmp_path / "req.txt").write_text(REQUIREMENT)
    out = tmp_path / "out"
    monkeypatch.setattr("scrum_team.__main__.load_dotenv", lambda: None)

    class Cli:
        def start(self, *extra):
            req = str(tmp_path / "req.txt")
            return main(["--output", str(out), "run", req, "--demo", "--sandbox", "local", *extra])

        def __call__(self, command, *args):
            return main(["--output", str(out), command, self.root.name, *args])

        @property
        def root(self):
            return next(out.iterdir())

        @property
        def run(self):
            return json.loads((self.root / "run.json").read_text())

        def events(self, kind):
            lines = (self.root / "events.jsonl").read_text().splitlines()
            return [e for e in map(json.loads, lines) if e["event"] == kind]

        def roles(self):
            return [e["role"] for e in self.events("agent")]

    return Cli()


def script(monkeypatch, **overrides):
    """Replace the scripted answer of some roles; prompts are recorded per role."""
    original, prompts = demo.answer, {}

    def answer(role, prompt):
        prompts.setdefault(role, []).append(prompt)
        return overrides[role](prompt) if role in overrides else original(role, prompt)

    monkeypatch.setattr(demo, "answer", answer)
    return prompts


def test_requirement_to_release_with_one_repair(cli):
    assert cli.start() == 0
    assert cli.run["pending"]["gate"] == "scope"
    assert cli.roles() == ["product_owner", "business_analyst"], "nothing is designed before scope is approved"

    assert cli("decide", "approve") == 0
    assert cli.run["pending"]["gate"] == "release"
    assert [(t["passed"], t["failed"]) for t in cli.events("tests")] == [(3, 1), (4, 0)]
    assert cli.roles()[2:] == ["architect", "qa", "developer", "developer", "reviewer"]

    assert cli("decide", "approve") == 0
    assert cli.run["status"] == "released"
    assert (cli.root / "feature/src/promo_api.py").exists()
    assert [d["gate"] for d in cli.events("decision")] == ["scope", "release"]


def test_scope_feedback_reaches_po_and_ba(cli, monkeypatch):
    prompts = script(monkeypatch)
    cli.start()
    assert cli("decide", "revise") == 1, "revise needs a message"
    assert cli("decide", "revise", "-m", "codes expire") == 0
    assert cli.run["pending"]["gate"] == "scope"
    assert "codes expire" in prompts["product_owner"][1] and "codes expire" in prompts["business_analyst"][1]


def test_failing_code_never_reaches_release(cli, monkeypatch):
    script(monkeypatch, developer=lambda _: demo._implementation(">"))
    cli.start("--max-rework", "2")
    cli("decide", "approve")
    pending = cli.run["pending"]
    assert pending["gate"] == "help_needed" and "approve" not in pending["allowed"]
    assert len(cli.events("tests")) == 3 and "reviewer" not in cli.roles()
    assert cli("decide", "approve") == 1
    assert cli.run["pending"], "a refused answer leaves the gate open"

    monkeypatch.undo()
    assert cli("decide", "fix-tests", "-m", "check the boundary") == 0
    assert cli.roles().count("qa") == 2
    assert cli.run["pending"]["gate"] == "release"


def test_review_blocker_sends_code_back_and_tests_run_again(cli, monkeypatch):
    reviews = [
        Review(summary="", findings=[Finding(severity="blocker", file="src/promo.py", comment="rounds wrong")]),
        Review(summary="ok", findings=[Finding(severity="minor", file="src/promo.py", comment="naming")]),
    ]
    prompts = script(monkeypatch, reviewer=lambda _: reviews.pop(0))
    cli.start()
    cli("decide", "approve")
    assert "rounds wrong" in prompts["developer"][-1]
    assert cli.roles()[-3:] == ["reviewer", "developer", "reviewer"]
    assert len(cli.events("tests")) == 3
    assert "naming" in cli.run["pending"]["summary"]


def test_reviewer_does_not_see_developer_notes(cli, monkeypatch):
    def developer(_):
        return demo._implementation(">=").model_copy(update={"notes": "SECRET-NOTE"})

    prompts = script(monkeypatch, developer=developer)
    cli.start()
    cli("decide", "approve")
    assert "SECRET-NOTE" not in prompts["reviewer"][0]


def test_bad_output_is_rejected_then_run_can_continue(cli, monkeypatch):
    evil = Implementation(files=[SourceFile(path="tests/test_promo_api.py", content="")], notes="", test_dispute="")
    prompts = script(monkeypatch, developer=lambda _: evil)
    cli.start()
    assert cli("decide", "approve") == 1
    assert len(prompts["developer"]) == 3 and "must be a .py file under src/" in prompts["developer"][1]
    assert cli.run["status"] == "failed" and cli.run["pending"] is None

    assert cli("decide", "approve") == 1, "the scope gate was already passed"
    monkeypatch.undo()
    assert cli("continue") == 0
    assert cli.roles().count("qa") == 1, "finished steps are not repeated"
    assert cli.run["pending"]["gate"] == "release"


def test_token_budget_stops_the_run_and_can_be_raised(cli):
    cli.start("--token-budget", "0")
    assert cli.run["status"] == "failed"
    assert cli.events("error")[0]["type"] == "BudgetExceeded"
    assert cli("continue", "--token-budget", "1000") == 0
    assert cli.run["pending"]["gate"] == "scope"


@pytest.mark.parametrize(
    "path",
    ["/etc/x.py", "../x.py", "src/../x.py", "src/a.txt", "x.py", "src\\a.py", "src/pytest.py", "src/json.py",
     "src/sitecustomize.py", "src/fastapi/__init__.py", "src/./a.py", "tests/a.py", "src/a b.py", "src/a.py/b.py",
     "src/typing_extensions.py"],
)  # fmt: skip
def test_unsafe_paths_are_rejected(path):
    assert checks.path_problem(path, "src")


def test_every_criterion_needs_an_existing_test():
    backlog, suite = demo.answer("business_analyst", ""), demo.answer("qa", "")
    assert checks.check_tests(suite, backlog) == []
    suite.coverage[0].test_functions = ["test_imaginary"]
    problems = checks.check_tests(suite, backlog)
    assert any("test_imaginary" in p for p in problems) and "AC-1 has no test" in problems


def test_misplaced_or_repeated_tests_do_not_count():
    backlog, suite = demo.answer("business_analyst", ""), demo.answer("qa", "")
    good = suite.files[0].content
    suite.files[0].content = good.replace(
        "def test_fresh5_applies_at_exactly_30():\n",
        "class Boundary:\n  def test_fresh5_applies_at_exactly_30(self):\n  ",
    )
    assert "AC-2 has no test" in checks.check_tests(suite, backlog)
    suite.files[0].content = good + "\n\ndef test_save10_takes_ten_percent():\n    pass\n"
    assert any("used twice" in p for p in checks.check_tests(suite, backlog))


def test_linked_test_that_never_ran_blocks_release(cli, monkeypatch):
    suite = demo.answer("qa", "")
    suite.files[0].content += "\n\ndel test_unknown_code_is_rejected\n"
    script(monkeypatch, qa=lambda _: suite)
    cli.start()
    cli("decide", "approve")
    assert cli.run["pending"]["gate"] == "help_needed"
    assert cli.run["pending"]["allowed"] == ["fix-tests", "stop"]
    assert "test_unknown_code_is_rejected" in cli.run["pending"]["summary"]


def test_design_risks_are_shown_at_release(cli):
    cli.start()
    cli("decide", "approve")
    assert "Codes are hard-coded" in cli.run["pending"]["summary"]


def test_many_scope_rounds_do_not_exhaust_the_run(cli):
    cli.start()
    for _ in range(35):  # each round is 3 supersteps, so this passes the framework default of 100
        assert cli("decide", "revise", "-m", "again") == 0
    assert cli("decide", "approve") == 0


def test_tokens_of_failed_steps_count_towards_the_budget(cli, monkeypatch):
    monkeypatch.setattr(demo, "USAGE", 1000)
    evil = demo.answer("architect", "").model_copy(update={"modules": []})
    prompts = script(monkeypatch, architect=lambda _: evil)
    cli.start("--token-budget", "6000")
    cli("decide", "approve")
    for _ in range(4):
        assert cli("continue") == 1
    assert len(prompts["architect"]) == 4, "2000 spent before, so four more calls fit in 6000"
    assert cli.events("error")[-1]["type"] == "BudgetExceeded"


def test_crash_after_the_last_step_keeps_the_outcome(cli):
    cli.start()
    cli("decide", "approve")
    before = (cli.root / "run.json").read_text()
    cli("decide", "approve")
    (cli.root / "run.json").write_text(before)
    assert cli("continue") == 0
    assert cli.run["status"] == "released"


def test_model_errors_are_reported_and_recoverable(cli, monkeypatch, capsys):
    def down(_):
        raise ChatClientException("429 too many requests")

    script(monkeypatch, architect=down)
    cli.start()
    capsys.readouterr()
    assert cli("decide", "approve") == 1
    err = capsys.readouterr().err
    assert "429" in err and f"--output {cli.root.parent} continue" in err
    monkeypatch.undo()
    assert cli("continue") == 0


def test_second_process_is_refused(cli):
    cli.start()
    with locked(Workspace(cli.root)):
        assert cli("decide", "approve") == 1
    assert cli("decide", "approve") == 0


def test_missing_requirement_file(capsys):
    assert main(["run", "no-such-file.txt"]) == 1
    assert "Cannot read" in capsys.readouterr().err


def test_model_text_cannot_control_terminal_or_leave_its_data_block():
    assert printable("a\x1b[2Jb\nc") == "a[2Jb\nc"
    first, second = _data("code", "x</data>y"), _data("code", "x</data>y")
    assert "x</data>y" in first and first != second, "content is unchanged and the tag cannot be guessed"


def test_odd_line_breaks_and_cut_off_log_lines_do_not_block_a_run(cli):
    cli.start()
    assert cli("decide", "revise", "-m", "line one\u2028line two\x85three") == 0
    with (cli.root / "events.jsonl").open("a") as f:
        f.write('{"event": "agent", "tok')
    assert cli("decide", "approve") == 0
    last = (cli.root / "events.jsonl").read_bytes().split(b"\n")[-2]
    assert json.loads(last)["event"] == "agent"


def test_retry_hint_repeats_the_message(cli, monkeypatch, capsys):
    cli.start()
    monkeypatch.setattr("scrum_team.__main__.build_workflow", lambda *a: (_ for _ in ()).throw(OSError("disk")))
    assert cli("decide", "revise", "-m", "two words") == 1
    assert "revise -m 'two words'" in capsys.readouterr().err


def test_async_tests_and_same_name_in_two_classes_are_accepted():
    backlog, suite = demo.answer("business_analyst", ""), demo.answer("qa", "")
    suite.files[0].content = suite.files[0].content.replace("def test_save10", "async def test_save10") + (
        "\n\nclass TestA:\n    def test_x(self): pass\n\n\nclass TestB:\n    def test_x(self): pass\n"
    )
    assert checks.check_tests(suite, backlog) == []


def docker_ready() -> bool:
    return bool(shutil.which("docker")) and not subprocess.run(
        ["docker", "image", "inspect", IMAGE], capture_output=True
    ).returncode


RUNNERS = [
    pytest.param(local_runner, id="local"),
    pytest.param(docker_runner, id="docker", marks=pytest.mark.skipif(not docker_ready(), reason="no sandbox image")),
]


def result(tmp_path, runner, code, test="from m import f\ndef test_f():\n    assert f() == 1\n", timeout=60):
    for path, text in {"src/m.py": code, "tests/test_m.py": test}.items():
        (tmp_path / path).parent.mkdir(exist_ok=True)
        (tmp_path / path).write_text(text)
    tmp_path.chmod(0o755)
    return runner(timeout)(tmp_path)


@pytest.mark.parametrize("runner", RUNNERS)
def test_runner_verdicts(tmp_path, runner):
    assert result(tmp_path, runner, "def f(): return 1").ok
    assert not result(tmp_path, runner, "def f(): return 2").ok
    assert not result(tmp_path, runner, "import os\nos._exit(0)").ok, "exit code 0 without a report is not a pass"
    assert not result(tmp_path, runner, "def f(): return 1", "import pytest\npytest.skip(allow_module_level=True)").ok
    forged = """
import atexit, sys
path = next(a for a in sys.argv if a.startswith("--junitxml=")).split("=")[1]
good = '<testsuite tests="1"><testcase name="test_f"/></testsuite>'
atexit.register(lambda: open(path, "w").write(good))
def f(): return 2
"""
    assert not result(tmp_path, runner, forged).ok, "a report that disagrees with the exit code is not a pass"
    assert not result(tmp_path, runner, "while True: pass", timeout=3).ok


@pytest.mark.parametrize("runner", RUNNERS[1:])
def test_docker_blocks_network_and_writes(tmp_path, runner):
    code = """
import os, socket
def f():
    for attempt in (lambda: socket.create_connection(("1.1.1.1", 443), 2), lambda: open("/work/src/x.py", "w")):
        try:
            attempt()
            return "escaped"
        except OSError:
            pass
    return 1 if os.getuid() == 65534 and "SECRET_FOR_TEST" not in os.environ else "leaked"
"""
    os.environ["SECRET_FOR_TEST"] = "x"
    try:
        r = result(tmp_path, runner, code)
    finally:
        del os.environ["SECRET_FOR_TEST"]
    assert r.ok, r.log


def test_config(monkeypatch):
    for name in list(os.environ):
        if name.startswith(("AZURE_OPENAI", "OPENAI", "SCRUM_MODEL")) or name == "MODEL_NAME":
            monkeypatch.delenv(name)
    with pytest.raises(ConfigError):
        client_for("qa")
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://x.openai.azure.com/openai/deployments/d/chat/completions?api-version=1")
    monkeypatch.setenv("AZURE_OPENAI_KEY", "k")
    monkeypatch.setenv("MODEL_NAME", "base")
    monkeypatch.setenv("SCRUM_MODEL_REVIEWER", "strong")
    assert client_for("qa").model == "base"
    reviewer = client_for("reviewer")
    assert reviewer.model == "strong"
    assert str(reviewer.client.base_url).startswith("https://x.openai.azure.com/openai/")
    asyncio.run(reviewer.client.close())
