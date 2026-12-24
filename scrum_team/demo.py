"""Scripted agents for `--demo` and the tests.

The graph, the gates, the checks and the sandbox are the real ones; only the model is replaced.
The first implementation has a real bug, so the rework loop runs too.
"""

from collections.abc import Awaitable
from typing import Any

from agent_framework import BaseChatClient, ChatResponse, FunctionInvocationLayer, Message
from pydantic import BaseModel

from .models import (
    AcceptanceCriterion,
    Backlog,
    Design,
    FeatureBrief,
    Implementation,
    Module,
    Review,
    SourceFile,
    TestLink,
    TestSuite,
    UserStory,
)

USAGE = 0  # tokens reported per call

PROMO = '''"""Promo code rules. Amounts are in cents, so no rounding surprises from floats."""


class UnknownPromoCode(ValueError):
    pass


def discount(subtotal_cents: int, code: str) -> int:
    if code == "SAVE10":
        return subtotal_cents // 10
    if code == "FRESH5":
        return 500 if subtotal_cents {op} 3000 else 0
    raise UnknownPromoCode(f"Unknown promo code: {{code}}")
'''

API = '''"""HTTP endpoint for promo codes."""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from promo import UnknownPromoCode, discount

app = FastAPI()


class Basket(BaseModel):
    subtotal_cents: int = Field(ge=0)
    code: str


@app.post("/basket/promo")
def apply_promo(basket: Basket) -> dict[str, int]:
    try:
        off = discount(basket.subtotal_cents, basket.code)
    except UnknownPromoCode as e:
        raise HTTPException(422, str(e)) from e
    return {"discount_cents": off, "total_cents": basket.subtotal_cents - off}
'''

TESTS = '''from fastapi.testclient import TestClient

from promo_api import app

client = TestClient(app)


def post(subtotal, code):
    return client.post("/basket/promo", json={"subtotal_cents": subtotal, "code": code})


def test_save10_takes_ten_percent():
    assert post(2000, "SAVE10").json() == {"discount_cents": 200, "total_cents": 1800}


def test_fresh5_applies_at_exactly_30():
    assert post(3000, "FRESH5").json() == {"discount_cents": 500, "total_cents": 2500}


def test_fresh5_does_not_apply_below_30():
    assert post(2999, "FRESH5").json() == {"discount_cents": 0, "total_cents": 2999}


def test_unknown_code_is_rejected():
    response = post(2000, "NOPE")
    assert response.status_code == 422
    assert response.json()["detail"] == "Unknown promo code: NOPE"
'''


def _implementation(op: str) -> Implementation:
    files = [SourceFile(path="src/promo.py", content=PROMO.format(op=op)),
             SourceFile(path="src/promo_api.py", content=API)]  # fmt: skip
    return Implementation(files=files, notes="", test_dispute="")


def _ac(id: str, given: str, then: str) -> AcceptanceCriterion:
    return AcceptanceCriterion(id=id, given=given, when="the customer applies the code", then=then)


def answer(role: str, prompt: str) -> BaseModel:
    match role:
        case "product_owner":
            return FeatureBrief(
                title="Promo codes at checkout",
                problem="Customers cannot use the promo codes that marketing hands out.",
                in_scope=["Apply SAVE10 or FRESH5 to a basket through an API endpoint"],
                out_of_scope=["Managing codes", "Combining codes"],
                assumptions=["Amounts are sent in cents", "FRESH5 below 30.00 gives no discount, not an error"],
                open_questions=["Do codes expire?"],
            )
        case "business_analyst":
            return Backlog(stories=[
                UserStory(id="US-1", story="As a customer I get a discount for a valid code", acceptance_criteria=[
                    _ac("AC-1", "a basket of 20.00 and SAVE10", "2.00 is taken off"),
                    _ac("AC-2", "a basket of exactly 30.00 and FRESH5", "5.00 is taken off"),
                    _ac("AC-3", "a basket of 29.99 and FRESH5", "nothing is taken off"),
                ]),
                UserStory(id="US-2", story="As a customer I am told when a code is unknown", acceptance_criteria=[
                    _ac("AC-4", "a basket of 20.00 and NOPE", "status 422 and 'Unknown promo code: NOPE'"),
                ]),
            ])  # fmt: skip
        case "architect":
            return Design(
                overview="A pure pricing rule module behind one FastAPI route.",
                modules=[
                    Module(path="src/promo.py", purpose="Promo rules",
                           public_interface="discount(subtotal_cents: int, code: str) -> int; raises UnknownPromoCode"),
                    Module(path="src/promo_api.py", purpose="HTTP API",
                           public_interface="app; POST /basket/promo {subtotal_cents, code} -> "
                                            "{discount_cents, total_cents}; 422 for unknown codes"),
                ],
                decisions=["Money is integer cents"],
                risks=["Codes are hard-coded until code management is in scope"],
            )  # fmt: skip
        case "qa":
            return TestSuite(
                files=[SourceFile(path="tests/test_promo_api.py", content=TESTS)],
                coverage=[
                    TestLink(criterion_id="AC-1", test_functions=["test_save10_takes_ten_percent"]),
                    TestLink(criterion_id="AC-2", test_functions=["test_fresh5_applies_at_exactly_30"]),
                    TestLink(criterion_id="AC-3", test_functions=["test_fresh5_does_not_apply_below_30"]),
                    TestLink(criterion_id="AC-4", test_functions=["test_unknown_code_is_rejected"]),
                ],
            )
        case "developer":
            # Off by one at the 30.00 boundary until the test output comes back.
            return _implementation(">=" if "feedback_to_address" in prompt else ">")
        case "reviewer":
            return Review(summary="Meets AC-1 to AC-4.", findings=[])
    raise ValueError(role)


class DemoClient(FunctionInvocationLayer, BaseChatClient):
    def __init__(self, role: str) -> None:
        super().__init__()
        self.role = role

    def _inner_get_response(
        self, *, messages: Any, stream: bool, options: Any, **kwargs: Any
    ) -> Awaitable[ChatResponse]:
        async def respond() -> ChatResponse:
            text = answer(self.role, messages[-1].text).model_dump_json()
            return ChatResponse(
                messages=Message("assistant", [text]),
                usage_details={"total_token_count": USAGE},
                response_format=options.get("response_format"),
            )

        return respond()
