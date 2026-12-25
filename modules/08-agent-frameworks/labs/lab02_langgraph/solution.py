"""Lab 02: the refund desk as a LangGraph state machine that survives a restart."""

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
        request = llm.parse(
            state["message"], Request, system="Extract the order number and what is wanted."
        )
        return {"order_id": request.order_id, "wants_refund": request.wants_refund}

    def look_up(state: State) -> dict[str, Any]:
        try:
            order = desk.get_order(state["order_id"] or "")
        except ValueError as e:
            return {"action": "denied", "amount": 0.0, "reason": str(e)}
        if order.days_since_delivery > RETURN_WINDOW_DAYS:
            reason = f"delivered {order.days_since_delivery} days ago"
            return {"action": "denied", "amount": 0.0, "reason": reason}
        return {"total": order.total, "days_since_delivery": order.days_since_delivery}

    def ask_human(state: State) -> dict[str, Any]:
        # On resume this node runs again from its first line, so nothing before
        # interrupt() may have a side effect.
        approved = interrupt({"order_id": state["order_id"], "amount": state["total"]})
        if approved:
            return {"approved": True}
        return {"approved": False, "action": "denied", "amount": 0.0, "reason": "not approved"}

    def refund(state: State) -> dict[str, Any]:
        # The ledger, not the graph, remembers whether money moved: this node may run
        # twice if the process dies after paying and before the checkpoint is saved.
        if state["order_id"] not in desk.refunds:
            desk.issue_refund(state["order_id"], state["total"])
        return {"action": "refunded", "amount": state["total"], "reason": "within policy"}

    def write_reply(state: State) -> dict[str, Any]:
        if not state["wants_refund"]:
            facts = "This desk only handles refunds. Ask what they would like refunded."
        else:
            facts = (
                f"Order {state['order_id']}: {state['action']}, "
                f"${state['amount']:.2f}, {state['reason']}."
            )
        prompt = (
            f"Customer wrote: {state['message']}\nOutcome: {facts}\nWrite a two-sentence reply."
        )
        return {"reply": llm.complete(prompt).text}

    return {
        "understand": understand,
        "look_up": look_up,
        "ask_human": ask_human,
        "refund": refund,
        "write_reply": write_reply,
    }


def after_understand(state: State) -> Literal["look_up", "write_reply"]:
    return "look_up" if state["wants_refund"] else "write_reply"


def after_look_up(state: State) -> Literal["ask_human", "refund", "write_reply"]:
    if state.get("action") == "denied":
        return "write_reply"
    return "ask_human" if state["total"] > APPROVAL_LIMIT else "refund"


def after_human(state: State) -> Literal["refund", "write_reply"]:
    return "refund" if state["approved"] else "write_reply"


def build_graph(
    llm: LLM, desk: RefundDesk, checkpointer: BaseCheckpointSaver
) -> CompiledStateGraph:
    graph = StateGraph(State)
    for name, node in make_nodes(llm, desk).items():
        graph.add_node(name, node)
    graph.add_edge(START, "understand")
    graph.add_conditional_edges("understand", after_understand)
    graph.add_conditional_edges("look_up", after_look_up)
    graph.add_conditional_edges("ask_human", after_human)
    graph.add_edge("refund", "write_reply")
    graph.add_edge("write_reply", END)
    return graph.compile(checkpointer=checkpointer)


def _config(thread_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}}


def start(graph: CompiledStateGraph, thread_id: str, message: str) -> dict[str, Any]:
    """Begin a case. The result has `__interrupt__` when it is waiting for a person."""
    return graph.invoke({"message": message}, _config(thread_id))


def pending_approval(graph: CompiledStateGraph, thread_id: str) -> dict[str, Any] | None:
    """What a paused case is asking for, or None. Reads only the checkpoint."""
    interrupts = graph.get_state(_config(thread_id)).interrupts
    return interrupts[0].value if interrupts else None


def resume(graph: CompiledStateGraph, thread_id: str, approved: bool) -> dict[str, Any]:
    """Continue a paused case with the person's answer."""
    if pending_approval(graph, thread_id) is None:
        raise ValueError(f"case {thread_id!r} is not waiting for approval")
    return graph.invoke(Command(resume=approved), _config(thread_id))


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
