"""Follow the rendered release lesson from scratch and after chapters 4 and 5."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

from learner_chapter_5 import code_blocks, replay as chapter_five


def prior_files(lab):
    folders = [lab / "rounds", *lab.glob("my-fix.*"), *lab.parent.glob("qa-practice.*")]
    return {p: hashlib.sha256(p.read_bytes()).hexdigest()
            for folder in folders for p in folder.rglob("*") if p.is_file()}


def run_shell(commands, folder, env):
    script = "set -eu -o pipefail\n" + "\n".join(commands)
    result = subprocess.run(["bash", "-c", script], cwd=folder, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    print(result.stdout, flush=True)
    result.check_returncode()
    return result.stdout


def finish(blocks, folder, env, previous=None):
    if previous:
        run, = (previous / "runs").iterdir()
        env = dict(env, selected=str(run.relative_to(folder)) + "/")
        steps = ['{\n' + blocks[0] + '\n} <<< "$selected"']
        unchanged = prior_files(previous)
    else:
        steps = blocks[1:4]
    steps += [blocks[4], blocks[6], blocks[7], "set +e", blocks[8],
              'status=$?\nset -e\ntest "$status" -eq 1', blocks[9], blocks[10]]
    steps += ['selected="$run_dir/"', 'unset repair run_id run_dir receipt_dir',
              '{\n' + blocks[0] + '\n} <<< "$selected"', blocks[4],
              'realpath "$run_dir" > "$evidence/final-run"']
    out = run_shell(steps, folder, env)
    for expected in ["Release has not been recorded. Status: waiting.", "scope | approve |",
                     "release | approve |", "Four criteria have passing tests. Workflow status: released."]:
        assert expected in out, expected
    assert out.count("This run already finished: released.") == 2
    final_run = Path((Path(env["evidence"]) / "final-run").read_text().strip())
    state = json.loads((final_run / "run.json").read_text())
    events = [json.loads(line) for line in (final_run / "events.jsonl").read_text().splitlines()]
    assert state["status"] == "released" and state["pending"] is None
    assert (events[-2]["gate"], events[-2]["action"], events[-1]["status"]) == ("release", "approve", "released")
    assert events[-2]["comment"] in blocks[9] and events[-2]["by"]
    if previous:
        assert final_run == run and prior_files(previous) == unchanged
    print("Verified release decision, saved comment, recovered final run and previous work.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    parser.add_argument("--route", choices=["fresh", "continuing", "both"], default="both")
    args = parser.parse_args()
    page, = args.site.glob("06-*.html")
    blocks = [code for _, code in code_blocks(page)]
    if args.route in ("fresh", "both"):
        with tempfile.TemporaryDirectory(prefix="scrum-fresh-release-") as scratch:
            env = {k: v for k, v in os.environ.items()
                   if not k.startswith(("AZURE_", "OPENAI_", "ANTHROPIC_", "OLLAMA_"))}
            env["evidence"] = scratch
            finish(blocks, Path(scratch), env)
    if args.route in ("continuing", "both"):
        chapter_five(args.site, "continuing",
                     lambda lab, scratch, env: finish(blocks, lab.parent, env, lab))
