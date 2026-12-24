"""Run the rendered lesson in disposable Bash workspaces using the public checkpoints."""

import argparse
import html
import os
from pathlib import Path
import re
import subprocess
import tempfile


def code_blocks(page):
    markup = page.read_text(encoding="utf-8")
    return [
        (language, html.unescape(body).rstrip())
        for language, body in re.findall(
            r'<pre><code class="language-([^"]+)">(.*?)</code></pre>', markup, re.S
        )
    ]


def previous_chapter(site, setup=None):
    page, = site.glob("04-*.html")
    blocks = code_blocks(page)
    # Use the same starting repo, real QA artefacts and completed exercise a learner has.
    steps = ([blocks[0][1]] if setup is None else setup) + [blocks[1][1], blocks[2][1]]
    for index in (3, 4):
        steps += ["set +e", blocks[index][1], "status=$?\nset -e\ntest \"$status\" -eq 1"]
    steps += [
        """cat >> "$lab/tests/test_promo_api.py" <<'LEARNER_TEST'\n\n"""
        + blocks[6][1] + "\nLEARNER_TEST",
        blocks[7][1],
        """previous_lab=$lab
find "$previous_lab" -type f -print0 | sort -z | xargs -0 sha256sum > "$evidence/prior.sha256"
unset lab""",
    ]
    return steps


def verify_rounds(lab, previous=None):
    import json

    first, second = (lab / "rounds" / str(i) for i in (1, 2))
    for folder, expected in ((first, (3, 1, 0)), (second, (4, 0, 0))):
        result = json.loads((folder / "result.json").read_text())
        observed = tuple(result[key] for key in ("passed", "failed", "skipped"))
        assert observed == expected, (folder, observed)
    red_log = (first / "pytest.log").read_text()
    assert "test_fresh5_applies_at_exactly_30" in red_log, red_log
    test = Path("tests/test_promo_api.py")
    assert (first / test).read_bytes() == (second / test).read_bytes()
    if previous:
        assert (first / test).read_bytes() == (previous / test).read_bytes()
    code = Path("src/promo.py")
    red, green = [(folder / code).read_text() for folder in (first, second)]
    assert "subtotal_cents > 3000" in red
    assert red.replace("subtotal_cents > 3000", "subtotal_cents >= 3000") == green
    print("Verified both real Docker results, unchanged tests, and the boundary repair.", flush=True)


def replay(site, route, follow_up=None, setup=None):
    page, = site.glob("05-*.html")
    blocks = [source for _, source in code_blocks(page)]
    steps = ["set -euo pipefail"]
    if route == "continuing":
        steps += previous_chapter(site, setup) + ["source .venv/bin/activate"]
    else:
        steps.append(blocks[0])
    steps += blocks[1:3]
    if route == "continuing":
        steps.append("{\n" + blocks[3] + '\n} <<< "$previous_lab/"')
    steps += blocks[4:6]
    steps += [blocks[7], blocks[8], """python - "$my_fix/src/promo.py" <<'EDIT'
import sys
from pathlib import Path
file = Path(sys.argv[1])
source = file.read_text()
assert source.count("subtotal_cents > 3000") == 1
file.write_text(source.replace("subtotal_cents > 3000", "subtotal_cents >= 3000"))
EDIT"""]
    steps += blocks[9:12]
    steps += [
        """saved_run="$repair/runs/$run_id/"
sha256sum "$repair/runs/$run_id/events.jsonl" > "$evidence/events.sha256"
unset repair run_id run_dir
source .venv/bin/activate""",
        blocks[12],
        'run_dir="$saved_run"',
        blocks[13],
        'sha256sum --check "$evidence/events.sha256"',
        'realpath "$repair" > "$evidence/lab"',
    ]
    if route == "continuing":
        steps += ['sha256sum --check "$evidence/prior.sha256"', 'realpath "$previous_lab" > "$evidence/qa"']
    with tempfile.TemporaryDirectory(prefix="scrum-learner-") as scratch:
        folder = Path(scratch)
        script = folder / "run.sh"
        script.write_text("\n".join(steps) + "\n")
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("AZURE_", "OPENAI_", "ANTHROPIC_", "OLLAMA_"))}
        env["evidence"] = scratch
        proc = subprocess.run(["bash", str(script)], cwd=folder, env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        print(proc.stdout, flush=True)
        proc.check_returncode()
        for expected in [*blocks[6].splitlines(), "My repair: 4 passed, 0 failed, 0 skipped",
                         "Same test file in both rounds.", "Now: waiting at release",
                         "Role: developer\nTests: 3 passed, 1 failed\nRole: developer\nTests: 4 passed, 0 failed",
                         "Your decision: release"]:
            assert expected in proc.stdout, expected
        assert proc.stdout.count("Your decision: release") >= 2
        prior = Path((folder / "qa").read_text().strip()) if route == "continuing" else None
        lab = Path((folder / "lab").read_text().strip())
        verify_rounds(lab, prior)
        print(f"Verified {route} learner route including recovery.", flush=True)
        if follow_up is not None:
            follow_up(lab, folder, env)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path, help="directory containing the rendered chapter pages")
    parser.add_argument("--route", choices=["fresh", "continuing", "both"], default="both")
    arguments = parser.parse_args()
    for choice in (["fresh", "continuing"] if arguments.route == "both" else [arguments.route]):
        replay(arguments.site, choice)
