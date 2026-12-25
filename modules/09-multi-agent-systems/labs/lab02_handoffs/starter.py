"""Lab 02: specialists that hand a live conversation to each other. Follow README.md."""
# ruff: noqa: F401 - the imports are the ones the finished lab needs

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from aiprep import (
    LLM,
    LLMError,
    Message,
    StepLimitExceeded,
    Tool,
    ToolCall,
    ToolRegistry,
    call,
    get_llm,
    tool,
)

PREFIX = "transfer_to_"


@dataclass(frozen=True)
class Specialist:
    """One role in the conversation. `can_transfer_to` lists the edges of the handoff graph."""

    name: str
    description: str
    instructions: str
    tools: Sequence[Tool] = ()
    can_transfer_to: Sequence[str] = ()


class Handoff(BaseModel):
    """What the current specialist writes for the next one."""

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(description="Why the other specialist should take over")
    summary: str = Field(description="Facts established so far: ids, amounts, what was tried")


@dataclass
class Reply:
    text: str
    agent: str
    path: list[str]  # every specialist that was active during this turn, in order


@dataclass
class Desk:
    """A conversation with one active specialist at a time."""

    llm: LLM
    specialists: dict[str, Specialist]
    active: str
    context: Literal["full", "brief"] = "full"
    max_handoffs: int = 3  # per customer message
    max_steps: int = 12
    messages: list[Message] = field(default_factory=list)

    def __post_init__(self) -> None:
        raise NotImplementedError("Step 1: reject names that are not in self.specialists")

    def transfer_tools(self) -> list[Tool]:
        """One transfer tool per edge leaving the active specialist."""
        raise NotImplementedError("Step 1: one Tool per allowed target")

    def hand_off(self, target: str, handoff: Handoff, customer_text: str) -> None:
        """Make `target` active and prepare the history it will see."""
        raise NotImplementedError("Step 3: switch specialist and prepare the history")

    def run_tools(
        self, calls: Sequence[ToolCall], handoffs_left: int
    ) -> tuple[str, Handoff] | None:
        """Answer every call from one turn. Returns the accepted transfer, if there was one."""
        raise NotImplementedError("Step 2: answer every call, accept at most one transfer")

    def send(self, text: str) -> Reply:
        """Handle one customer message. The active specialist carries over to the next one."""
        raise NotImplementedError("Step 4: loop until the active specialist replies")


@tool
def list_charges(account: str) -> list[dict]:
    """Recent charges on an account."""
    if account != "C-77":
        raise ValueError(f"no account {account!r}")
    return [{"date": "3 June", "amount": 40}, {"date": "3 June", "amount": 40}]


@tool
def line_status(account: str) -> str:
    """Whether the customer's broadband line is up, and why not if it is down."""
    return "Down since 09:10. Engineer on site, expected back by 14:00."


def broadband_desk(llm: LLM, context: Literal["full", "brief"] = "full") -> Desk:
    team = [
        Specialist(
            "triage",
            "Greets customers and finds the right specialist.",
            "You are the front desk of a broadband company. Ask for the account number if you "
            "do not have it, then transfer. Do not try to solve the problem yourself.",
            can_transfer_to=["billing", "technical"],
        ),
        Specialist(
            "billing",
            "Handles charges, refunds and plans.",
            "You handle billing. Transfer line faults to technical.",
            [list_charges],
            ["technical"],
        ),
        Specialist(
            "technical",
            "Handles outages, slow lines and equipment.",
            "You handle line faults. Transfer questions about money to billing.",
            [line_status],
            ["billing"],
        ),
    ]
    return Desk(llm, {s.name: s for s in team}, "triage", context)


def main() -> None:
    llm = get_llm(
        fallback=[
            call("transfer_to_billing", reason="Double charge.", summary="Account C-77."),
            call("list_charges", account="C-77"),
            "You were charged $40 twice on 3 June. I have flagged one for refund.",
            call("transfer_to_technical", reason="Line is down.", summary="Account C-77."),
            call("line_status", account="C-77"),
            "Your line has been down since 09:10. We expect it back by 14:00.",
        ]
    )
    desk = broadband_desk(llm)
    for text in (
        "Account C-77. I was charged twice this month.",
        "Thanks. Also, my internet is not working.",
    ):
        reply = desk.send(text)
        print(f"customer: {text}\n{reply.agent}: {reply.text}\n  path: {' -> '.join(reply.path)}\n")


if __name__ == "__main__":
    main()
