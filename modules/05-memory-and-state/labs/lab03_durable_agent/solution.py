"""An agent that can be killed at any moment and picks up where it left off."""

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
    native = None
    if m.native:
        provider, blocks = m.native
        native = [
            provider,
            [
                b.model_dump(mode="json", exclude_unset=True) if isinstance(b, BaseModel) else b
                for b in blocks
            ],
        ]
    return json.dumps(
        {
            "role": m.role,
            "content": m.content,
            "tool_calls": [{"name": c.name, "args": c.args, "id": c.id} for c in m.tool_calls],
            "tool_call_id": m.tool_call_id,
            "is_error": m.is_error,
            "native": native,
        }
    )


def message_from_json(text: str) -> Message:
    """The inverse of `message_to_json`. Native blocks come back as plain dicts."""
    data = json.loads(text)
    data["tool_calls"] = [ToolCall(**c) for c in data["tool_calls"]]
    data["native"] = tuple(data["native"]) if data["native"] else None
    return Message(**data)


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
        rows = self.db.execute("SELECT body FROM messages WHERE run_id = ? ORDER BY seq", (run_id,))
        return [message_from_json(body) for (body,) in rows]

    def append(self, run_id: str, seq: int, message: Message) -> None:
        """Commit message number `seq`. Raises IntegrityError if another worker already did."""
        with self.db:
            self.db.execute(
                "INSERT INTO messages VALUES (?, ?, ?)", (run_id, seq, message_to_json(message))
            )

    def begin_attempt(self, key: str) -> bool:
        """Record that a tool call is about to run. False if it was already started before."""
        with self.db:
            cursor = self.db.execute("INSERT OR IGNORE INTO attempts VALUES (?)", (key,))
        return cursor.rowcount == 1

    def approval(self, key: str) -> bool | None:
        """The human decision for a tool call, or None if there is none yet."""
        row = self.db.execute("SELECT approved FROM approvals WHERE key = ?", (key,)).fetchone()
        return None if row is None else bool(row[0])

    def decide(self, key: str, approved: bool) -> None:
        """Record a human decision. The first one stands."""
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO approvals VALUES (?, ?)", (key, int(approved)))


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
        messages = self.store.load(run_id)

        def commit(message: Message) -> None:
            self.store.append(run_id, len(messages), message)
            messages.append(message)

        if not messages:
            commit(Message.user(task))
        while True:
            turn = max((i for i, m in enumerate(messages) if m.role == "assistant"), default=None)
            if turn is not None:
                requested = messages[turn].tool_calls
                if not requested:
                    return RunState("done", messages[turn].content)
                finished = len(messages) - turn - 1
                for index, tool_call in list(enumerate(requested))[finished:]:
                    key = f"{run_id}/{turn}/{index}"
                    if self._waiting(key, tool_call):
                        return RunState(
                            "waiting", pending=self._pending(run_id, turn, finished, requested)
                        )
                    commit(self._execute(key, tool_call))
            if sum(m.role == "assistant" for m in messages) >= self.max_steps:
                raise StepLimitExceeded(self.max_steps, messages)
            response = self.llm.complete(messages, system=self.system, tools=list(self.tools))
            if response.stop_reason not in ("end_turn", "tool_use"):
                raise LLMError(f"agent stopped early: {response.stop_reason}")
            commit(response.to_message())

    def _waiting(self, key: str, tool_call: ToolCall) -> bool:
        """True if the call needs a decision that has not been made."""
        return tool_call.name in self.needs_approval and self.store.approval(key) is None

    def _pending(
        self, run_id: str, turn: int, finished: int, requested: list[ToolCall]
    ) -> dict[str, ToolCall]:
        """Every unfinished call of this turn that is still waiting, keyed for `decide`."""
        keys = {f"{run_id}/{turn}/{i}": c for i, c in enumerate(requested) if i >= finished}
        return {key: c for key, c in keys.items() if self._waiting(key, c)}

    def _execute(self, key: str, tool_call: ToolCall) -> Message:
        """Run one call, unless it was denied or an unsafe earlier attempt may have worked."""
        if tool_call.name in self.needs_approval and not self.store.approval(key):
            return Message.tool_result(tool_call, "Denied by a human reviewer.", True)
        first_try = self.store.begin_attempt(key)
        if not first_try and tool_call.name not in self.retry_safe:
            return Message.tool_result(
                tool_call,
                "Interrupted: this call was started but its outcome is unknown. It may have "
                "taken effect. Check before trying again.",
                True,
            )
        token = idempotency_key.set(key)
        try:
            return self.tools.execute(tool_call)
        finally:
            idempotency_key.reset(token)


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
