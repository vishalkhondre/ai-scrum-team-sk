# Chapter 5 · Let a failing test send the work back

**Build an AI Scrum Team, Test-First · 5 of 6 · about 35 minutes (estimate)**

A shopper has exactly 30.00 in their basket. FRESH5 should take 5.00 off. The developer’s first implementation gives them nothing. Is the code wrong, or did QA write the wrong test?

You’ll follow one approved scope run through two real Docker test runs. You’ll read the first failure, make the repair yourself in a copy, and compare it with the developer’s second attempt. The agents use scripted replies. Pytest runs the endpoint and decides which assertions pass. You won’t need a model account or key.

## Open the project and build the test image

**Continuing from chapter 4?** Open your practice repository in Bash and run `source .venv/bin/activate`. Keep your completed QA lab. You can pass the test you wrote to the workflow below.

**Starting here?** Use Bash, Git and Python 3.12. On Windows, use WSL with Docker available in that distribution. From a parent folder, choose an unused checkout name:

```sh
git clone https://github.com/vishalkhondre/ai-scrum-team-sk.git scrum-repair-practice &&
cd scrum-repair-practice &&
git checkout --detach 68e23045a24904dd4e96a7d11312eb9561120c14 &&
python3.12 -m venv .venv &&
source .venv/bin/activate &&
python -m pip install --require-hashes -r requirements.txt
```

From either starting point, run these commands from the repository root. Docker Engine or Docker Desktop must be running and able to run Linux containers. The first build downloads the base image and test dependencies.

```sh
docker version &&
docker build -t scrum-team-sandbox sandbox
```

Look for a **Server** section in the version output and a successful build. If Docker cannot connect to its daemon, start Docker and repeat this block. Keep the image name as shown: the project’s runner looks for `scrum-team-sandbox`.

## Choose which tests to hand to the developer

Start with the four worked tests. Keep this Bash session open so it remembers your choices.

```sh
qa_args=()
```

**Have your chapter 4 lab?** Run this optional block and enter the path to your completed lab when prompted. The check should print all four links. That makes your edited test file and coverage list the QA reply for this run. If you skip this block, the scripted QA role supplies the worked suite.

```sh
ls -d qa-practice.*/
read -r -p "Completed chapter 4 lab: " qa_lab
PYTHONPATH="$PWD" python "$qa_lab/qa_lab.py" check &&
qa_args=(--qa-lab "$qa_lab")
```

If AC-3 is missing, finish the repair in chapter 4 or use the worked tests by leaving `qa_args` empty. If you did the experiment that changed 2999 to 3000, restore 2999 first. The mapping check cannot spot a wrong basket amount.

## Start at scope, then approve the run

Fetch the [worked chapter 5 checkpoint](https://github.com/vishalkhondre/ai-scrum-team-sk/tree/7a4d89afceb5fa20f69aaa31b4150c5906744cfa/course/checkpoints/05). Its helper saves the source, tests and pytest output from each round. The ordinary CLI reuses the feature folder as work moves forward.

```sh
git fetch origin ch-let-a-failing-test-send-the-work-back &&
repair=$(mktemp -d repair-practice.XXXXXX) &&
git show 7a4d89afceb5fa20f69aaa31b4150c5906744cfa:course/checkpoints/05/repair_lab.py > "$repair/repair_lab.py" &&
python -m scrum_team --output "$repair/runs" run examples/promo_code_requirement.txt --demo
```

Read AC-2 and AC-3 in the scope question. This exercise approves the grocery example exactly as written. Which test should fail if the developer uses a strict greater-than comparison at the threshold?

```sh
runs=("$repair"/runs/*/run.json)
run_id=$(basename "$(dirname "${runs[0]}")")
PYTHONPATH="$PWD" python "$repair/repair_lab.py" approve "$run_id" "${qa_args[@]}"
```

The helper records your scope approval and calls the project’s Docker runner each time the workflow asks for a test run. The runner mounts the generated files read-only and runs pytest in a container with networking disabled. As the run progresses, look for these two summaries:

```text
Round 1: 3 passed, 1 failed, 0 skipped
Round 2: 4 passed, 0 failed, 0 skipped
```

The terminal ends at **Your decision: release**. Leave that question open for chapter 6. If you saw an image or daemon error, get the Docker build working and repeat the capture in a fresh lab. A container that could not start tells you nothing about the discount rule.

## Read the first failure

```sh
cat "$repair/rounds/1/pytest.log"
cat "$repair/rounds/1/src/promo.py"
```

Find `test_fresh5_applies_at_exactly_30` in the pytest failure. It posts 3000 cents and expects a 500-cent discount and a 2500-cent total. The first implementation returns a zero discount and a 3000-cent total. The 2999-cent test passes in this same round.

Look at `subtotal_cents > 3000`. At 2999 that expression is false, which is correct. At 3000 it is also false, which contradicts AC-2. That gives the developer a specific change to make without touching QA’s example.

## Make the repair yourself

Make a copy of the first attempt. Copy only the input files so your own run starts without an old result. Choose a fresh folder if you repeat this step.

```sh
scratch=$(mktemp -d "$repair/my-fix.XXXXXX") &&
my_fix="$scratch/work" &&
mkdir -m 755 "$my_fix" &&
cp -R "$repair/rounds/1/src" "$repair/rounds/1/tests" "$my_fix/"
```

In `"$my_fix/src/promo.py"`, change just the FRESH5 comparison from `subtotal_cents > 3000` to `subtotal_cents >= 3000`. Leave the tests as you found them. Run the suite against your copy using the same Docker runner:

```sh
python - "$my_fix" <<'PY'
import sys
from pathlib import Path
from scrum_team.sandbox import docker_runner

result = docker_runner()(Path(sys.argv[1]))
print(result.log)
print(f"My repair: {result.passed} passed, {result.failed} failed, {result.skipped} skipped")
if not result.ok:
    raise SystemExit(1)
PY
```

Expect `My repair: 4 passed, 0 failed, 0 skipped`. If the boundary test is still red, check the file inside `my_fix`. The numbered snapshots preserve the two attempts. The separate `work` directory lets Docker’s test user read the copied files while its parent stays private.

## Compare the two rounds

```sh
python - "$repair" <<'PY'
import difflib
import json
import sys
from pathlib import Path

rounds = Path(sys.argv[1]) / "rounds"
first, second = rounds / "1", rounds / "2"
test = Path("tests/test_promo_api.py")
assert (first / test).read_bytes() == (second / test).read_bytes()
print("Same test file in both rounds.")
for folder in (first, second):
    result = json.loads((folder / "result.json").read_text())
    print(f"Round {folder.name} passed: {', '.join(result['passed_tests'])}")
source = Path("src/promo.py")
print("".join(difflib.unified_diff(
    (first / source).read_text().splitlines(keepends=True),
    (second / source).read_text().splitlines(keepends=True),
    fromfile="first/promo.py", tofile="second/promo.py",
)))
PY
```

Find the test name that joined the passing list in round 2. The diff shows the same one-character change you made. The file comparison checks the test contents byte for byte. The counts alone couldn’t tell you whether someone had weakened a test.

## Follow the failure back to the developer

```sh
python - "$repair/runs/$run_id" <<'PY'
import json
import sys
from pathlib import Path

run = Path(sys.argv[1])
for line in (run / "events.jsonl").read_text().splitlines():
    event = json.loads(line)
    if event["event"] == "agent":
        print("Role:", event["role"])
    elif event["event"] == "tests":
        print(f"Tests: {event['passed']} passed, {event['failed']} failed")
state = json.loads((run / "run.json").read_text())
print("Now:", state["status"], "at", state["pending"]["gate"])
PY
```

Read the events after QA. The developer appears, three tests pass and one fails, and the next role is the developer again. The [workflow](https://github.com/vishalkhondre/ai-scrum-team-sk/blob/68e23045a24904dd4e96a7d11312eb9561120c14/scrum_team/workflow.py) sends the test counts and the pytest log with that second request. The scripted developer returns its prepared fix when it receives feedback. Once the four tests pass, the reviewer gets a turn, then the workflow asks a person about release.

**Check yourself.** If someone says “the tests are green, so we released it,” which file would you open? `run.json` should still say `waiting`, with `release` as the pending gate.

## Checkpoint and recovery

Keep the whole `repair-practice` folder. It contains the run waiting for your decision and the evidence from both rounds. To find it after reopening Bash, activate the project environment again and run:

```sh
ls -d repair-practice.*/runs/*/
```

Choose your run from the list. Set `run_dir` to that path, then run:

```sh
run_id=$(basename "$run_dir")
repair=$(dirname "$(dirname "${run_dir%/}")")
python -m scrum_team --output "$repair/runs" continue "$run_id"
```

Expect the release question again. This command redisplays the pending decision. To see the first failure once more, open `"$repair/rounds/1/pytest.log"`. To repeat the whole exercise, start a new lab from the capture block.

**Next.** In [chapter 6](06-decide-whether-to-release.md) you’ll read the reviewer’s findings alongside the test evidence and decide whether to release.

[Back to the course map](../README.md)
