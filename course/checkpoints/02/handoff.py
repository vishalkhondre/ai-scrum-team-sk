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
