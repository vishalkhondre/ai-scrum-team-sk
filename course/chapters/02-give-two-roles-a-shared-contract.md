# Chapter 2 · Give two roles a shared contract

**Build an AI Scrum Team, Test-First · 2 of 6 · about 35 minutes (estimate)**

The Product Owner adds an assumption to a brief. The Business Analyst produces a plausible backlog. How would you know whether the analyst ever saw the assumption?

In chapter 1 you saw two files appear before the team paused. Here you’ll build a small handoff you can test on its own. One role produces a `FeatureBrief`. Your code checks its fields and passes it to the next role. The analyst produces a `Backlog`. You’ll test the handoff by changing a title that only the Product Owner has seen.

## Open your practice checkout

**Continuing from chapter 1?** Open your `scrum-scope-practice` repository in Bash and activate its environment with `source .venv/bin/activate`. Keep your paused run as a record of the original scope. Chapter 3 creates a separate practice run. The exercise creates two files in the repository root and leaves the run folder alone.

**Joining here?** From a parent directory, run this block with an unused folder name. Use Git, Bash and Python 3.12 (on Windows, use WSL). Setup downloads the project and its locked packages. The handoff itself runs without Docker, a model key or a model service.

```sh
git clone https://github.com/vishalkhondre/ai-scrum-team-sk.git scrum-handoff-practice &&
cd scrum-handoff-practice &&
git checkout --detach 68e23045a24904dd4e96a7d11312eb9561120c14 &&
python3.12 -m venv .venv &&
source .venv/bin/activate &&
python -m pip install --require-hashes -r requirements.txt
```

From either starting point, check that the current Python can load the project’s two contracts:

```sh
python -c 'from scrum_team.models import FeatureBrief, Backlog; print(FeatureBrief.__name__, Backlog.__name__)'
```

Expect `FeatureBrief Backlog`. If the import fails, check that your shell is in the folder containing `scrum_team/` and the virtual environment is active.

## Decide what each role receives

| Role | Input to this exercise | Output to check |
| --- | --- | --- |
| Product Owner | The raw grocery requirement | A brief with a title, problem, scope, assumptions and open questions |
| Business Analyst | The validated brief, encoded as JSON | Stories with numbered criteria, each with a given condition, action and expected result |

The project has already defined these types in [models.py](https://github.com/vishalkhondre/ai-scrum-team-sk/blob/68e23045a24904dd4e96a7d11312eb9561120c14/scrum_team/models.py). For example, `open_questions` must be a list of strings. An empty list says “there are no questions to report”. Leaving the field out breaks the contract. A backlog can have the right field types and still use the same criterion ID twice, so the project also provides `check_backlog`.

## Write the tests first

Create **test_handoff.py** beside the project README. The first test records the two prompts and changes the brief title to “Weekend checkout”. If the analyst receives the original grocery request instead of the brief, the title can’t reach it. The other tests check a missing field, a duplicate ID, and the two FRESH5 boundary examples from chapter 1.

```python
import json
import unittest

from pydantic import ValidationError

from handoff import build_backlog, scripted_reply


class HandoffTests(unittest.TestCase):
    def test_analyst_receives_the_validated_brief(self):
        calls = []

        def record(role, prompt):
            calls.append((role, prompt))
            data = json.loads(scripted_reply(role, prompt))
            if role == "product_owner":
                data["title"] = "Weekend checkout"
            return json.dumps(data)

        brief, _ = build_backlog("Apply a grocery discount.", record)
        self.assertEqual([role for role, _ in calls], ["product_owner", "business_analyst"])
        self.assertEqual(calls[0][1], "Apply a grocery discount.")
        try:
            received = json.loads(calls[1][1])
        except json.JSONDecodeError:
            self.fail(f"The analyst received {calls[1][1]!r} instead of a JSON brief.")
        self.assertEqual(received, brief.model_dump(mode="json"))
        self.assertEqual(brief.title, "Weekend checkout")

    def test_missing_field_stops_before_the_analyst(self):
        roles = []

        def incomplete(role, prompt):
            roles.append(role)
            data = json.loads(scripted_reply(role, prompt))
            del data["open_questions"]
            return json.dumps(data)

        with self.assertRaises(ValidationError) as caught:
            build_backlog("Apply a grocery discount.", incomplete)
        errors = [(e["loc"], e["type"]) for e in caught.exception.errors()]
        self.assertIn((("open_questions",), "missing"), errors)
        self.assertEqual(roles, ["product_owner"])

    def test_duplicate_criterion_id_is_rejected(self):
        def repeated(role, prompt):
            data = json.loads(scripted_reply(role, prompt))
            if role == "business_analyst":
                criteria = data["stories"][0]["acceptance_criteria"]
                criteria[1]["id"] = criteria[0]["id"]
            return json.dumps(data)

        with self.assertRaisesRegex(ValueError, "duplicate id AC-1"):
            build_backlog("Apply a grocery discount.", repeated)

    def test_backlog_keeps_both_sides_of_the_threshold(self):
        _, backlog = build_backlog("Apply a grocery discount.")
        criteria = {c.id: c for story in backlog.stories for c in story.acceptance_criteria}
        self.assertEqual(
            (criteria["AC-2"].given, criteria["AC-2"].then),
            ("a basket of exactly 30.00 and FRESH5", "5.00 is taken off"),
        )
        self.assertEqual(
            (criteria["AC-3"].given, criteria["AC-3"].then),
            ("a basket of 29.99 and FRESH5", "nothing is taken off"),
        )
```

## Watch the wrong handoff fail

Create **handoff.py** in the same folder. This first version calls both roles and validates their replies, but it gives the analyst the wrong input. Look at the second `reply` call and predict which assertion will fail.

```python
from pathlib import Path

from scrum_team.checks import check_backlog
from scrum_team.demo import answer
from scrum_team.models import Backlog, FeatureBrief


def scripted_reply(role, prompt):
    return answer(role, prompt).model_dump_json()


def build_backlog(requirement, reply=scripted_reply):
    brief = FeatureBrief.model_validate_json(reply("product_owner", requirement))
    backlog = Backlog.model_validate_json(reply("business_analyst", requirement))
    problems = check_backlog(backlog)
    if problems:
        raise ValueError("; ".join(problems))
    return brief, backlog
```

```sh
python -m unittest -v test_handoff.HandoffTests.test_analyst_receives_the_validated_brief
```

Expect one failure: `The analyst received 'Apply a grocery discount.' instead of a JSON brief.` The test reads the fields of the brief so spaces or key order in the JSON do not affect the result. If you see an import error, Python hasn’t reached the handoff yet. Check both filenames and your working directory.

The demo analyst returns a fixed grocery backlog. It could give you the expected discounts even if you sent it the wrong prompt. Capturing the analyst’s input makes that mistake visible.

## Pass the validated brief

Replace **handoff.py** with the finished file below. The change that fixes the handoff is `brief.model_dump_json()` in the analyst call. The command-line section lets you inspect the resulting stories and criteria.

```python
from pathlib import Path

from scrum_team.checks import check_backlog
from scrum_team.demo import answer
from scrum_team.models import Backlog, FeatureBrief


def scripted_reply(role, prompt):
    return answer(role, prompt).model_dump_json()


def build_backlog(requirement, reply=scripted_reply):
    brief = FeatureBrief.model_validate_json(reply("product_owner", requirement))
    backlog = Backlog.model_validate_json(reply("business_analyst", brief.model_dump_json()))
    problems = check_backlog(backlog)
    if problems:
        raise ValueError("; ".join(problems))
    return brief, backlog


if __name__ == "__main__":
    requirement = Path("examples/promo_code_requirement.txt").read_text()
    brief, backlog = build_backlog(requirement)
    print(f"Brief: {brief.title}")
    for story in backlog.stories:
        print(f"{story.id}: {story.story}")
        for criterion in story.acceptance_criteria:
            print(f"  {criterion.id}: {criterion.given} -> {criterion.then}")
```

```sh
python -m unittest -v test_handoff &&
python handoff.py
```

Expect **four passing tests** and this output from the handoff:

```text
Brief: Promo codes at checkout
US-1: As a customer I get a discount for a valid code
  AC-1: a basket of 20.00 and SAVE10 -> 2.00 is taken off
  AC-2: a basket of exactly 30.00 and FRESH5 -> 5.00 is taken off
  AC-3: a basket of 29.99 and FRESH5 -> nothing is taken off
US-2: As a customer I am told when a code is unknown
  AC-4: a basket of 20.00 and NOPE -> status 422 and 'Unknown promo code: NOPE'
```

Each check answers a different question. Pydantic checks whether a brief or backlog can be read as the declared type. The project’s backlog check catches duplicate IDs and missing stories or criteria. The boundary test checks what the words actually promise: 5.00 off at exactly 30.00, and nothing off at 29.99. Passing the first two checks alone would not catch a reversed discount rule.

## Find this handoff in the full workflow

The helper uses the project’s real types, checks and scripted role replies. In the full [workflow.py](https://github.com/vishalkhondre/ai-scrum-team-sk/blob/68e23045a24904dd4e96a7d11312eb9561120c14/scrum_team/workflow.py), `ProductOwner.work` saves the validated brief in workflow state and writes its JSON artefact. It signals the next step with a `Work` message. `BusinessAnalyst.work` loads the brief from state, wraps it as data in the analyst prompt, and asks for a `Backlog`. That is why you can inspect the same brief on disk after the workflow pauses. The helper passes JSON directly so you can isolate and test that one exchange; it doesn't resume the workflow or save new artefacts.

**Check yourself:** If the analyst’s reply contains four well-formed criteria, which test tells you whether it received the Product Owner’s amended brief? Look for the test that inspects the *input to the second call*. Looking only at the returned backlog cannot answer that question with scripted replies.

## Try one change

In `test_missing_field_stops_before_the_analyst`, temporarily delete the line `del data["open_questions"]` so the scripted brief keeps its open questions. Run just that test. The list is now present and the analyst will be called. The `with self.assertRaises(ValidationError)` assertion should fail because no validation error occurred. Restore the original line and run `python -m unittest -v test_handoff` to get all four passes back.

## Checkpoint and recovery

Compare your two root files with the [worked chapter 2 checkpoint](https://github.com/vishalkhondre/ai-scrum-team-sk/tree/5100fe7ae6649ad052677b8dba9286aa27712132/course/checkpoints/02). To recover both files without overwriting your practice work, keep the virtual environment active and run this from the root of your practice repository. Choose an unused sibling folder name. This makes a second checkout that can use your already installed dependencies:

```sh
(
  set -e
  git fetch origin ch-give-two-roles-a-shared-contract-reviewed
  git worktree add --detach ../scrum-handoff-recovery 5100fe7ae6649ad052677b8dba9286aa27712132
  cd ../scrum-handoff-recovery
  cp course/checkpoints/02/handoff.py course/checkpoints/02/test_handoff.py .
  python -m unittest -v test_handoff
  python handoff.py
)
```

Expect four passes and the same printed backlog. The parentheses return you to your practice folder. If you already used that recovery name, choose a new one in both commands. Chapter 3 starts its own scope run in this same repository. You can continue there from either starting point.

**Next.** [Chapter 3](03-put-a-person-in-charge-of-scope.md) lets a person approve the scope or send it back for revision.

[Back to the course map](../README.md)
