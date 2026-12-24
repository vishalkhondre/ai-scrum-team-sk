"""One folder per run: artefacts for people, code for the sandbox, and an append-only event log."""

import json
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel


class Workspace:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.code_dir = root / "feature"
        self.artefact_dir = root / "artefacts"
        self.checkpoint_dir = root / "checkpoints"
        self.artefact_dir.mkdir(parents=True, exist_ok=True)

    def write_artefact(self, value: BaseModel) -> None:
        (self.artefact_dir / f"{type(value).__name__}.json").write_text(
            value.model_dump_json(indent=2), encoding="utf-8"
        )

    def write_code(self, code: dict[str, str], tests: dict[str, str]) -> None:
        """Rebuild the folder from workflow state. Paths were checked in checks.py."""
        shutil.rmtree(self.code_dir, ignore_errors=True)
        for path, content in (code | tests).items():
            target = self.code_dir / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        for p in (self.code_dir, *self.code_dir.rglob("*")):  # the sandbox user must be able to read it
            p.chmod(0o755 if p.is_dir() else 0o644)

    def tokens_used(self) -> int:
        """Counted from the log, not workflow state: a failed step's state is rolled back, its cost is not."""
        total = 0
        for line in self._read_log().split(b"\n"):
            try:
                total += json.loads(line).get("tokens", 0)
            except ValueError:  # blank, or cut off by a crash
                continue
        return total

    def _read_log(self) -> bytes:
        log = self.root / "events.jsonl"
        return log.read_bytes() if log.exists() else b""

    def save_run(self, run: dict[str, Any]) -> None:
        """Written to a temporary file first, so a crash never leaves half a run.json."""
        tmp = self.root / "run.json.tmp"
        tmp.write_text(json.dumps(run, indent=2), encoding="utf-8")
        tmp.replace(self.root / "run.json")

    def log(self, event: str, **details: Any) -> None:
        line = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "event": event, **details}
        log = self._read_log()
        with (self.root / "events.jsonl").open("a", encoding="utf-8", newline="\n") as f:
            f.write("" if not log or log.endswith(b"\n") else "\n")  # after a crash mid-line
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
