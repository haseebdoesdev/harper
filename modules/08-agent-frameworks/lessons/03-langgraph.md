# 3. LangGraph

The OpenAI SDK gives you a loop and lets the model choose the path. LangGraph asks you to draw the path. You
define steps and the edges between them, and in return you get guaranteed order, a saved checkpoint after every
step, and pauses that survive a restart. Everything here was run against `langgraph` 1.3.6 (December 2026).

## The idea: a program you can stop anywhere

An ordinary Python function keeps its state in local variables. If the process dies on line 40, everything is
gone. LangGraph's answer is to make state explicit:

- **State** is a dictionary with a declared shape. Everything the program knows is in it.
- **Nodes** are functions. Each receives the state and returns *only the keys it changed*.
- **Edges** say which node runs next, and can depend on the state.
- A **checkpointer** saves the state after every step.

Since the state is the whole truth and is saved between steps, the graph can stop after any node and continue
later, on another machine. Everything else follows from that.

## A first graph

```python
import operator
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph


class State(TypedDict):
    question: str
    notes: Annotated[list[str], operator.add]
    answer: str


def prices(state):
    return {"notes": ["price: $59"]}


def stock(state):
    return {"notes": ["in stock: 4"]}


def answer(state):
    return {"answer": " / ".join(state["notes"])}


g = StateGraph(State)
g.add_node(prices)
g.add_node(stock)
g.add_node(answer)
g.add_edge(START, "prices")
g.add_edge(START, "stock")
g.add_edge(["prices", "stock"], "answer")
g.add_edge("answer", END)
app = g.compile()

print(app.invoke({"question": "headphones?", "notes": []}))
for update in app.stream({"question": "headphones?", "notes": []}, stream_mode="updates"):
    print(update)
```

```
{'question': 'headphones?', 'notes': ['price: $59', 'in stock: 4'], 'answer': 'price: $59 / in stock: 4'}
{'prices': {'notes': ['price: $59']}}
{'stock': {'notes': ['in stock: 4']}}
{'answer': {'answer': 'price: $59 / in stock: 4'}}
```

`prices` and `stock` both follow `START`, so they run in the same step, in parallel. `answer` waits for both.
Notice there is no model anywhere. **LangGraph is an engine for stateful programs; a node that calls a model is
just a node that takes longer.** That is also why it is easy to test.

### Reducers

`Annotated[list[str], operator.add]` attaches a *reducer*: how to merge an update into the current value. Without
one, a new value replaces the old one. That is fine until two parallel nodes write the same key:

```
InvalidUpdateError At key 'note': Can receive only one value per step. Use an Annotated key to handle multiple values.
```

LangGraph refuses to guess which write wins. That error is a favour: in hand-written concurrent code, the same bug
silently loses data.

## Branching

A conditional edge is a function from state to the name of the next node:

```python
def after_look_up(state) -> Literal["ask_human", "refund", "write_reply"]:
    if state.get("action") == "denied":
        return "write_reply"
    return "ask_human" if state["total"] > APPROVAL_LIMIT else "refund"


graph.add_conditional_edges("look_up", after_look_up)
```

The `Literal` return type is not decoration. LangGraph reads it to learn the possible targets.

Here is the refund desk you will build in the lab:

```mermaid
flowchart TD
    START --> understand
    understand -- wants a refund --> look_up
    understand -- something else --> write_reply
    look_up -- not allowed --> write_reply
    look_up -- up to $100 --> refund
    look_up -- above $100 --> ask_human
    ask_human -- yes --> refund
    ask_human -- no --> write_reply
    refund --> write_reply
    write_reply --> END
```

Compare this with the previous lesson. There, the model was *told* to look the order up first and *chose* when to
refund. Here it is asked for two things only: extract the order number, and write a polite reply. The policy is code.
No phrasing of the customer's message can reach `refund` without passing `look_up`. For a process you can draw, this is
the better design whichever library you use.

## The loop, as a graph

Open-ended agents are possible too, since a graph may have cycles:

```python
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition


def get_order(order_id: str) -> str:
    """Look up an order."""
    return "headphones, 5 days ago"


wanted = {"name": "get_order", "args": {"order_id": "A-100"}, "id": "c1"}
model = GenericFakeChatModel(
    messages=iter([AIMessage("", tool_calls=[wanted]), AIMessage("They arrived 5 days ago.")])
)


def agent(state: MessagesState):
    return {"messages": [model.invoke(state["messages"])]}


g = StateGraph(MessagesState)
g.add_node(agent)
g.add_node("tools", ToolNode([get_order]))
g.add_edge(START, "agent")
g.add_conditional_edges("agent", tools_condition)
g.add_edge("tools", "agent")

result = g.compile().invoke({"messages": [HumanMessage("When did A-100 arrive?")]})
for m in result["messages"]:
    print(f"{m.type:5} {m.content or m.tool_calls}")
```

```
human When did A-100 arrive?
ai    [{'name': 'get_order', 'args': {'order_id': 'A-100'}, 'id': 'c1', 'type': 'tool_call'}]
tool  headphones, 5 days ago
ai    They arrived 5 days ago.
```

This is your module 03 loop drawn as two nodes and a cycle. `MessagesState` has a `messages` key whose reducer appends.
`tools_condition` goes to `tools` if the last message has tool calls and ends otherwise. With a real chat model you would
also call `model.bind_tools([get_order])` so it knows the tool exists.

If you want this loop ready-made, use `create_agent` from the `langchain` package. Many tutorials use
`langgraph.prebuilt.create_react_agent`, which is now deprecated in its favour.

A runaway cycle is stopped by `recursion_limit` with a `GraphRecursionError`. Set it on purpose:
`app.invoke(inputs, {"recursion_limit": 25})`.

## Checkpoints and threads

Compile with a checkpointer and name the conversation:

```python
app = g.compile(checkpointer=InMemorySaver())
app.invoke(inputs, {"configurable": {"thread_id": "case-1"}})
```

Each `thread_id` has its own saved history. From it you can read the current state (`get_state`), list every past step
(`get_state_history`), and re-run from an earlier checkpoint to ask "what if".

`InMemorySaver` disappears with the process, so it is for tests. For production, separate packages save to SQLite or
Postgres behind the same interface.

## Pausing for a person

Call `interrupt(value)` inside a node. The graph saves and stops. `value` goes to the caller. Later, resume with an
answer, and `interrupt` *returns* it:

```python
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt


class State(TypedDict):
    approved: bool


def ask(state):
    print("emailing the supervisor")
    return {"approved": interrupt("Refund $1,200?")}


g = StateGraph(State)
g.add_node(ask)
g.add_edge(START, "ask")
g.add_edge("ask", END)
app = g.compile(checkpointer=InMemorySaver())
thread = {"configurable": {"thread_id": "case-1"}}

print(app.invoke({"approved": False}, thread))
print(app.invoke(Command(resume=True), thread))
```

```
emailing the supervisor
{'approved': False, '__interrupt__': [Interrupt(value='Refund $1,200?', id='12daac8fb61fae04f19eb83d9e489e04', response_schema=None)]}
emailing the supervisor
{'approved': True}
```

Read that output again. **The supervisor was emailed twice.** Python cannot freeze a function halfway and restore it in
another process, so LangGraph re-runs the node from its first line, and the second time `interrupt` returns the answer
instead of stopping. Anything before `interrupt()` in the same node runs again.

The rule: *nothing with a side effect before `interrupt` in its node.* Put the email in the node before.

## Crashes and doing things twice

The same reasoning applies to crashes. State is saved after a node finishes. If the process dies *after* the payment went
through but *before* the checkpoint was written, resuming runs the payment node again. A checkpointer gives you
at-least-once execution, not exactly-once.

So any node that changes the world must be safe to run twice:

```python
def refund(state):
    if state["order_id"] not in desk.refunds:  # the ledger remembers, not the graph
        desk.issue_refund(state["order_id"], state["total"])
    return {"action": "refunded", "amount": state["total"], "reason": "within policy"}
```

With a real payment provider, pass an idempotency key derived from the case, such as `refund-A-200`.
[Module 12](../../12-production/README.md) covers this in depth.

## What goes wrong

**Returning the whole state.** A node that returns `{**state, "x": 1}` works until you add a reducer. With
`operator.add`, returning the existing `notes` appends them to themselves. Return only what changed.

**Putting live objects in state.** State is serialized. Database connections and model clients do not belong there. Pass
them in when you build the nodes, as the lab does with `make_nodes(llm, desk)`.

**Changing the graph under paused threads.** A case paused yesterday resumes in today's code. Rename a node or a state key,
and old checkpoints may not resume. Treat the state's shape like a database schema: add keys with defaults, and finish or
migrate old threads before removing anything.

**Drawing a graph for everything.** Three functions called in order do not need an engine. If you never pause, never resume
and never branch, `c(b(a(x)))` is clearer.

## When to use it

Choose LangGraph when the process has a shape you can draw, when it must survive restarts or wait for people, or when you need
to audit how each decision was reached. It is more code than a loop, and the concepts (reducers, supersteps, re-execution) take
a day to learn. If you want a chat agent with three tools, that day buys you little.

LangGraph does not require LangChain's model classes. The lab uses `aiprep`'s `LLM` inside the nodes.

## Check yourself

1. A node sends a Slack message, then calls `interrupt`. The team complains about duplicates. Why, and what is the fix?

<details><summary>Answer</summary>

On resume the node re-runs from the top, so the message is sent again. Move the message to its own node before the one that
interrupts. Its completion is checkpointed, so it is not repeated.
</details>

2. Two parallel nodes each return `{"total_cost": 5}`. What happens, and what did the author probably want?

<details><summary>Answer</summary>

`InvalidUpdateError`, since there is no reducer. They probably wanted the sum, which is
`total_cost: Annotated[int, operator.add]`.
</details>

3. The refund node has succeeded, but the process dies before the checkpoint is saved. Describe what happens on resume with and
   without the ledger check.

<details><summary>Answer</summary>

The graph resumes at the refund node. Without the check it calls `issue_refund` again: here that raises because of the desk's own
duplicate rule, leaving the case stuck, and with a less careful payment system the customer is paid twice. With the check the node
sees the refund, skips it and returns the same update.
</details>

4. In the OpenAI SDK version, could a cleverly worded message make the agent call `issue_refund` before `get_order`? In this version?

<details><summary>Answer</summary>

In the loop version, yes: the order of tool calls is the model's decision, and only the desk's rules prevent harm. In the graph, no:
there is no edge from `understand` to `refund`.
</details>

**Next:** [Lab 02: a refund desk that survives a restart](../labs/lab02_langgraph/README.md), then [CrewAI](04-crewai.md)

## Further reading

- [LangGraph overview](https://docs.langchain.com/oss/python/langgraph/overview)
- [Persistence](https://docs.langchain.com/oss/python/langgraph/persistence)
- [Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)
