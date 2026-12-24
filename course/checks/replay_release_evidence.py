"""Check that a release receipt rejects changes after testing.

Pass a captured, released run folder to exercise its evidence in a disposable copy.
With no argument, a small fixture exercises the same checker without Docker.
"""
import argparse
from contextlib import redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scrum_team.demo import answer


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def fixture(lab):
    run = lab / "runs/demo"
    data = run / "artefacts"
    suite = answer("qa", "")
    for role, name in (("qa","TestSuite"), ("business_analyst","Backlog"), ("reviewer","Review"), ("architect","Design")):
        write(data / f"{name}.json", answer(role, "").model_dump())
    write(run / "run.json", dict(demo=True, sandbox="docker", status="released", pending=None))
    names = [name for link in suite.coverage for name in link.test_functions]
    events = [dict(event="decision", gate="scope", action="approve", by="tester", comment="Start")]
    for i in (1, 2):
        implementation = answer("developer", "" if i == 1 else "feedback_to_address")
        round_dir = lab / f"rounds/{i}"
        for item in [*implementation.files, *suite.files]:
            target = round_dir / item.path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(item.content, encoding="utf-8")
        counts = dict(passed=i + 2, failed=2 - i, skipped=0)
        events.append(dict(event="tests", **counts))
        if i == 2:
            shutil.copytree(round_dir, run / "feature")
            write(data / "Implementation.json", implementation.model_dump())
        write(round_dir / "result.json", dict(**counts, passed_tests=names if i == 2 else
                                             [n for n in names if n != "test_fresh5_applies_at_exactly_30"]))
    events.extend([dict(event="decision", gate="release", action="approve", by="tester", comment="Accept"),
                   dict(event="finished", status="released", reason="")])
    (run / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
    return run


def verify(run):
    path = ROOT / "course/checkpoints/06/release_record.py"
    spec = importlib.util.spec_from_file_location("release_record", path)
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    original = run / "feature/src/promo.py"
    extra = original.with_name("unreviewed_module.py")
    saved = original.read_bytes()
    replacement = saved.replace(b"subtotal_cents >= 3000", b"subtotal_cents > 3000")
    assert replacement != saved and not extra.exists()
    for case in ("valid", "changed", "missing", "extra", "restored"):
        if case == "changed":
            original.write_bytes(replacement)
        elif case == "missing":
            original.unlink()
        elif case == "extra":
            original.write_bytes(saved)
            extra.write_text("# added after test run\n")
        elif case == "restored":
            extra.unlink()
        try:
            with redirect_stdout(io.StringIO()):
                checker.verify(run, "released")
        except SystemExit as e:
            if case in {"valid","restored"}:
                raise AssertionError(f"Valid evidence failed: {e}") from e
            print(f"Rejected {case} final source: {e}")
        else:
            if case not in {"valid","restored"}:
                raise AssertionError(f"Receipt accepted {case} final source")
            print(f"Accepted {case} final source")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("released_run", type=Path, nargs="?")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        lab = Path(tmp)
        if args.released_run:
            run = lab / "runs" / args.released_run.name
            shutil.copytree(args.released_run, run)
            shutil.copytree(args.released_run.parent.parent / "rounds", lab / "rounds")
        else:
            run = fixture(lab)
        verify(run)
