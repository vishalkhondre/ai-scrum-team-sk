# Chapter 1 · Stop before anyone writes code

**Build an AI Scrum Team, Test-First · 1 of 6 · about 25 minutes, plus installation (estimate)**

A grocery store wants a promo-code endpoint. Its FRESH5 offer takes 5.00 off a basket of “30.00 or more”. You’re about to let a team build it. What discount should someone get at **exactly 30.00**? What about **29.99**? Write both answers down before you run anything.

In this chapter you’ll run the finished project up to its first decision. The Product Owner turns the request into a short brief. The Business Analyst turns that brief into examples the team can check. You’ll inspect both and leave the run waiting for your decision. By the end of the course the team will build and test a feature. Here, reaching the pause is the result you want.

## Start with a clean checkout

Use Git and Python 3.12 in a Bash terminal on Linux, macOS or Windows with WSL. On Windows, run the whole exercise inside WSL. You need internet access for setup. The scripted demo needs no model account, API key or .env file. Docker comes later, when the team actually runs generated tests.

From a parent directory, use a new folder for this exercise. The fixed commit keeps your output comparable with the lesson.

```sh
git clone https://github.com/vishalkhondre/ai-scrum-team-sk.git scrum-scope-practice &&
cd scrum-scope-practice &&
git checkout --detach 68e23045a24904dd4e96a7d11312eb9561120c14 &&
python3.12 -m venv .venv &&
source .venv/bin/activate &&
python -m pip install --require-hashes -r requirements.txt
```

Git’s “detached HEAD” message is expected. You’re reading a specific version. If a step fails, fix that step before starting the team. If Python cannot create a virtual environment, check that Python 3.12 and its venv support are installed in this shell.

Read the request the team will receive:

```sh
cat examples/promo_code_requirement.txt
```

The request describes two offers. SAVE10 takes ten percent off. FRESH5 has the threshold you just considered. It also asks for a clear error when a code is unknown. It says nothing about expiry dates.

## Run the team to the scope decision

```sh
python -m scrum_team --output preview run examples/promo_code_requirement.txt --demo
```

`--demo` uses scripted replies for the roles. The workflow still calls the roles in order, writes their files and records where it paused. Keep this flag on the command. Use the supplied promo-code request for the replay; changing the input text does not turn scripted replies into a new model-generated plan.

Look for these lines from the run:

```text
  product_owner ...
  business_analyst ...
  scope_gate ...

=== Your decision: scope ===
```

The program returns you to your shell. It also prints a `Files:` line followed by a path such as `preview/<run-id>`. Your run ID will differ. The last line suggests an approval command. **Leave that command unrun.** Approving would move the team into design, implementation and testing.

## Read the handoff

Keep using the same terminal, in the repository root. Run the next line, then paste the path printed **after** `Files:` and press Enter.

```sh
read -r -p "Run folder from Files: " run_dir
```

```sh
python -m json.tool "$run_dir/artefacts/FeatureBrief.json"
python -m json.tool "$run_dir/artefacts/Backlog.json"
```

| Open this | Look for | Decision it helps you make |
| --- | --- | --- |
| `FeatureBrief.json` | The team treats amounts as cents. Managing codes and combining codes are out of scope. “Do codes expire?” is still open. | Are these assumptions acceptable for this feature? |
| `Backlog.json` | Under US-1, AC-2 covers exactly 30.00 and AC-3 covers 29.99. Under US-2, AC-4 covers an unknown code. | Are the examples precise enough for QA to write tests? |

Compare your predictions with the backlog. At 30.00, AC-2 says to take off 5.00. At 29.99, AC-3 says to take off nothing. “At least 30.00” and “more than 30.00” differ by one basket in these examples. That one basket is worth spelling out before a developer writes the comparison.

Notice what you have so far: planned behaviour. The four criteria have IDs, but there are no passing feature tests yet.

## Prove the team stopped

Run this check against the folder you just inspected. It reads the saved status and the event log. It also checks whether any feature source or tests have appeared.

```sh
python - "$run_dir" <<'PY'
import json
import sys
from pathlib import Path

folder = Path(sys.argv[1])
state = json.loads((folder / "run.json").read_text())
events = [json.loads(line) for line in (folder / "events.jsonl").read_text().splitlines()]
roles = [event["role"] for event in events if event["event"] == "agent"]

assert state["status"] == "waiting" and state["pending"]["gate"] == "scope"
assert roles == ["product_owner", "business_analyst"]
assert all(event["event"] != "tests" for event in events)
assert not any((folder / "feature").rglob("*.py"))
print("Waiting at scope. Only the Product Owner and Business Analyst have acted.")
PY
```

A green result here means the team stopped at the right place. It says nothing yet about whether the discount calculation works. If the check fails, inspect `run.json` and `events.jsonl`. Make sure you pasted this run’s path. If you already approved it, keep that folder and start a new demo run to get a fresh scope decision.

## Make your decision on paper

Pick one response and give a reason tied to a file you read.

- **Approve** if the two boundary examples and the exclusions are enough to start. For instance, you might agree that marketing will handle expiry outside this feature.
- **Revise** if expiry changes what the endpoint should return. Write the missing example: what happens when a shopper presents an expired code?
- **Stop** if the team is solving the wrong problem.

The team has recorded an open question; it has not decided the policy for you. Keep your answer for the later chapter on approvals.

## Checkpoint and recovery

Your checkpoint is a run with a brief, a backlog, two agent calls and a pending scope decision. Keep its folder. To come back later, open the repository root, activate `.venv` again, and set `run_dir` to the same printed path. If you lost the path, `ls -d preview/*/` lists the run folders; inspect their `run.json` files to find yours.

**Try it.** Ask the CLI to continue your own paused run. The following command uses its ID and the same output directory:

```sh
python -m scrum_team --output preview continue "$(basename "$run_dir")"
```

It should display the same scope decision. Re-run the check above: no architect, developer or reviewer has acted. To recover from a missing run folder, repeat the original `run ... --demo` command. It creates a new ID. If the older folder still exists, keep it for comparison. Use only checkpoints you created locally.

[Worked project at the fixed revision](https://github.com/vishalkhondre/ai-scrum-team-sk/tree/68e23045a24904dd4e96a7d11312eb9561120c14) · [Scripted role replies](https://github.com/vishalkhondre/ai-scrum-team-sk/blob/68e23045a24904dd4e96a7d11312eb9561120c14/scrum_team/demo.py)

**Next:** [Chapter 2](02-give-two-roles-a-shared-contract.md) builds the contract between the two roles you just observed.

[Back to the course map](../README.md)
