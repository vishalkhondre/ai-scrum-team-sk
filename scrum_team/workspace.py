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

    def log(self, event: str, **details: Any) -> None:
        line = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "event": event, **details}
        with (self.root / "events.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
