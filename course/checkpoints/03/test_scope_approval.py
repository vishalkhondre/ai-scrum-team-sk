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
                result = main([*cli, "decide", run.name, "approve"])

            self.assertEqual([call.args[0] for call in reply.call_args_list], ["architect"])
            self.assertEqual(result, 1)
            events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]
            decisions = [(e["gate"], e["action"]) for e in events if e["event"] == "decision"]
            self.assertEqual(decisions, [("scope", "approve")])
            self.assertFalse((run / "feature").exists())
