"""Drives the real graph, gates, checks and test runner with scripted agents."""

import asyncio
import json
import os
import shutil
import subprocess

import pytest

from scrum_team import checks, demo
from scrum_team.__main__ import main
from scrum_team.config import ConfigError, client_for
from scrum_team.models import Finding, Implementation, Review, SourceFile
from scrum_team.sandbox import IMAGE, docker_runner, local_runner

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
     "src/sitecustomize.py", "src/fastapi/__init__.py", "src/./a.py", "tests/a.py", "src/a b.py"],
)  # fmt: skip
def test_unsafe_paths_are_rejected(path):
    assert checks.path_problem(path, "src")


def test_every_criterion_needs_an_existing_test():
    backlog, suite = demo.answer("business_analyst", ""), demo.answer("qa", "")
    assert checks.check_tests(suite, backlog) == []
    suite.coverage[0].test_functions = ["test_imaginary"]
    problems = checks.check_tests(suite, backlog)
    assert any("test_imaginary" in p for p in problems) and "AC-1 has no test" in problems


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
