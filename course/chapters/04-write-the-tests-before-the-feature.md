# Chapter 4 · Write the tests before the feature

**Build an AI Scrum Team, Test-First · 4 of 6 · about 30 minutes (estimate)**

A FRESH5 code takes 5.00 off a basket worth exactly 30.00. What if the basket is one cent short? A test at 30.00 can pass even if the shop gives the discount to both customers.

You’ll take over one piece of QA’s job. You’ll read the architect’s interface, write the missing test for the cheaper basket, and link it to the acceptance criterion that calls for it. By the end, you’ll have four tests to hand to the developer. You can do this before there’s an endpoint to call.

## Open your practice checkout

**Coming from chapter 3?** Open the same repository in Bash and activate the environment with `source .venv/bin/activate`. Start in the directory containing `scrum_team/` and `examples/`. This exercise uses a new run, so it works whether you stopped your scope run or left it waiting.

**Starting here?** Use Git, Bash and Python 3.12. On Windows, use WSL. Run this from a parent directory using a new folder name:

```sh
git clone https://github.com/vishalkhondre/ai-scrum-team-sk.git scrum-qa-practice &&
cd scrum-qa-practice &&
git checkout --detach 68e23045a24904dd4e96a7d11312eb9561120c14 &&
python3.12 -m venv .venv &&
source .venv/bin/activate &&
python -m pip install --require-hashes -r requirements.txt
```

## Capture what QA hands to the developer

From either starting point, fetch the [worked chapter 4 checkpoint](https://github.com/vishalkhondre/ai-scrum-team-sk/tree/0e1a673966035f4681d7a94cb2f4c08f05710d33/course/checkpoints/04). It contains a small helper that approves a disposable scripted run and saves the tests before the developer can reply. Keep the same Bash session for the rest of the chapter.

```sh
git fetch origin ch-write-tests-before-feature &&
lab=$(mktemp -d qa-practice.XXXXXX) &&
git show 0e1a673966035f4681d7a94cb2f4c08f05710d33:course/checkpoints/04/qa_lab.py > "$lab/qa_lab.py" &&
PYTHONPATH="$PWD" python "$lab/qa_lab.py" capture
```

The terminal shows `architect ...`, `qa ...`, then `developer ...`. That last line means it was the developer’s turn. The helper interrupts the first call for an implementation. This stopping point belongs to the exercise. The normal CLI continues past it. Fetching the helper and installing dependencies need internet access. The scripted run needs neither a model key nor Docker.

The temporary run folder shown by the CLI disappears. Your copies are in `"$lab"`. Inspect what the team finished, in order:

```sh
python - "$lab" <<'PY'
import json
import sys
from pathlib import Path

lab = Path(sys.argv[1])
for line in (lab / "events.jsonl").read_text().splitlines():
    event = json.loads(line)
    if event["event"] == "agent":
        print(event["role"], "wrote", event["output"])
    elif event["event"] == "decision":
        print(event["gate"], "decision:", event["action"])
design = json.loads((lab / "artefacts/Design.json").read_text())
for module in design["modules"]:
    print(module["path"], "->", module["public_interface"])
PY
```

Look for `scope decision: approve`, then `architect wrote Design` and `qa wrote TestSuite`. The log records completed role replies. There’s no `developer wrote Implementation`. In the design, `POST /basket/promo` accepts `subtotal_cents` and `code`. The QA tests can use that interface before the developer implements it.

## Find the missing example

The folder `artefacts/` holds the original backlog, design and QA suite. The helper also made an **editable copy** with one test and its coverage entry removed. You’ll edit `tests/test_promo_api.py` and `coverage.json` inside the lab. Editing these copies leaves the saved QA reply intact. Read them and run the project’s coverage check:

```sh
cat "$lab/tests/test_promo_api.py"
cat "$lab/coverage.json"
PYTHONPATH="$PWD" python "$lab/qa_lab.py" check
```

Expect a nonzero exit and `AC-3 has no test`. That’s the first failure you want. If Python reports that it can’t import `scrum_team`, return to the repository root, activate its environment and repeat the check with `PYTHONPATH="$PWD"` as shown. Here, *coverage* means a list connecting each acceptance criterion to one or more test functions. The checker reads the Python source without importing or running the tests.

| Criterion | Example from the backlog | What a test should observe |
| --- | --- | --- |
| AC-1 | SAVE10 on 20.00 | Discount 200 cents, total 1800 cents |
| AC-2 | FRESH5 on exactly 30.00 | Discount 500 cents, total 2500 cents |
| AC-3 | FRESH5 on 29.99 | Discount 0 cents, total 2999 cents |
| AC-4 | NOPE on 20.00 | HTTP 422 and the detail `Unknown promo code: NOPE` |

Read the assertions for AC-2 and AC-4 in the file. One checks money in the response body. The other checks an HTTP status and an error message. What two values will your AC-3 assertion need?

## Give AC-3 a test name

Add a row to the editable coverage file. Then run the check again:

```sh
python - "$lab/coverage.json" <<'PY'
import json
import sys
from pathlib import Path

path = Path(sys.argv[1])
rows = json.loads(path.read_text())
if not any(row["criterion_id"] == "AC-3" for row in rows):
    rows.append({"criterion_id": "AC-3", "test_functions": ["test_fresh5_does_not_apply_below_30"]})
path.write_text(json.dumps(rows, indent=2) + "\n")
PY
PYTHONPATH="$PWD" python "$lab/qa_lab.py" check
```

This time the checker names the problem more precisely:

```text
AC-3: test functions not defined where pytest collects them: ['test_fresh5_does_not_apply_below_30']
AC-3 has no test
```

The row is a promise to supply a test. It gives QA and the developer a shared name, but the promised function still has to exist.

## Write the test before there is an endpoint

Open `"$lab/tests/test_promo_api.py"` in your editor. Add the following function at the end of the file, starting `def` at the left margin. The existing `post` helper sends a basket to the endpoint described in the design.

```python
def test_fresh5_does_not_apply_below_30():
    response = post(2999, "FRESH5")
    assert response.json() == {"discount_cents": 0, "total_cents": 2999}
```

At 2999 cents, the shop should keep all 2999 cents. Checking both fields would catch a response that says “no discount” but quietly lowers the total.

```sh
PYTHONPATH="$PWD" python "$lab/qa_lab.py" check
```

```text
AC-1 -> test_save10_takes_ten_percent
AC-2 -> test_fresh5_applies_at_exactly_30
AC-3 -> test_fresh5_does_not_apply_below_30
AC-4 -> test_unknown_code_is_rejected
```

This result tells you that all four IDs in the backlog have links to functions the checker can find. You haven’t run an endpoint test yet. The test module imports `promo_api`, which the developer still needs to supply.

**Try breaking the example without breaking the map.** In your new function change only `post(2999, "FRESH5")` to `post(3000, "FRESH5")`. Predict what the mapping check will say and run it again. It still lists four links. The name exists, but its input now tests exactly 30.00 and its expected result contradicts AC-2. Restore `2999` and run the check again. Reviewing the assertions catches a mistake that counting links would miss.

## Checkpoint and recovery

Your finished lab has four named tests, four coverage links, and a log showing that QA finished before the developer returned any code. The [workflow](https://github.com/vishalkhondre/ai-scrum-team-sk/blob/68e23045a24904dd4e96a7d11312eb9561120c14/scrum_team/workflow.py) runs this same project check on QA’s reply. If a criterion has no test, QA gets another attempt. After three invalid replies, the run stops with an error before it can hand work to the developer.

If you reopen the shell, activate the environment again. Use `ls -d qa-practice.*/` to find the lab you want and set `lab` to that path. To compare your work with all four tests in the original QA reply, print the saved source:

```sh
python - "$lab/artefacts/TestSuite.json" <<'PY'
import json
import sys
from pathlib import Path

suite = json.loads(Path(sys.argv[1]).read_text())
print(suite["files"][0]["content"])
PY
```

The worked AC-3 test makes the request and checks the result in one line. Yours uses a `response` variable. Both should send the same basket and expect the same two amounts. To start the exercise again without replacing any edits, repeat the capture block from the repository root. It creates a new lab folder.

Keep this lab folder so you can compare your tests with the ones the workflow runs later.

**Next.** In [chapter 5](05-let-a-failing-test-send-the-work-back.md) you’ll run the tests against the developer’s first implementation and use the failing example to guide the repair.

[Back to the course map](../README.md)
