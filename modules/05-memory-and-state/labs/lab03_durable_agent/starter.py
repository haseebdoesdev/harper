"""An agent that can be killed at any moment and picks up where it left off."""

# ruff: noqa: F401  (you will need these imports as you fill in the steps)

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel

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

# Set while a tool runs. A tool that calls an external service passes it along, so the
# service can recognise a repeat of the same request.
idempotency_key: ContextVar[str] = ContextVar("idempotency_key")


def message_to_json(m: Message) -> str:
    """Serialize a message, including the provider's own blocks."""
    raise NotImplementedError(
        "Step 1: dump every field; pydantic blocks need model_dump(mode='json', exclude_unset=True)"
    )


def message_from_json(text: str) -> Message:
    """The inverse of `message_to_json`. Native blocks come back as plain dicts."""
    raise NotImplementedError("Step 1: rebuild ToolCall objects and the native tuple")


class RunStore:
    """An append-only log of messages per run, plus a journal of tool attempts."""

    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path)
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS messages (
                run_id TEXT, seq INTEGER, body TEXT NOT NULL, PRIMARY KEY (run_id, seq));
            CREATE TABLE IF NOT EXISTS attempts (key TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS approvals (key TEXT PRIMARY KEY, approved INTEGER NOT NULL);
            """
        )

    def load(self, run_id: str) -> list[Message]:
        """The committed messages of a run, oldest first. Empty for an unknown run."""
        raise NotImplementedError("Step 2: this run's messages in seq order")

    def append(self, run_id: str, seq: int, message: Message) -> None:
        """Commit message number `seq`. Raises IntegrityError if another worker already did."""
        raise NotImplementedError("Step 2: insert one row in its own transaction")

    def begin_attempt(self, key: str) -> bool:
        """Record that a tool call is about to run. False if it was already started before."""
        raise NotImplementedError("Step 4: INSERT OR IGNORE the key, report whether it was new")

    def approval(self, key: str) -> bool | None:
        """The human decision for a tool call, or None if there is none yet."""
        raise NotImplementedError("Step 5: True, False, or None when there is no decision")

    def decide(self, key: str, approved: bool) -> None:
        """Record a human decision. The first one stands."""
        raise NotImplementedError("Step 5: record the first decision only")


@dataclass
class RunState:
    status: Literal["done", "waiting"]
    text: str = ""
    pending: dict[str, ToolCall] = field(default_factory=dict)


class DurableAgent:
    """`run` starts a run or continues it: the log decides which.

    `retry_safe` names tools that may run twice without harm (reads, or writes that honour
    the idempotency key). `needs_approval` names tools a human must approve first.
    """

    def __init__(
        self,
        llm: LLM,
        store: RunStore,
        tools: Iterable[Tool],
        *,
        retry_safe: Iterable[str] = (),
        needs_approval: Iterable[str] = (),
        system: str = "",
        max_steps: int = 10,
    ):
        self.llm = llm
        self.store = store
        self.tools = ToolRegistry(tools)
        self.retry_safe = set(retry_safe)
        self.needs_approval = set(needs_approval)
        self.system = system
        self.max_steps = max_steps

    def run(self, run_id: str, task: str) -> RunState:
        """Advance the run until it finishes or needs a human, committing every step."""
        raise NotImplementedError(
            "Step 3: load, commit the task if new, then loop: finish pending calls, call the model"
        )

    def _waiting(self, key: str, tool_call: ToolCall) -> bool:
        """True if the call needs a decision that has not been made."""
        raise NotImplementedError(
            "Step 5: does this call need approval that nobody has given or refused yet?"
        )

    def _pending(
        self, run_id: str, turn: int, finished: int, requested: list[ToolCall]
    ) -> dict[str, ToolCall]:
        """Every unfinished call of this turn that is still waiting, keyed for `decide`."""
        raise NotImplementedError(
            "Step 5: every unfinished call of this turn that is still waiting, by key"
        )

    def _execute(self, key: str, tool_call: ToolCall) -> Message:
        """Run one call, unless it was denied or an unsafe earlier attempt may have worked."""
        raise NotImplementedError(
            "Step 4: check approval, begin the attempt, refuse unsafe repeats, set the key, run"
        )


class PaymentService:
    """Stands in for an external API that honours idempotency keys."""

    def __init__(self) -> None:
        self.refunds: dict[str, dict[str, Any]] = {}

    def refund(self, order_id: str, amount: float, key: str) -> dict[str, Any]:
        return self.refunds.setdefault(
            key,
            {"refund_id": f"rf_{len(self.refunds) + 1}", "order_id": order_id, "amount": amount},
        )


class Crash(BaseException):
    """Simulates the process dying: unlike Exception, nothing in the agent catches it."""


def main() -> None:
    payments = PaymentService()
    crash_once = iter([True])

    @tool
    def refund(order_id: str, amount: float) -> dict[str, Any]:
        """Refund an order."""
        receipt = payments.refund(order_id, amount, idempotency_key.get())
        if next(crash_once, False):
            raise Crash("power cut after the money moved, before the result was saved")
        return receipt

    llm = get_llm(
        fallback=[
            call("refund", order_id="A-1042", amount=30.0),
            "Refunded 30.00 for order A-1042 (rf_1).",
        ]
    )
    store = RunStore()
    agent = DurableAgent(llm, store, [refund], retry_safe=["refund"], needs_approval=["refund"])
    task = "Refund 30.00 for order A-1042."

    state = agent.run("run-1", task)
    print("1.", state.status, {k: (c.name, c.args) for k, c in state.pending.items()})
    for key in state.pending:
        store.decide(key, approved=True)
    try:
        agent.run("run-1", task)
    except Crash as e:
        print("2. crashed:", e)
    state = agent.run("run-1", task)
    print("3.", state.status, "-", state.text)
    print("refunds made:", len(payments.refunds))


if __name__ == "__main__":
    main()
