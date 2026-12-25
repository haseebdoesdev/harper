"""Lab 01: the refund desk on the OpenAI Agents SDK."""

import asyncio
import os
import re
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
    return args["amount"] > APPROVAL_LIMIT


def explain_error(ctx: Desk, error: Exception) -> str:
    """What the model is told when a tool raises. The SDK's default hides the reason."""
    if isinstance(error, ValueError):
        return f"Refused: {error}"  # our own rules: safe to show, and the model needs them
    return "The tool failed. Do not retry."  # anything else could leak internals


@function_tool(failure_error_function=explain_error)
def get_order(ctx: Desk, order_id: str) -> str:
    """Look up an order's item, total and days since delivery.

    Args:
        order_id: The order number, such as A-100.
    """
    return ctx.context.get_order(order_id).model_dump_json()


# `int | float`, not `float`: the SDK pauses for approval when validation changes an
# argument, and `float` would turn the model's 59 into 59.0.
@function_tool(needs_approval=needs_approval, failure_error_function=explain_error)
def issue_refund(ctx: Desk, order_id: str, amount: int | float) -> str:
    """Send money back to the customer. This cannot be undone.

    Args:
        order_id: The order number, such as A-100.
        amount: Dollars to refund, at most the order total.
    """
    return ctx.context.issue_refund(order_id, amount)


@input_guardrail(run_in_parallel=False)
async def no_card_numbers(ctx: Desk, agent: Agent, user_input: Any) -> GuardrailFunctionOutput:
    """Stop before the model sees a payment card number."""
    found = re.search(r"\b(?:\d[ -]?){13,16}\b", str(user_input)) is not None
    return GuardrailFunctionOutput(output_info={"card_number": found}, tripwire_triggered=found)


def build_agents(model: str | Model | None) -> Agent[RefundDesk]:
    """The triage agent, which can hand the conversation to the refund agent."""
    refunds = Agent[RefundDesk](
        name="refunds",
        handoff_description="Handles refund and return requests for an existing order.",
        instructions=POLICY,
        tools=[get_order, issue_refund],
        output_type=Decision,
        model=model,
    )
    return Agent[RefundDesk](
        name="triage",
        instructions="Answer shop questions briefly. Hand refund requests to the refunds agent.",
        handoffs=[refunds],
        input_guardrails=[no_card_numbers],
        model=model,
    )


async def handle(
    message: str,
    desk: RefundDesk,
    model: str | Model | None,
    approve: Approver,
    session: Session | None = None,
) -> Decision | str:
    """Run to completion, pausing for `approve` whenever a tool call needs a person."""
    config = RunConfig(tracing_disabled=True)
    agent = build_agents(model)
    try:
        result = await Runner.run(
            agent, message, context=desk, run_config=config, session=session, max_turns=8
        )
        while result.interruptions:
            state = result.to_state()
            for item in result.interruptions:
                if approve(item.name or "", item.arguments or "{}"):
                    state.approve(item)
                else:
                    state.reject(item, rejection_message="A supervisor declined this refund.")
            result = await Runner.run(agent, state, run_config=config, session=session)
    except InputGuardrailTripwireTriggered:
        return "Please remove the card number and send your message again."
    return result.final_output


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
