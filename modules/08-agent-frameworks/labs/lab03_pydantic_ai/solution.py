"""Lab 03: the refund desk on Pydantic AI."""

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
    # The run ends with a Decision, or pauses with the calls that need a person.
    output_type=[Decision, DeferredToolRequests],
    instructions=POLICY,
    retries=2,
)


@agent.tool
def get_order(ctx: RunContext[RefundDesk], order_id: str) -> dict[str, Any]:
    """Look up an order's item, total and days since delivery.

    Args:
        order_id: The order number, such as A-100.
    """
    try:
        return ctx.deps.get_order(order_id).model_dump()
    except ValueError as e:
        raise ModelRetry(f"{e}. Check the number against the customer's message.") from e


@agent.tool
def issue_refund(ctx: RunContext[RefundDesk], order_id: str, amount: float) -> str:
    """Send money back to the customer. This cannot be undone.

    Args:
        order_id: The order number, such as A-100.
        amount: Dollars to refund, at most the order total.
    """
    if amount > APPROVAL_LIMIT and not ctx.tool_call_approved:
        raise ApprovalRequired()
    try:
        return ctx.deps.issue_refund(order_id, amount)
    except ValueError as e:
        # A rule said no. Retrying cannot help, so report it as an ordinary result.
        return f"Refund refused: {e}"


@agent.output_validator
def matches_ledger(
    ctx: RunContext[RefundDesk], output: Decision | DeferredToolRequests
) -> Decision | DeferredToolRequests:
    """Reject a decision that claims something the ledger does not show."""
    if isinstance(output, Decision):
        paid = ctx.deps.refunds.get(output.order_id, 0.0)
        claimed = output.amount if output.action == "refunded" else 0.0
        if claimed != paid:
            raise ModelRetry(f"You claimed {claimed:.2f} was refunded; the ledger says {paid:.2f}.")
    return output


def handle(message: str, desk: RefundDesk, model: Model | str, approve: Approver) -> Decision:
    """Run to completion, pausing for `approve` whenever a tool call needs a person."""
    result = agent.run_sync(message, deps=desk, model=model, usage_limits=LIMITS)
    while isinstance(result.output, DeferredToolRequests):
        answers = DeferredToolResults()
        for call in result.output.approvals:
            ok = approve(call.tool_name, call.args_as_dict())
            answers.approvals[call.tool_call_id] = ok or ToolDenied("A supervisor declined this.")
        result = agent.run_sync(
            message_history=result.all_messages(),
            deferred_tool_results=answers,
            deps=desk,
            model=model,
            usage=result.usage,  # the limits cover the whole case, not each half
            usage_limits=LIMITS,
        )
    return result.output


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
