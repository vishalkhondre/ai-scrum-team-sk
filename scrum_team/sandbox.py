"""Run the generated tests. Generated code is untrusted, so Docker is the default."""

import os
import secrets
import signal
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

IMAGE = "scrum-team-sandbox"
PYTEST = "python -m pytest tests -q -p no:cacheprovider --tb=short"
MAX_LOG = 12_000


class SandboxError(Exception):
    """The sandbox itself is unusable. Not a test failure: the developer cannot fix it."""


@dataclass
class TestResult:
    __test__ = False

    passed: int
    failed: int
    skipped: int
    log: str
    passed_tests: set[str] = field(default_factory=set)  # function names, without parameters

    @property
    def ok(self) -> bool:
        return self.passed > 0 and self.failed == 0 and self.skipped == 0


Runner = Callable[[Path], TestResult]


def _parse(xml: str, log: str, exit_code: int) -> TestResult:
    """A pass needs both a clean report and exit code 0; either one alone is easy to get by accident.

    This is not proof against hostile code: tests import it into the pytest process, so it could
    forge both. The code reviewer and the person at the release gate are the check for that.
    """
    log = log[-MAX_LOG:]
    try:
        suites = list(ET.fromstring(xml.strip()).iter("testsuite"))
    except ET.ParseError:
        return TestResult(0, 1, 0, log + "\n[no test report: the test process ended early]")
    total, bad, skipped = (
        sum(int(s.get(k, 0)) for s in suites for k in keys)
        for keys in (("tests",), ("failures", "errors"), ("skipped",))
    )
    if total == 0:
        return TestResult(0, 1, 0, log + "\n[no tests were collected]")
    if exit_code and not bad:
        return TestResult(0, 1, skipped, log + f"\n[the report is clean but pytest exited with {exit_code}]")
    names = {
        c.get("name", "").split("[")[0]
        for s in suites
        for c in s.iter("testcase")
        if not {child.tag for child in c} & {"failure", "error", "skipped"}
    }
    return TestResult(max(total - bad - skipped, 0), bad, skipped, log, names)


def docker_runner(timeout: int = 120) -> Runner:
    """No network, no secrets, read-only code, unprivileged user, capped CPU, memory and processes."""

    def run(workspace: Path) -> TestResult:
        name, mark = f"scrum-{secrets.token_hex(6)}", secrets.token_hex(16)
        script = (
            f"timeout -k 5 {timeout} {PYTEST} --junitxml=/tmp/report.xml > /tmp/log 2>&1; code=$?; "
            f"tail -c {MAX_LOG} /tmp/log; echo; echo {mark} $code; head -c 5000000 /tmp/report.xml"
        )
        cmd = [
            "docker", "run", "--rm", "--name", name, "--network", "none", "--read-only",
            "--tmpfs", "/tmp:size=64m", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--pids-limit", "128", "--memory", "512m", "--cpus", "1", "--user", "65534:65534",
            "-e", "PYTHONPATH=/work/src", "-e", "PYTHONDONTWRITEBYTECODE=1",
            "-v", f"{workspace.resolve()}:/work:ro", "-w", "/work", IMAGE, "sh", "-c", script,
        ]  # fmt: skip
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout + 30)
        except FileNotFoundError:
            raise SandboxError("Docker is not installed. Install it or use --sandbox local.") from None
        except subprocess.TimeoutExpired:
            subprocess.run(["docker", "kill", name], capture_output=True)
            return TestResult(0, 1, 0, f"[timed out after {timeout}s]")
        if mark not in p.stdout:
            if p.returncode in (125, 126, 127):
                raise SandboxError(
                    f"Could not start the sandbox. Is Docker running, and did you run "
                    f"`docker build -t {IMAGE} sandbox`?\n{p.stderr.strip()[-600:]}"
                )
            return TestResult(0, 1, 0, "[the sandbox was killed, probably out of memory]")
        log, rest = p.stdout.split(mark, 1)
        code, _, xml = rest.partition("\n")
        code = code.strip()
        return _parse(xml, log, int(code) if code.isdecimal() else 1)

    return run


def local_runner(timeout: int = 120) -> Runner:
    """A plain subprocess. NOT a sandbox: the code can read your files and use the network."""

    def run(workspace: Path) -> TestResult:
        with tempfile.TemporaryDirectory() as tmp:
            report, log = Path(tmp, "report.xml"), Path(tmp, "log")
            env = {
                "PATH": os.environ.get("PATH", ""), "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
                "HOME": tmp, "PYTHONPATH": str(workspace.resolve() / "src"), "PYTHONDONTWRITEBYTECODE": "1",
            }  # fmt: skip
            cmd = [sys.executable, *PYTEST.split()[1:], f"--junitxml={report}", "--rootdir=."]
            with log.open("wb") as out:
                p = subprocess.Popen(
                    cmd, cwd=workspace, env=env, stdout=out, stderr=subprocess.STDOUT,
                    start_new_session=True,
                )  # fmt: skip
                try:
                    p.wait(timeout)
                except subprocess.TimeoutExpired:
                    os.killpg(p.pid, signal.SIGKILL) if hasattr(os, "killpg") else p.kill()
                    p.wait()
                    return TestResult(0, 1, 0, f"[timed out after {timeout}s]")
            xml = report.read_text(errors="replace") if report.exists() else ""
            return _parse(xml, log.read_text(errors="replace"), p.returncode)

    return run
