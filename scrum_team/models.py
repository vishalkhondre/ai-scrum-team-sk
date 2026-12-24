"""Typed artefacts the team hands over. Agents exchange these, never chat transcripts.

The Pydantic models double as the structured-output schema sent to the model, so they avoid
default values and free-form dicts, which strict structured output does not support.
"""

from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel


class FeatureBrief(BaseModel):
    """Product Owner."""

    title: str
    problem: str
    in_scope: list[str]
    out_of_scope: list[str]
    assumptions: list[str]
    open_questions: list[str]


class AcceptanceCriterion(BaseModel):
    id: str  # AC-1, AC-2, ... unique across the backlog
    given: str
    when: str
    then: str


class UserStory(BaseModel):
    id: str  # US-1, US-2, ...
    story: str
    acceptance_criteria: list[AcceptanceCriterion]


class Backlog(BaseModel):
    """Business Analyst."""

    stories: list[UserStory]

    def criterion_ids(self) -> list[str]:
        return [c.id for s in self.stories for c in s.acceptance_criteria]


class Module(BaseModel):
    path: str  # src/....py
    purpose: str
    public_interface: str  # exact signatures, routes, exceptions


class Design(BaseModel):
    """Solution Architect."""

    overview: str
    modules: list[Module]
    decisions: list[str]
    risks: list[str]


class SourceFile(BaseModel):
    path: str
    content: str


class TestLink(BaseModel):
    __test__ = False  # not a pytest class

    criterion_id: str
    test_functions: list[str]


class TestSuite(BaseModel):
    """QA Engineer."""

    __test__ = False

    files: list[SourceFile]
    coverage: list[TestLink]


class Implementation(BaseModel):
    """Developer."""

    files: list[SourceFile]
    notes: str
    test_dispute: str  # empty unless a test contradicts the acceptance criteria


class Finding(BaseModel):
    severity: Literal["blocker", "minor"]
    file: str
    comment: str


class Review(BaseModel):
    """Code Reviewer."""

    summary: str
    findings: list[Finding]

    def blockers(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "blocker"]


# --- Workflow messages. Registered with the checkpoint decoder in workflow.py. ---


@dataclass
class Work:
    """Start (or redo) a step. The artefacts themselves live in workflow state."""

    feedback: str = ""


@dataclass
class ApprovalRequest:
    """Sent to a human. `allowed` lists the only actions the gate accepts."""

    gate: str
    summary: str
    allowed: list[str] = field(default_factory=list)


@dataclass
class Decision:
    action: str
    comment: str = ""
    by: str = ""


@dataclass
class Outcome:
    status: str  # released | stopped
    reason: str = ""
