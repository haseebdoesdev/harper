"""Lab 03: the refund desk on Pydantic AI. Follow the steps in README.md."""
# ruff: noqa: F401 - the imports are the ones the finished lab needs

import os
from collections.abc import Callable
from typing import Any

from pydantic_ai import (
    Agent,
    ApprovalRequired,
    DeferredToolRequests,
    DeferredToolResults,
    ModelRetry,
    RunContext,
    ToolDenied,
    UsageLimits,
)
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, FunctionModel
from refund_desk import APPROVAL_LIMIT, POLICY, Decision, RefundDesk

# Receives the tool's name and its arguments. True means go ahead.
Approver = Callable[[str, dict[str, Any]], bool]

LIMITS = UsageLimits(request_limit=8, tool_calls_limit=10)

agent = Agent(
    deps_type=RefundDesk,
    # Step 3: a run that pauses for approval ends with DeferredToolRequests instead.
    output_type=Decision,
    instructions=POLICY,
    retries=2,
)


@agent.tool
def get_order(ctx: RunContext[RefundDesk], order_id: str) -> dict[str, Any]:
    """Look up an order's item, total and days since delivery.

    Args:
        order_id: The order number, such as A-100.
    """
    raise NotImplementedError("Step 1: look up through ctx.deps; raise ModelRetry for a bad number")


@agent.tool
def issue_refund(ctx: RunContext[RefundDesk], order_id: str, amount: float) -> str:
    """Send money back to the customer. This cannot be undone.

    Args:
        order_id: The order number, such as A-100.
        amount: Dollars to refund, at most the order total.
    """
    raise NotImplementedError("Steps 1 and 3: refund through ctx.deps; large amounts need approval")


@agent.output_validator
def matches_ledger(
    ctx: RunContext[RefundDesk], output: Decision | DeferredToolRequests
) -> Decision | DeferredToolRequests:
    """Reject a decision that claims something the ledger does not show."""
    raise NotImplementedError("Step 4: raise ModelRetry when the decision contradicts the ledger")


def handle(message: str, desk: RefundDesk, model: Model | str, approve: Approver) -> Decision:
    """Run to completion, pausing for `approve` whenever a tool call needs a person."""
    raise NotImplementedError("Steps 2 and 3: run, answer deferred approvals, resume")


def scripted_model() -> FunctionModel:
    """Plays the laptop refund. A FunctionModel is a function from messages to a response."""
    turns = iter(
        [
            ("get_order", {"order_id": "A-200"}),
            ("issue_refund", {"order_id": "A-200", "amount": 1200}),
            (
                "final_result",  # the tool Pydantic AI adds to carry the typed output
                {
                    "order_id": "A-200",
                    "action": "refunded",
                    "amount": 1200,
                    "message": "Your $1,200 is on its way.",
                },
            ),
        ]
    )

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        name, args = next(turns)
        return ModelResponse(parts=[ToolCallPart(name, args)])

    return FunctionModel(respond)


def main() -> None:
    # This framework has its own model layer, so get_llm() does not apply here.
    model: Model | str = os.getenv("PYDANTIC_AI_MODEL", "")
    if not model:
        print("[offline] no PYDANTIC_AI_MODEL, replaying a scripted model\n")
        model = scripted_model()

    def approve(tool: str, args: dict[str, Any]) -> bool:
        print(f"approval requested: {tool}({args}) -> approved")
        return True

    desk = RefundDesk()
    message = "My laptop from order A-200 arrived with a cracked screen. I want my money back."
    print(handle(message, desk, model, approve))
    print("ledger:", desk.refunds)


if __name__ == "__main__":
    main()
