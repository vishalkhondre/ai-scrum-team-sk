# Chapter 3 · Put a person in charge of scope

**Build an AI Scrum Team, Test-First · 3 of 6 · about 30 minutes (estimate)**

A shopper enters FRESH5 on a basket of exactly 30.00. The backlog says to take 5.00 off. But the brief still asks, “Do codes expire?” If an expired FRESH5 should be rejected, the team is missing an example. Who gets to decide whether it can start building?

In this chapter you’ll answer that question twice. First you’ll send a real run back to planning with a note. Then you’ll write a test that approves a separate run and catches the moment the architect is asked to work. Both use the project’s scripted roles and run without a model key or Docker.

## Open your practice checkout

**Continuing from chapter 1 or 2?** Open your practice repository in Bash and run `source .venv/bin/activate`. Start from the directory containing `scrum_team/` and `examples/`. Leave the old run and your chapter 2 files where they are. You’ll give this exercise its own output folder.

**Starting here?** Use Git, Bash and Python 3.12. On Windows use WSL. From a parent directory with room for a new checkout, run:

```sh
git clone https://github.com/vishalkhondre/ai-scrum-team-sk.git scrum-scope-decisions &&
cd scrum-scope-decisions &&
git checkout --detach 68e23045a24904dd4e96a7d11312eb9561120c14 &&
python3.12 -m venv .venv &&
source .venv/bin/activate &&
python -m pip install --require-hashes -r requirements.txt
```

Setup downloads the project and its dependencies. Keep the same Bash session for the commands below so it remembers your run ID.

## Find the decision waiting on disk

```sh
lab=$(mktemp -d scope-practice.XXXXXX) &&
python -m scrum_team --output "$lab" run examples/promo_code_requirement.txt --demo
```

Find **Your decision: scope**. Read AC-2, AC-3 and the open question about expiry. The command returns to the shell. The team has saved what it is waiting for.

```sh
runs=("$lab"/*/run.json)
run_dir=$(dirname "${runs[0]}")
run_id=$(basename "$run_dir")
printf 'Practice run: %s\n' "$run_dir"
python -m scrum_team --output "$lab" continue "$run_id"
```

The new folder holds just one run. `--output` names its parent, and `continue` takes the ID alone. The same scope question appears again. Starting the program a second time reopens the checkpoint. It takes an explicit decision to move past it.

## Send it back with one concrete example

**Predict.** If you request a revision, who should see your note first? Should you see an architect before you see the scope question again?

```sh
cp "$run_dir/artefacts/Backlog.json" "$lab/backlog-before.json"
python -m scrum_team --output "$lab" decide "$run_id" revise -m "Add an example for an expired FRESH5 code."
```

The Product Owner and Business Analyst work again. The CLI returns to **Your decision: scope**. Read the saved evidence:

```sh
python - "$run_dir" <<'PY'
import json
import sys
from pathlib import Path

run = Path(sys.argv[1])
state = json.loads((run / "run.json").read_text())
print("Now:", state["status"], "at", state["pending"]["gate"])
for line in (run / "events.jsonl").read_text().splitlines():
    event = json.loads(line)
    if event["event"] == "agent":
        print("Role:", event["role"])
    elif event["event"] == "decision":
        print("Decision:", event["action"], "-", event["comment"])
PY
cmp "$lab/backlog-before.json" "$run_dir/artefacts/Backlog.json" && echo "Backlog unchanged"
```

```text
Now: waiting at scope
Role: product_owner
Role: business_analyst
Decision: revise - Add an example for an expired FRESH5 code.
Role: product_owner
Role: business_analyst
Backlog unchanged
```

Why did the backlog stay the same? The workflow sent the note and the previous work to both planning roles. Their scripted replies always return the same brief and backlog. The event log proves they worked again. Open `Backlog.json` and you’ll still find no expired-code criterion. As the person reviewing scope, you have a reason to withhold approval.

## Prove that approval reaches the architect

Use a separate run so the expiry question in your first run stays open. In the repository root create **test_scope_approval.py** with the following test. Start with `continue` as shown.

```python
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scrum_team.__main__ import main
from scrum_team.workflow import BudgetExceeded


class ApprovalTest(unittest.TestCase):
    def test_approval_reaches_the_architect(self):
        with tempfile.TemporaryDirectory() as output:
            cli = ["--output", output]
            requirement = "examples/promo_code_requirement.txt"
            self.assertEqual(main([*cli, "run", requirement, "--demo"]), 0)
            run, = Path(output).iterdir()

            with patch("scrum_team.demo.answer", side_effect=BudgetExceeded("End of exercise")) as reply:
                result = main([*cli, "continue", run.name])

            self.assertEqual([call.args[0] for call in reply.call_args_list], ["architect"])
            self.assertEqual(result, 1)
            events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]
            decisions = [(e["gate"], e["action"]) for e in events if e["event"] == "decision"]
            self.assertEqual(decisions, [("scope", "approve")])
            self.assertFalse((run / "feature").exists())
```

```sh
python -m unittest -v test_scope_approval
```

Expect one failure. The test expected the architect to receive a call. The actual list was empty: `continue` only redisplayed the question. If you get an import or file error instead, check that the environment is active and that you’re in the repository root alongside `examples/`.

Replace the line `result = main([*cli, "continue", run.name])` with this line, keeping the same indentation:

```python
                result = main([*cli, "decide", run.name, "approve"])
```

Run `python -m unittest -v test_scope_approval` again. Look for `architect ...`, `BudgetExceeded: End of exercise`, and finally **OK**. The budget message is deliberate. The test replaces the next scripted reply with an exception the CLI handles. That lets you see who was called and stop before a design is returned. The CLI returns 1 for that interruption. The test passes because it observed the architect, the saved scope approval, and no generated feature folder.

An ordinary `decide ... approve` keeps going beyond the architect. There is no built-in pause there. Only the disposable test run has this stopping point. Its temporary folder disappears when the test ends.

## Read the three routes

In the [scope gate implementation](https://github.com/vishalkhondre/ai-scrum-team-sk/blob/68e23045a24904dd4e96a7d11312eb9561120c14/scrum_team/workflow.py), `ScopeGate.decided` records the human answer and selects the next step. You can inspect the record in `events.jsonl`. It includes the gate, action, comment and local user name.

| Your answer | What happens next | What to look for |
| --- | --- | --- |
| Approve | The architect gets the agreed brief and backlog. | A scope approval is recorded before the architect is called. |
| Revise with a note | The Product Owner and Business Analyst plan again. | Both roles run again, then a fresh scope decision waits. Read their work before approving. |
| Stop | The run ends at scope. | The saved status becomes `stopped`. Opening it again starts no more work. |

**Try stop.** If you’d like to close the practice run you revised, run the commands below. To leave it waiting at scope, skip this block. Your chapter 1 run is in a different directory.

```sh
python -m scrum_team --output "$lab" decide "$run_id" stop -m "Expiry policy is still open."
python -m scrum_team --output "$lab" continue "$run_id"
```

The first command reports `stopped` and your reason. It also prints a “Code and tests” path. That is where feature files would go later. Stopping here leaves that directory absent. The second command prints `This run already finished: stopped.` To try another decision after stopping, start a fresh demo in a new practice folder.

**Check yourself.** Where would you look to decide whether the team had actually added your expired-code example? The decision event tells you what you asked for. The acceptance criteria in the saved backlog tell you what the team proposed to build.

## Checkpoint and recovery

Your checkpoint is a passing approval test and a practice event log with the revision note followed by both planning roles. If you lost your shell variables, find the run with `ls -d scope-practice.*/*/`, choose the folder you created, and set `run_dir` to its printed path. Then run `lab=$(dirname "$run_dir")` and `run_id=$(basename "$run_dir")`. A revision without a message prints `Say what to change with -m.` and leaves the choice open.

Compare your test with the [worked chapter 3 checkpoint](https://github.com/vishalkhondre/ai-scrum-team-sk/tree/54bdefd21895843551129e54535e1fa9af1c4ede/course/checkpoints/03). To run that copy from your practice repository without replacing your own test, first choose an unused filename for the recovered copy. The example uses `test_scope_approval_recovered.py`:

```sh
git fetch origin ch-put-a-person-in-charge-of-scope &&
git show 54bdefd21895843551129e54535e1fa9af1c4ede:course/checkpoints/03/test_scope_approval.py > test_scope_approval_recovered.py &&
python -m unittest -v test_scope_approval_recovered
```

Expect one passing test.

**Next.** In [chapter 4](04-write-the-tests-before-the-feature.md), you’ll follow the architect and QA and trace each acceptance criterion to a test.

[Back to the course map](../README.md)
