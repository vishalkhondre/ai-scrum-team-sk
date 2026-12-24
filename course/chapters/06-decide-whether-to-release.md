# Chapter 6 · Decide whether to release

**Build an AI Scrum Team, Test-First · 6 of 6 · about 25 minutes (estimate)**

Four tests pass. The reviewer says the feature meets AC-1 through AC-4. The brief still asks, “Do codes expire?” Would you approve this version for the grocery demo?

You’ll make that decision on the run you repaired in chapter 5. First, check what the tests and reviewer actually covered. Then record your reason and reopen the run to see what another person could learn from it. In this project, `released` means somebody approved this run. The command records that decision on disk. Hosting the API is a separate job.

## Reopen the run from chapter 5

**Continuing?** Open your chapter 5 repository in Bash. Run the following block and paste one of the printed run-folder paths when prompted. Choose the run you left at **Your decision: release**. This route uses its existing Docker results.

```sh
source .venv/bin/activate
ls -d repair-practice.*/runs/*/
read -r -p "Chapter 5 run folder: " run_dir
run_dir=${run_dir%/}
run_id=$(basename "$run_dir")
repair=$(dirname "$(dirname "$run_dir")")
```

Go straight to **Read the release evidence**. If you no longer have the run and its two round folders, you can recreate them below.

## Start here with a fresh run

**Joining at chapter 6?** You need Git, Bash, Python 3.12 and Docker running Linux containers. On Windows use WSL with Docker available in that distribution. Use a new checkout name. Installation, the checkpoint fetch and the first image build need internet access. The roles are scripted and need no model key.

```sh
git clone https://github.com/vishalkhondre/ai-scrum-team-sk.git scrum-release-practice &&
cd scrum-release-practice &&
git checkout --detach 68e23045a24904dd4e96a7d11312eb9561120c14 &&
python3.12 -m venv .venv &&
source .venv/bin/activate &&
python -m pip install --require-hashes -r requirements.txt &&
docker version &&
docker build -t scrum-team-sandbox sandbox
```

Start at scope using chapter 5’s helper. It saves the actual files and pytest result from each Docker round.

```sh
git fetch origin ch-let-a-failing-test-send-the-work-back &&
repair=$(mktemp -d repair-practice.XXXXXX) &&
git show 7a4d89afceb5fa20f69aaa31b4150c5906744cfa:course/checkpoints/05/repair_lab.py > "$repair/repair_lab.py" &&
python -m scrum_team --output "$repair/runs" run examples/promo_code_requirement.txt --demo
```

Read AC-2 and AC-3 at the scope prompt. For the worked example, approve the scope: FRESH5 applies at 30.00 and gives no discount at 29.99. This first approval lets the team build the feature. The release decision comes later.

```sh
runs=("$repair"/runs/*/run.json)
run_dir=$(dirname "${runs[0]}")
run_id=$(basename "$run_dir")
PYTHONPATH="$PWD" python "$repair/repair_lab.py" approve "$run_id"
```

Expect three passes and one failure in the first Docker round, then four passes in the second. When the release question appears, leave it open. If Docker cannot start its container, resolve that error and repeat the capture in a fresh lab before continuing.

## Read the release evidence

Both starting points now use the same commands. From the repository root, reopen the pending decision and read the summary:

```sh
python -m scrum_team --output "$repair/runs" continue "$run_id"
```

```text
=== Your decision: release ===
Tests: 4 passed, 0 failed, 0 skipped
Review: Meets AC-1 to AC-4.
Minor findings: none
Known risks from the design:
- Codes are hard-coded until code management is in scope
```

**Predict.** If you closed the terminal here, would the feature already be released? Look at the saved `status` and `pending.gate` below. The person who approved scope hasn’t yet answered the release question.

```sh
python - "$run_dir" "$repair" <<'PY'
import json
import sys
from pathlib import Path

run, lab = map(Path, sys.argv[1:])
def read(path):
    return json.loads(path.read_text())

state = read(run / "run.json")
print("Status:", state["status"], "| Gate:", (state["pending"] or {}).get("gate"))
brief = read(run / "artefacts/FeatureBrief.json")
print("Open questions:", brief["open_questions"])
for number in (1, 2):
    result = read(lab / "rounds" / str(number) / "result.json")
    print(f"Round {number}: {result['passed']} passed, {result['failed']} failed.")
final_passes = set(result["passed_tests"])
for link in read(run / "artefacts/TestSuite.json")["coverage"]:
    names = link["test_functions"]
    print(link["criterion_id"], names, "passed:", bool(names) and set(names) <= final_passes)
PY
```

Look for `waiting` at `release`, the open expiry question, and four criterion IDs with `passed: True`. AC-2 is the exact-threshold test that failed in round one. You can inspect the failure, the corrected comparison and the reviewer’s own findings directly:

```sh
cat "$repair/rounds/1/pytest.log"
cat "$run_dir/feature/src/promo.py"
cat "$run_dir/artefacts/Review.json"
```

For FRESH5 the final code uses `>= 3000`, with money expressed in cents. The four passing tests address the agreed examples. None asks what happens to an expired code. Whether expiry matters for this release is a scope decision you have to make.

## Check that approval is still missing

Fetch the [worked chapter 6 checkpoint](https://github.com/vishalkhondre/ai-scrum-team-sk/tree/0a02b0f9d02aabc4008bb28d7f34502cfd14e990/course/checkpoints/06). Its checker reads the saved files for the worked path: one scope approval, two test rounds and a straight decision at release. It matches the two Docker results with the event log, compares the current source and tests with the files that passed in round two, checks the backlog links and looks for a release decision.

```sh
git fetch origin ch-decide-whether-to-release-reviewed &&
receipt_dir=$(mktemp -d "$repair/release-check.XXXXXX") &&
git show 0a02b0f9d02aabc4008bb28d7f34502cfd14e990:course/checkpoints/06/release_record.py > "$receipt_dir/release_record.py" &&
python "$receipt_dir/release_record.py" "$run_dir" --expect released
```

This check **should fail** with `Release has not been recorded. Status: waiting.` Four passing tests and a clean review still leave the record one decision short. If the checker reports that the final feature differs, someone has changed the files since Docker tested them. Keep the run waiting and test the version you intend to release. For a missing file, check that `run_dir` and `repair` refer to the same chapter 5 lab and that both round folders exist.

## Choose what happens next

| Choice | When you would use it | What the workflow does |
| --- | --- | --- |
| `approve` | The tested behaviour is enough for this release and you accept the remaining risk. | Records the release decision and finishes. |
| `revise` | The implementation needs a change. | Sends your note back to the developer. |
| `fix-tests` | A test leaves out or misstates an agreed example. | Sends your note to QA. |
| `stop` | You want to close this run without releasing. | Saves the reason you give and finishes as stopped. |

Both change requests need a note supplied with `-m`. For example, if expiry was agreed but untested, a useful note would say what an expired FRESH5 should do to a 30.00 basket.

**Try the approval path.** For this demo, suppose code management and expiry can wait. Read the note below and edit it if your reasoning differs. Run the block only if you choose to approve. The first command checks that this specific run is still at the release gate. The second records your decision.

```sh
python "$receipt_dir/release_record.py" "$run_dir" --expect waiting &&
python -m scrum_team --output "$repair/runs" decide "$run_id" approve -m "All four grocery examples pass. For this demo we accept hard-coded codes and leave expiry open."
```

If you’d withhold release, you can leave the run waiting simply by closing the terminal. To record a stop instead, use `stop -m "Expiry policy needs a decision"` in place of `approve -m "..."`. Approval and stop are alternative endings. Start a fresh run if you want to try both.

## Prove who decided and what changed

After approval, repeat the check that failed earlier and reopen the same run:

```sh
python "$receipt_dir/release_record.py" "$run_dir" --expect released &&
python -m scrum_team --output "$repair/runs" continue "$run_id"
```

The checker prints two decision rows: `scope | approve` and `release | approve`. Each includes the local user name and the comment saved for that decision. Your release note belongs to the release decision event in `events.jsonl`. The last line from the CLI should read `This run already finished: released.` If you took the stop path, use `continue` on its own and expect `This run already finished: stopped.`

**Check yourself.** In `run.json`, a released run has `status` set to `released` and `pending` set to `null`. In `events.jsonl`, the final two events record the release decision and the finished status. The user name comes from the local command environment. It is the name reported by that environment.

## Walk someone through the finished feature

Start with `examples/promo_code_requirement.txt`. Pick the words “30.00 or more” and show how they travelled through this run:

| Show them | What they can verify |
| --- | --- |
| `artefacts/Backlog.json` and `artefacts/TestSuite.json` inside the run | AC-2 names the exact-threshold example and its test. AC-3 covers one cent below it. |
| `rounds/1/pytest.log` and `rounds/2/result.json` inside the lab | The exact-threshold test failed, then appeared by name in the passing set. |
| `feature/src/promo.py` and `artefacts/Review.json` inside the run | The repaired comparison includes equality. The saved review covers AC-1 through AC-4. |
| `events.jsonl` and `run.json` inside the run | On the approval path, the first decision opened the work and the second closed it. The release note explains why the known risk was acceptable. |

Keep the lab folder together. If you lose the shell variables, use the opening run-selection block again. A finished run can be reopened. To recreate the example or choose a different ending, use a new lab and keep the original decision record.

[Back to the course map](../README.md)
