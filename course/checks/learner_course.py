"""Follow all six rendered chapters in one new repository and Python environment."""

import argparse
from pathlib import Path
import subprocess

from learner_chapter_5 import code_blocks, replay
from learner_chapter_6 import finish


def blocks(site, chapter):
    page, = site.glob(f"{chapter:02}-*.html")
    return [source for _, source in code_blocks(page)]


def write_example(name, source):
    return f"cat > {name} <<'LEARNER_SOURCE'\n{source}\nLEARNER_SOURCE"


def expected_failure(command, message):
    return f"""if {command} > "$evidence/red.log" 2>&1; then exit 1; else status=$?; fi
cat "$evidence/red.log"
test "$status" -eq 1
grep -F -- "{message}" "$evidence/red.log" """


def opening(site):
    one, two, three = [blocks(site, n) for n in (1, 2, 3)]
    identity = """test "$(pwd -P)" = "$original_repo"
test "$(python -c 'import sys;print(sys.prefix)')" = "$original_env"
test "$(git rev-parse HEAD)" = "$original_commit" """
    select = '{\n' + one[4] + '\n} <<< "${first_run}/"'
    steps = [
        one[0],
        """original_repo=$(pwd -P)
original_env=$(python -c 'import sys;print(sys.prefix)')
original_commit=$(git rev-parse HEAD)
printf '%s\\n' "$original_repo" "$original_env" "$original_commit" > "$evidence/identity" """,
        one[1], one[2], 'folders=(preview/*/run.json); first_run=$(dirname "${folders[0]}")',
        select, *one[5:8], one[2], 'test "$(ls -d preview/*/ | wc -l)" -eq 2',
        'source .venv/bin/activate', identity, two[1], write_example('test_handoff.py', two[2]),
        write_example('handoff.py', two[3]), expected_failure(two[4], 'AssertionError'),
        write_example('handoff.py', two[5]), two[6], two[8],
        'cmp handoff.py ../scrum-handoff-recovery/handoff.py',
        'cmp test_handoff.py ../scrum-handoff-recovery/test_handoff.py',
        'source .venv/bin/activate', identity, three[1], three[2],
        expected_failure('python -m scrum_team --output "$lab" decide "$run_id" revise',
                         'Say what to change with -m.'),
        three[3], three[4], write_example('test_scope_approval.py', three[6]),
        expected_failure(three[7], 'AssertionError'),
    ]
    red_line, = [line for line in three[6].splitlines() if 'result = main(' in line]
    steps += [
        write_example('test_scope_approval.py', three[6].replace(red_line, three[8])),
        three[7], 'unset lab run_dir run_id\nrun_dir=$(ls -d scope-practice.*/*/)\n'
        'lab=$(dirname "$run_dir"); run_id=$(basename "$run_dir")',
        three[9], three[10], 'cmp test_scope_approval.py test_scope_approval_recovered.py',
        """find preview scope-practice.* -type f -print0 | sort -z | xargs -0 sha256sum > "$evidence/opening.sha256"
sha256sum handoff.py test_handoff.py test_scope_approval*.py >> "$evidence/opening.sha256" """,
        'source .venv/bin/activate', identity,
    ]
    return steps


def run(site):
    def release(lab, scratch, env):
        repo, venv, commit = (scratch / 'identity').read_text().splitlines()
        assert lab.parent == Path(repo) and Path(venv) == lab.parent / '.venv'
        assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo, text=True).strip() == commit
        assert subprocess.check_output([Path(venv) / 'bin/python', '-c', 'import sys;print(sys.prefix)'],
                                       cwd=repo, text=True).strip() == venv
        finish(blocks(site, 6), lab.parent, env, lab)
        recorded_run = (scratch / "final-run").read_text().strip()
        checker = Path(__file__).resolve().with_name("replay_release_evidence.py")
        subprocess.run([Path(venv) / "bin/python", checker, recorded_run], check=True)
        subprocess.run(['sha256sum', '--quiet', '--check', scratch / 'opening.sha256'], cwd=repo, check=True)
        print("Verified all six chapters in one clone and virtual environment; earlier work preserved.", flush=True)

    replay(site, 'continuing', release, setup=opening(site))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('site', type=Path)
    run(parser.parse_args().site)
