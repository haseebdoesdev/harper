# Lab 02: the refund desk on LangGraph

The same desk, drawn as a state machine. The model does two small jobs, reading the message and writing the reply. Everything in between is code. When a refund needs approval the
graph saves itself and stops, and a different process can finish it later.

**Time:** 3 hours. **Read first:** [lesson 3](../../lessons/03-langgraph.md).

**Edit:** `starter.py`. **Test:**

```bash
uv run pytest modules/08-agent-frameworks/labs/lab02_langgraph
```

```mermaid
flowchart TD
    START --> understand
    understand -- refund wanted --> look_up
    understand -- other --> write_reply
    look_up -- denied --> write_reply
    look_up -- up to $100 --> refund
    look_up -- above $100 --> ask_human
    ask_human -- approved --> refund
    ask_human -- declined --> write_reply
    refund --> write_reply
    write_reply --> END
```

`State` and `Request` are given, as is `refund_desk.py`. The model comes from `aiprep`'s `get_llm`, which shows that LangGraph does not need LangChain's model classes.

## Step 1: the nodes

A node takes the state and returns a dictionary with *only the keys it changed*. Fill in four of the five inside `make_nodes` (`ask_human` comes later):

- `understand`: `llm.parse(message, Request, system=...)`; return `order_id` and `wants_refund`.
- `look_up`: load the order. If the desk raises `ValueError` (missing or unknown number), or the order is older than `RETURN_WINDOW_DAYS`, return `action: "denied"`, `amount: 0.0` and a `reason`. Otherwise return
  `total` and `days_since_delivery`.
- `refund`: pay the order total and return the outcome. **It must be safe to run twice.** The process can die after paying and before the checkpoint is saved, and then LangGraph runs the node again. `desk.refunds` knows
  whether the money has moved.
- `write_reply`: tell the model what was decided and ask for two sentences. If no refund was wanted, say that this desk only does refunds.

Why deny in `look_up` and not in the prompt? So that no wording of the customer's message can change it.

**How to know it works:** `-k "twice or updates"` passes.

## Step 2: the routers

`after_understand`, `after_look_up` and `after_human` read the state and return the name of the next node. Follow the drawing. Use `state.get("action")` in `after_look_up`, since the key exists only if the order was denied.

**How to know it works:** call them by hand. `after_look_up({"total": 59.0})` returns `"refund"` and `after_look_up({"total": 1200.0})` returns `"ask_human"`. That routing can be tested without a model or a graph is a real advantage of this
design.

## Step 3: assemble and start

In `build_graph`, add every node from `make_nodes`, the edges, and the conditional edges, then compile *with the checkpointer*. LangGraph reads the `Literal` return types of your routers to know where they can go.

In `start`, invoke the graph with the message and `_config(thread_id)`. The thread id is what separates one case from another.

**How to know it works:** `-k "straight or is_denied or skip"` passes.

## Step 4: ask a person

In `ask_human`, call `interrupt({"order_id": ..., "amount": ...})`. The first time, the graph stops there. When it resumes, the call returns the person's answer. If they said no, record a denial with a reason.

Put nothing with a side effect before `interrupt`, since the node starts over on resume.

**How to know it works:** `-k "pauses"` passes once step 5 is also in place.

## Step 5: pick up a paused case

- `pending_approval`: read `graph.get_state(config).interrupts` and return the value of the first, or `None`. It needs only the checkpoint, so a supervisor's web page can call it without the process that started the case.
- `resume`: raise `ValueError` if nothing is pending. Otherwise invoke with `Command(resume=approved)`.

The check in `resume` protects you from a supervisor who double-clicks.

**How to know it works:** all eleven tests pass, and running your file prints

```
paused, waiting on: {'order_id': 'A-200', 'amount': 1200.0}
reply: We are sorry about the screen. Your $1,200.00 refund is on its way.
ledger: {'A-200': 1200.0}
path: __start__ -> understand -> look_up -> ask_human -> refund -> write_reply
```

(plus a line saying that no API key is set). Set the usual `LLM_PROVIDER` and key to use a real model.

The demo builds a *second* graph object before resuming. It stands in for a new process, with only the checkpointer carried over.

## Stretch goals

- **Survive a real restart.** Install `langgraph-checkpoint-sqlite` in a scratch environment and swap the checkpointer. Start a case, close Python, resume it.
- **See the crash.** Remove your idempotency check, make `refund` raise once *after* paying, and invoke the thread again with `None` as input. Watch what happens, then restore the check.
- **Time out.** Add a way to deny cases that have waited more than three days. Where does the clock live?

**Next:** [lesson 4, CrewAI](../../lessons/04-crewai.md)
