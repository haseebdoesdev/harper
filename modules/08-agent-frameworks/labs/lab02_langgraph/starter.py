"""Lab 02: the refund desk as a LangGraph state machine that survives a restart. Follow README.md."""
# ruff: noqa: F401 - the imports are the ones the finished lab needs

from collections.abc import Callable
from typing import Any, Literal, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel
from refund_desk import APPROVAL_LIMIT, RETURN_WINDOW_DAYS, RefundDesk

from aiprep import LLM, get_llm


class Request(BaseModel):
    """What the model extracts from the customer's message."""

    order_id: str | None
    wants_refund: bool


class State(TypedDict, total=False):
    """Everything the graph knows. Plain values only, so any checkpointer can save it."""

    message: str
    order_id: str | None
    wants_refund: bool
    total: float
    days_since_delivery: int
    approved: bool
    action: Literal["refunded", "denied"]
    amount: float
    reason: str
    reply: str


def make_nodes(llm: LLM, desk: RefundDesk) -> dict[str, Callable[[State], dict[str, Any]]]:
    """The nodes. Each takes the state and returns only the keys it changes."""

    def understand(state: State) -> dict[str, Any]:
        raise NotImplementedError("Step 1: extract a Request with llm.parse")

    def look_up(state: State) -> dict[str, Any]:
        raise NotImplementedError("Step 1: load the order, or deny with a reason")

    def ask_human(state: State) -> dict[str, Any]:
        raise NotImplementedError("Step 4: interrupt() with the order id and amount")

    def refund(state: State) -> dict[str, Any]:
        raise NotImplementedError("Step 1: refund, safely if this runs twice")

    def write_reply(state: State) -> dict[str, Any]:
        raise NotImplementedError("Step 1: tell the model the outcome and ask for a reply")

    return {
        "understand": understand,
        "look_up": look_up,
        "ask_human": ask_human,
        "refund": refund,
        "write_reply": write_reply,
    }


def after_understand(state: State) -> Literal["look_up", "write_reply"]:
    raise NotImplementedError("Step 2: choose the next node")


def after_look_up(state: State) -> Literal["ask_human", "refund", "write_reply"]:
    raise NotImplementedError("Step 2: choose the next node")


def after_human(state: State) -> Literal["refund", "write_reply"]:
    raise NotImplementedError("Step 2: choose the next node")


def build_graph(
    llm: LLM, desk: RefundDesk, checkpointer: BaseCheckpointSaver
) -> CompiledStateGraph:
    raise NotImplementedError("Step 3: add nodes and edges, compile with the checkpointer")


def _config(thread_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}}


def start(graph: CompiledStateGraph, thread_id: str, message: str) -> dict[str, Any]:
    """Begin a case. The result has `__interrupt__` when it is waiting for a person."""
    raise NotImplementedError("Step 3: invoke the graph on this thread")


def pending_approval(graph: CompiledStateGraph, thread_id: str) -> dict[str, Any] | None:
    """What a paused case is asking for, or None. Reads only the checkpoint."""
    raise NotImplementedError("Step 5: read the interrupt from the saved state")


def resume(graph: CompiledStateGraph, thread_id: str, approved: bool) -> dict[str, Any]:
    """Continue a paused case with the person's answer."""
    raise NotImplementedError("Step 5: refuse if nothing is pending, else resume with Command")


def main() -> None:
    llm = get_llm(
        fallback=[
            Request(order_id="A-200", wants_refund=True),
            "We are sorry about the screen. Your $1,200.00 refund is on its way.",
        ]
    )
    desk, checkpointer = RefundDesk(), InMemorySaver()
    graph = build_graph(llm, desk, checkpointer)
    start(graph, "case-1", "My laptop (order A-200) arrived with a cracked screen. Refund it.")
    print("paused, waiting on:", pending_approval(graph, "case-1"))

    # A new graph object stands in for a new process: only the checkpointer carries over.
    graph = build_graph(llm, desk, checkpointer)
    print("reply:", resume(graph, "case-1", approved=True)["reply"])
    print("ledger:", desk.refunds)
    path = [s.next[0] for s in reversed(list(graph.get_state_history(_config("case-1")))) if s.next]
    print("path:", " -> ".join(path))


if __name__ == "__main__":
    main()
