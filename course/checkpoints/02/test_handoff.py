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
