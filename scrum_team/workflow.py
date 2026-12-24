"""The sprint as an explicit graph.

    product_owner -> business_analyst -> SCOPE GATE -> architect -> qa -> developer -> run_tests
                                                                             ^            |
                                                                             |-- failed --|
                                                                             |          passed
                                                                             |            v
                                                                             |-------- reviewer
                                                                                          |
                                                                    finish <- RELEASE GATE

Code, not a model, decides what happens next. The release gate is reachable only when the
current code has passed its tests and the review has no blockers. When the rework budget runs
out, the team stops and asks a human instead of looping.
"""

import asyncio
import json
import secrets
from collections.abc import Callable
from typing import Any, TypeVar

from agent_framework import (
    Agent,
    CheckpointStorage,
    Executor,
    Workflow,
    WorkflowBuilder,
    WorkflowContext,
    handler,
    register_checkpoint_type,
    response_handler,
)
from pydantic import BaseModel, ValidationError

from . import checks
from .models import (
    ApprovalRequest,
    Backlog,
    Decision,
    Design,
    FeatureBrief,
    Implementation,
    Outcome,
    Review,
    TestSuite,
    Work,
)
from .sandbox import Runner
from .workspace import Workspace

for _t in (Work, ApprovalRequest, Decision, Outcome):
    register_checkpoint_type(_t)

M = TypeVar("M", bound=BaseModel)
WORKFLOW_NAME = "scrum-team-v1"  # change it when the graph changes: old checkpoints will not fit
MAX_FORMAT_RETRIES = 2


class BudgetExceeded(Exception):
    pass


class BadOutput(Exception):
    """An agent kept returning output that fails the deterministic checks."""


def _data(name: str, value: Any) -> str:
    if isinstance(value, BaseModel):
        value = value.model_dump()
    text = value if isinstance(value, str) else json.dumps(value, indent=1, ensure_ascii=False)
    tag = f"data-{secrets.token_hex(4)}"  # unguessable, so the content cannot close its own block
    return f'<{tag} name="{name}">\n{text}\n</{tag}>'


class Step(Executor):
    """Shared plumbing: typed state, model calls with validation, budget and event log."""

    def __init__(self, id: str, ws: Workspace, agent: Agent | None = None, token_budget: int = 0) -> None:
        super().__init__(id=id)
        self.ws, self.agent, self.token_budget = ws, agent, token_budget

    def load(self, ctx: WorkflowContext[Any, Any], model: type[M]) -> M:
        return model.model_validate(ctx.get_state(model.__name__))

    def save(self, ctx: WorkflowContext[Any, Any], value: BaseModel) -> None:
        ctx.set_state(type(value).__name__, value.model_dump())
        self.ws.write_artefact(value)

    async def ask(
        self,
        ctx: WorkflowContext[Any, Any],
        model: type[M],
        *parts: str,
        check: Callable[[M], list[str]] = lambda _: [],
    ) -> M:
        assert self.agent is not None
        prompt = "\n\n".join(p for p in parts if p)
        problems: list[str] = []
        for _ in range(1 + MAX_FORMAT_RETRIES):
            used = self.ws.tokens_used()
            if used >= self.token_budget:
                raise BudgetExceeded(
                    f"{used} tokens used, budget is {self.token_budget}. Raise it with: continue --token-budget N"
                )
            retry = "Your last answer was rejected. Fix every problem:\n- " + "\n- ".join(problems) if problems else ""
            response = await self.agent.run(f"{prompt}\n\n{retry}".strip(), options={"response_format": model})
            tokens = (response.usage_details or {}).get("total_token_count") or 0
            try:
                value = response.value
                problems = check(value) if value is not None else ["no structured output returned"]
            except ValidationError as e:
                value, problems = None, [str(e)]
            self.ws.log("agent", role=self.id, output=model.__name__, tokens=tokens, problems=problems)
            if value is not None and not problems:
                return value
        raise BadOutput(f"{self.id} returned invalid output {1 + MAX_FORMAT_RETRIES} times: {problems}")


def _feedback(work: Work) -> str:
    return _data("feedback_to_address", work.feedback) if work.feedback else ""


class ProductOwner(Step):
    @handler
    async def start(self, requirement: str, ctx: WorkflowContext[Work]) -> None:
        ctx.set_state("requirement", requirement)
        await self.work(Work(), ctx)

    @handler
    async def work(self, work: Work, ctx: WorkflowContext[Work]) -> None:
        previous = ctx.get_state("FeatureBrief") if work.feedback else None
        brief = await self.ask(
            ctx, FeatureBrief,
            _data("requirement", ctx.get_state("requirement")),
            _data("previous_brief", previous) if previous else "", _feedback(work),
        )  # fmt: skip
        self.save(ctx, brief)
        await ctx.send_message(Work(work.feedback))


class BusinessAnalyst(Step):
    @handler
    async def work(self, work: Work, ctx: WorkflowContext[Work]) -> None:
        brief = self.load(ctx, FeatureBrief)
        previous = ctx.get_state("Backlog") if work.feedback else None
        backlog = await self.ask(
            ctx, Backlog, _data("brief", brief),
            _data("previous_backlog", previous) if previous else "", _feedback(work),
            check=checks.check_backlog,
        )  # fmt: skip
        self.save(ctx, backlog)
        await ctx.send_message(Work())


class Architect(Step):
    @handler
    async def work(self, work: Work, ctx: WorkflowContext[Work]) -> None:
        design = await self.ask(
            ctx, Design, _data("brief", self.load(ctx, FeatureBrief)), _data("backlog", self.load(ctx, Backlog)),
            check=checks.check_design,
        )  # fmt: skip
        self.save(ctx, design)
        await ctx.send_message(Work())


class QA(Step):
    """Writes the tests before the code. Only this role can change them."""

    @handler
    async def work(self, work: Work, ctx: WorkflowContext[Work]) -> None:
        backlog = self.load(ctx, Backlog)
        previous = ctx.get_state("TestSuite") if work.feedback else None
        suite = await self.ask(
            ctx, TestSuite, _data("backlog", backlog), _data("design", self.load(ctx, Design)),
            _data("previous_tests", previous) if previous else "", _feedback(work),
            check=lambda s: checks.check_tests(s, backlog),
        )  # fmt: skip
        self.save(ctx, suite)
        await ctx.send_message(Work())


class Developer(Step):
    @handler
    async def work(self, work: Work, ctx: WorkflowContext[Work]) -> None:
        code: dict[str, str] = ctx.get_state("code", {})
        impl = await self.ask(
            ctx, Implementation,
            _data("backlog", self.load(ctx, Backlog)), _data("design", self.load(ctx, Design)),
            _data("tests_read_only", self.load(ctx, TestSuite).model_dump()["files"]),
            _data("current_code", code) if code else "", _feedback(work),
            check=checks.check_code,
        )  # fmt: skip
        ctx.set_state("code", code | {f.path: f.content for f in impl.files})
        self.save(ctx, impl)
        await ctx.send_message(Work())


class RunTests(Step):
    """No model here: the tests either pass in the sandbox or they do not."""

    def __init__(self, id: str, ws: Workspace, runner: Runner, max_rework: int) -> None:
        super().__init__(id, ws)
        self.runner, self.max_rework = runner, max_rework

    @handler
    async def work(self, work: Work, ctx: WorkflowContext[Work | ApprovalRequest]) -> None:
        suite, impl = self.load(ctx, TestSuite), self.load(ctx, Implementation)
        self.ws.write_code(ctx.get_state("code"), {f.path: f.content for f in suite.files})
        result = await asyncio.to_thread(self.runner, self.ws.code_dir)
        self.ws.log("tests", passed=result.passed, failed=result.failed, skipped=result.skipped)
        summary = f"{result.passed} passed, {result.failed} failed, {result.skipped} skipped"
        ctx.set_state("test_summary", summary)
        never_ran = {t for link in suite.coverage for t in link.test_functions} - result.passed_tests
        if result.ok and never_ran:  # the developer cannot fix this
            problem = f"All tests that ran passed, but these linked tests never ran: {', '.join(sorted(never_ran))}"
            ctx.set_state("last_problem", problem)
            await ctx.send_message(
                ApprovalRequest("help_needed", problem, ["fix-tests", "stop"]), target_id="release_gate"
            )
            return
        if result.ok:
            await ctx.send_message(Work(), target_id="reviewer")
            return
        dispute = f"\n\nDeveloper disputes a test: {impl.test_dispute}" if impl.test_dispute.strip() else ""
        await rework(ctx, self.max_rework, f"Tests: {summary}\n{result.log}", dispute)


async def rework(ctx: WorkflowContext[Any, Any], limit: int, problem: str, note: str = "") -> None:
    """Send work back to the developer, or to a human once the budget is spent."""
    count = ctx.get_state("rework", 0)
    if count < limit:
        ctx.set_state("rework", count + 1)
        await ctx.send_message(Work(problem), target_id="developer")
        return
    ctx.set_state("last_problem", problem)
    await ctx.send_message(
        ApprovalRequest(
            "help_needed",
            f"Still not done after {count} rework rounds.\n{problem}{note}",
            ["revise", "fix-tests", "stop"],
        ),
        target_id="release_gate",
    )


class Reviewer(Step):
    """Sees the artefacts, not the developer's notes, so it judges the code on its own."""

    def __init__(self, id: str, ws: Workspace, agent: Agent, token_budget: int, max_rework: int) -> None:
        super().__init__(id, ws, agent, token_budget)
        self.max_rework = max_rework

    @handler
    async def work(self, work: Work, ctx: WorkflowContext[Work | ApprovalRequest]) -> None:
        review = await self.ask(
            ctx, Review,
            _data("backlog", self.load(ctx, Backlog)), _data("design", self.load(ctx, Design)),
            _data("code", ctx.get_state("code")), _data("tests", self.load(ctx, TestSuite)),
            _data("test_result", ctx.get_state("test_summary")),
        )  # fmt: skip
        self.save(ctx, review)
        if blockers := review.blockers():
            text = "\n".join(f"- {b.file}: {b.comment}" for b in blockers)
            await rework(ctx, self.max_rework, f"Tests pass, but the review found blockers:\n{text}")
            return
        minor = "".join(f"\n- {f.file}: {f.comment}" for f in review.findings) or " none"
        risks = "".join(f"\n- {r}" for r in self.load(ctx, Design).risks) or " none"
        summary = (
            f"Tests: {ctx.get_state('test_summary')}\nReview: {review.summary}\n"
            f"Minor findings:{minor}\nKnown risks from the design:{risks}"
        )
        await ctx.send_message(
            ApprovalRequest("release", summary, ["approve", "revise", "fix-tests", "stop"]),
            target_id="release_gate",
        )


class Gate(Step):
    """Pauses the run for a human. The pause is checkpointed, so it can last days."""

    async def record(self, request: ApprovalRequest, decision: Decision) -> None:
        if decision.action not in request.allowed:
            raise ValueError(f"{decision.action!r} is not allowed here, choose from {request.allowed}")
        self.ws.log("decision", gate=request.gate, **vars(decision))

    async def finish(self, ctx: WorkflowContext[Any, Outcome], status: str, reason: str = "") -> None:
        ctx.set_state("outcome", [status, reason])  # recoverable if we crash before run.json is saved
        await ctx.yield_output(Outcome(status, reason))


class ScopeGate(Gate):
    @handler
    async def ask_human(self, work: Work, ctx: WorkflowContext) -> None:
        brief, backlog = self.load(ctx, FeatureBrief), self.load(ctx, Backlog)
        lines = [f"{brief.title}: {brief.problem}"]
        for title, items in (
            ("Out of scope", brief.out_of_scope),
            ("Assumptions", brief.assumptions),
            ("Open questions", brief.open_questions),
        ):
            lines += [f"{title}:", *(f"- {i}" for i in items)] if items else []
        for s in backlog.stories:
            lines.append(f"{s.id}: {s.story}")
            lines += [f"  {c.id}: given {c.given}, when {c.when}, then {c.then}" for c in s.acceptance_criteria]
        await ctx.request_info(ApprovalRequest("scope", "\n".join(lines), ["approve", "revise", "stop"]), Decision)

    @response_handler
    async def decided(
        self, request: ApprovalRequest, decision: Decision, ctx: WorkflowContext[Work, Outcome]
    ) -> None:
        await self.record(request, decision)
        match decision.action:
            case "approve":
                await ctx.send_message(Work(), target_id="architect")
            case "revise":
                await ctx.send_message(Work(decision.comment), target_id="product_owner")
            case _:
                await self.finish(ctx, "stopped", decision.comment or "stopped at the scope gate")


class ReleaseGate(Gate):
    @handler
    async def ask_human(self, request: ApprovalRequest, ctx: WorkflowContext) -> None:
        await ctx.request_info(request, Decision)

    @response_handler
    async def decided(
        self, request: ApprovalRequest, decision: Decision, ctx: WorkflowContext[Work, Outcome]
    ) -> None:
        await self.record(request, decision)
        ctx.set_state("rework", 0)  # a human stepped in, so the team gets a fresh rework budget
        problem = ctx.get_state("last_problem", "") if request.gate == "help_needed" else ""
        feedback = f"{decision.comment}\n\n{problem}".strip()
        match decision.action:
            case "approve":
                await self.finish(ctx, "released")
            case "revise":
                await ctx.send_message(Work(feedback), target_id="developer")
            case "fix-tests":
                await ctx.send_message(Work(feedback), target_id="qa")
            case _:
                await self.finish(ctx, "stopped", decision.comment or f"stopped at {request.gate}")


def build_workflow(
    team: dict[str, Agent],
    ws: Workspace,
    runner: Runner,
    storage: CheckpointStorage | None = None,
    max_rework: int = 3,
    token_budget: int = 500_000,
) -> Workflow:
    po = ProductOwner("product_owner", ws, team["product_owner"], token_budget)
    ba = BusinessAnalyst("business_analyst", ws, team["business_analyst"], token_budget)
    scope = ScopeGate("scope_gate", ws)
    architect = Architect("architect", ws, team["architect"], token_budget)
    qa = QA("qa", ws, team["qa"], token_budget)
    dev = Developer("developer", ws, team["developer"], token_budget)
    tests = RunTests("run_tests", ws, runner, max_rework)
    reviewer = Reviewer("reviewer", ws, team["reviewer"], token_budget, max_rework)
    release = ReleaseGate("release_gate", ws)
    return (
        WorkflowBuilder(
            name=WORKFLOW_NAME,
            start_executor=po,
            checkpoint_storage=storage,
            output_from=[scope, release],
            max_iterations=1_000_000,  # counts across pauses; the rework and token limits bound the loops
        )
        .add_edge(po, ba)
        .add_edge(ba, scope)
        .add_edge(scope, architect)
        .add_edge(scope, po)
        .add_edge(architect, qa)
        .add_edge(qa, dev)
        .add_edge(dev, tests)
        .add_edge(tests, dev)
        .add_edge(tests, reviewer)
        .add_edge(tests, release)
        .add_edge(reviewer, dev)
        .add_edge(reviewer, release)
        .add_edge(release, dev)
        .add_edge(release, qa)
        .build()
    )
