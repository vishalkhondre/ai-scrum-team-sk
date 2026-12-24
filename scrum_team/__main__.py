"""Command line: start a run, answer a gate, continue after a crash.

    python -m scrum_team run examples/promo_code_requirement.txt
    python -m scrum_team decide <run-id> approve
    python -m scrum_team decide <run-id> revise -m "Codes must be case-insensitive"
    python -m scrum_team continue <run-id>
"""

import argparse
import asyncio
import getpass
import json
import logging
import os
import shlex
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agent_framework import FileCheckpointStorage
from agent_framework.exceptions import AgentFrameworkException
from dotenv import load_dotenv

from .config import ConfigError, client_for
from .demo import DemoClient
from .models import Decision, Outcome
from .roles import build_team
from .sandbox import SandboxError, docker_runner, local_runner
from .workflow import WORKFLOW_NAME, BadOutput, BudgetExceeded, build_workflow
from .workspace import Workspace

OUTPUT = Path("output")
SETTINGS = ("demo", "sandbox", "max_rework", "token_budget")


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="scrum_team", description=__doc__.splitlines()[0])
    p.add_argument("--output", type=Path, default=OUTPUT, help="folder that holds all runs")
    sub = p.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="start a run from a requirement file")
    run.add_argument("requirement", type=Path)
    run.add_argument("--demo", action="store_true", help="scripted agents: no model, key or cost")
    run.add_argument("--sandbox", choices=["docker", "local"], default="docker",
                     help="local runs generated code directly on this machine, without isolation")  # fmt: skip
    run.add_argument("--max-rework", type=int, default=3, help="rework rounds before asking a human")
    run.add_argument("--token-budget", type=int, default=500_000)

    decide = sub.add_parser("decide", help="answer the gate a run is waiting at")
    decide.add_argument("run_id")
    decide.add_argument("action", choices=["approve", "revise", "fix-tests", "stop"])
    decide.add_argument("-m", "--message", default="", help="feedback for the team")

    cont = sub.add_parser("continue", help="pick up a run that crashed or ran out of budget")
    cont.add_argument("run_id")
    cont.add_argument("--token-budget", type=int)
    return p.parse_args(argv)


def printable(text: str) -> str:
    """Model text must not be able to redraw the terminal at an approval prompt."""
    return "".join(c for c in text if c in "\n\t" or c.isprintable())


def command(ws: Workspace, verb: str, *args: str) -> str:
    where = [] if ws.root.parent == OUTPUT else ["--output", str(ws.root.parent)]
    return shlex.join(["python", "-m", "scrum_team", *where, verb, ws.root.name, *args])


@contextmanager
def locked(ws: Workspace) -> Iterator[bool]:
    """One process per run. The OS drops the lock if the process dies."""
    with (ws.root / "lock").open("a+") as f:
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
        else:
            yield True


def enable_tracing() -> None:
    if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT") or os.getenv("ENABLE_CONSOLE_EXPORTERS"):
        from agent_framework.observability import configure_otel_providers

        configure_otel_providers(service_name="scrum-team")


class WorkflowStalled(Exception):
    pass


async def advance(ws: Workspace, run: dict[str, Any], **kwargs: Any) -> int:
    """Run until the workflow finishes or waits for a human, then save what it is waiting for."""
    storage = FileCheckpointStorage(ws.checkpoint_dir)
    workflow = build_workflow(
        build_team(DemoClient if run["demo"] else client_for),
        ws,
        docker_runner() if run["sandbox"] == "docker" else local_runner(),
        storage,
        run["max_rework"],
        run["token_budget"],
    )
    if "message" not in kwargs:
        latest = await storage.get_latest(workflow_name=WORKFLOW_NAME)
        if latest is None:
            print("Nothing to continue: the run stopped before its first checkpoint. Start it again.")
            return 1
        kwargs["checkpoint_id"] = latest.checkpoint_id

    outcome: Outcome | None = None
    run["pending"] = None
    async for event in workflow.run(stream=True, **kwargs):
        if event.type == "executor_invoked":
            print(f"  {event.executor_id} ...", flush=True)
        elif event.type == "request_info":
            run["pending"] = {"id": event.request_id, **vars(event.data)}
        elif event.type == "output":
            outcome = event.data

    if not outcome and not run["pending"]:  # nothing left to do: it finished, but we crashed before saving that
        latest = await storage.get_latest(workflow_name=WORKFLOW_NAME)
        outcome = Outcome(*latest.state["outcome"]) if latest and "outcome" in latest.state else None
        if not outcome:
            raise WorkflowStalled("The workflow ended without a result.")
    run["status"] = outcome.status if outcome else "waiting"
    ws.save_run(run)
    if outcome:
        ws.log("finished", status=outcome.status, reason=outcome.reason)
        print(f"\nRun {ws.root.name}: {outcome.status}. {printable(outcome.reason)}".rstrip())
        print(f"Code and tests: {ws.code_dir}")
    else:
        show_pending(ws, run)
    return 0


async def still_pending(ws: Workspace, pending: dict[str, Any] | None) -> dict[str, Any] | None:
    """run.json can be stale after a crash; the latest checkpoint decides whether a gate is open."""
    latest = await FileCheckpointStorage(ws.checkpoint_dir).get_latest(workflow_name=WORKFLOW_NAME)
    return pending if pending and latest and pending["id"] in latest.pending_request_info_events else None


def show_pending(ws: Workspace, run: dict[str, Any]) -> None:
    pending = run["pending"]
    print(f"\n=== Your decision: {pending['gate']} ===\n{printable(pending['summary'])}\n")
    print(f"Files: {ws.root}\nAnswer with one of {', '.join(pending['allowed'])}, for example:")
    example = pending["allowed"][0]
    message = [] if example in ("approve", "stop") else ["-m", "what to change"]
    print(f"  {command(ws, 'decide', example, *message)}")


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    args = parse_args(argv)
    requirement = ""
    if args.command == "run":
        try:
            requirement = args.requirement.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeDecodeError) as e:
            print(f"Cannot read {args.requirement}: {e}", file=sys.stderr)
            return 1
        if not requirement:
            print(f"{args.requirement} is empty.", file=sys.stderr)
            return 1
        ws = Workspace(args.output / datetime.now(UTC).strftime("%Y%m%d-%H%M%S-%f"))
        print(f"Run {ws.root.name}")
    else:
        root = args.output / args.run_id
        if not (root / "run.json").is_file():
            print(f"No run {args.run_id} in {args.output}.", file=sys.stderr)
            return 1
        ws = Workspace(root)
    with locked(ws) as mine:
        if not mine:
            print("Another process is working on this run.", file=sys.stderr)
            return 1
        return execute(args, ws, requirement)


def execute(args: argparse.Namespace, ws: Workspace, requirement: str) -> int:
    kwargs: dict[str, Any] = {}
    message = ""
    if args.command == "run":
        run = {k: getattr(args, k) for k in SETTINGS} | {"status": "running", "pending": None}
        kwargs["message"] = requirement
    else:
        run = json.loads((ws.root / "run.json").read_text(encoding="utf-8"))
        pending = run["pending"] = asyncio.run(still_pending(ws, run["pending"]))
        if args.command == "continue" and args.token_budget:
            run["token_budget"] = args.token_budget
            ws.save_run(run)
        if args.command == "decide":
            if not pending:
                print(f"This run is not waiting for a decision (status: {run['status']}).", file=sys.stderr)
                return 1
            if args.action not in pending["allowed"]:
                print(f"This gate accepts: {', '.join(pending['allowed'])}.", file=sys.stderr)
                return 1
            if args.action in ("revise", "fix-tests") and not args.message:
                print("Say what to change with -m.", file=sys.stderr)
                return 1
            message = args.message.encode("utf-8", "replace").decode("utf-8")
            kwargs["responses"] = {pending["id"]: Decision(args.action, message, getpass.getuser())}
        elif pending:
            show_pending(ws, run)
            return 0
        elif run["status"] in ("released", "stopped"):
            print(f"This run already finished: {run['status']}.")
            return 0

    asked = run["pending"]
    if run["sandbox"] == "local":
        print("Warning: --sandbox local runs generated code on this machine without isolation.")
    try:
        enable_tracing()
        ws.save_run(run | {"status": "running"})
        return asyncio.run(advance(ws, run, **kwargs))
    except (ConfigError, SandboxError, BudgetExceeded, BadOutput, WorkflowStalled,
            AgentFrameworkException, OSError) as e:  # fmt: skip
        # If the failure came before the next checkpoint, the gate is still open and can be answered again.
        run |= {"status": "failed", "pending": asyncio.run(still_pending(ws, asked))}
        ws.save_run(run)
        ws.log("error", type=type(e).__name__, message=str(e))
        print(f"\n{type(e).__name__}: {printable(str(e))}", file=sys.stderr)
        if run["pending"]:
            again = command(ws, "decide", args.action, *(["-m", message] if message else []))
        else:
            again = command(ws, "continue")
        print(f"Fix the cause, then: {again}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    logging.getLogger("agent_framework").setLevel(logging.ERROR)
    sys.exit(main())
