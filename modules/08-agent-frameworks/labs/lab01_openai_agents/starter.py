"""Lab 01: the refund desk on the OpenAI Agents SDK. Follow the steps in README.md."""
# ruff: noqa: F401 - the imports are the ones the finished lab needs

import asyncio
import os
from collections.abc import Callable
from typing import Any

from agents import (
    Agent,
    GuardrailFunctionOutput,
    InputGuardrailTripwireTriggered,
    Model,
    RunConfig,
    RunContextWrapper,
    Runner,
    Session,
    function_tool,
    input_guardrail,
)
from refund_desk import APPROVAL_LIMIT, POLICY, Decision, RefundDesk
from scripted_model import ScriptedModel

Desk = RunContextWrapper[RefundDesk]
# Receives the tool's name and its raw JSON arguments. True means go ahead.
Approver = Callable[[str, str], bool]


async def needs_approval(ctx: Desk, args: dict[str, Any], call_id: str) -> bool:
    """A person must approve refunds above the limit."""
    raise NotImplementedError("Step 3: decide whether this call needs a person")


def explain_error(ctx: Desk, error: Exception) -> str:
    """What the model is told when a tool raises. The SDK's default hides the reason."""
    raise NotImplementedError("Step 1: turn the error into text for the model")


@function_tool(failure_error_function=explain_error)
def get_order(ctx: Desk, order_id: str) -> str:
    """Look up an order's item, total and days since delivery.

    Args:
        order_id: The order number, such as A-100.
    """
    raise NotImplementedError("Step 1: read the order through ctx.context")


# Step 3: this tool also needs your approval rule.
@function_tool(failure_error_function=explain_error)
def issue_refund(ctx: Desk, order_id: str, amount: int | float) -> str:
    """Send money back to the customer. This cannot be undone.

    Args:
        order_id: The order number, such as A-100.
        amount: Dollars to refund, at most the order total.
    """
    raise NotImplementedError("Step 1: refund through ctx.context")


@input_guardrail(run_in_parallel=False)
async def no_card_numbers(ctx: Desk, agent: Agent, user_input: Any) -> GuardrailFunctionOutput:
    """Stop before the model sees a payment card number."""
    raise NotImplementedError("Step 4: trip on a 13 to 16 digit card number")


def build_agents(model: str | Model | None) -> Agent[RefundDesk]:
    """The triage agent, which can hand the conversation to the refund agent."""
    raise NotImplementedError("Step 2: build the refunds agent, then triage with a handoff to it")


async def handle(
    message: str,
    desk: RefundDesk,
    model: str | Model | None,
    approve: Approver,
    session: Session | None = None,
) -> Decision | str:
    """Run to completion, pausing for `approve` whenever a tool call needs a person."""
    raise NotImplementedError("Step 5: run, answer interruptions, resume")


DEMO = [
    ("transfer_to_refunds", {}),
    ("get_order", {"order_id": "A-200"}),
    ("issue_refund", {"order_id": "A-200", "amount": 1200}),
    Decision(
        order_id="A-200", action="refunded", amount=1200, message="Your $1,200 is on its way."
    ),
]


def main() -> None:
    # This SDK has its own model layer, so get_llm() does not apply here.
    online = bool(os.getenv("OPENAI_API_KEY"))
    if not online:
        print("[offline] no OPENAI_API_KEY, replaying a scripted model\n")
    model = os.getenv("LLM_MODEL") if online else ScriptedModel(DEMO)

    def approve(tool: str, arguments: str) -> bool:
        print(f"approval requested: {tool}({arguments}) -> approved")
        return True

    desk = RefundDesk()
    message = "My laptop from order A-200 arrived with a cracked screen. I want my money back."
    print(asyncio.run(handle(message, desk, model, approve)))
    print("ledger:", desk.refunds)


if __name__ == "__main__":
    main()
