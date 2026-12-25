# 2. The OpenAI Agents SDK

The OpenAI Agents SDK is the agent loop from module 03 with the parts you would have added next: handoffs
between agents, guardrails, sessions, approvals and tracing. It stays close to plain Python, which makes it
a good first framework to learn. Everything here was run against `openai-agents` 0.30.0 (December 2026).

## The pieces

| Piece | What it is |
|---|---|
| `Agent` | Configuration: name, instructions, tools, model, output type, handoffs, guardrails |
| `Runner` | The loop. `Runner.run(agent, input)` returns when there is a final answer |
| `@function_tool` | Turns a function into a tool: signature to schema, docstring to description |
| Handoff | A tool the model calls to pass the whole conversation to another agent |
| Guardrail | A check on the input or output that can stop the run |
| Session | Stored conversation history, loaded and saved for you |
| `RunContextWrapper` | Carries *your* objects (database, user) to tools. The model never sees them |

An `Agent` does nothing by itself. It is data. The `Runner` does the work, and one run looks like this:

```mermaid
flowchart TD
    S[Input] --> G{Input guardrail}
    G -- tripped --> X[Exception]
    G -- ok --> M[Call the active agent's model]
    M --> K{What came back?}
    K -- final output --> O[Output guardrail, then return]
    K -- tool calls --> P{Needs approval?}
    P -- no --> T[Run tools] --> M
    P -- yes --> I[Return with interruptions]
    K -- handoff --> H[Switch active agent] --> M
```

## A first run, offline

The SDK calls models through an abstract `Model` class, so you can write a fake one. The lab includes
[`scripted_model.py`](../labs/lab01_openai_agents/scripted_model.py), which does for this SDK what
`FakeLLM` does for `aiprep`: strings become replies, `("tool", {...})` pairs become tool calls.

```python
import asyncio
import json

from agents import Agent, RunConfig, Runner, function_tool
from scripted_model import ScriptedModel


@function_tool
def get_order(order_id: str) -> str:
    """Look up an order.

    Args:
        order_id: The order number, such as A-100.
    """
    return '{"item": "headphones", "total": 59.0, "days_since_delivery": 5}'


model = ScriptedModel([("get_order", {"order_id": "A-100"}), "Your headphones arrived 5 days ago."])
agent = Agent(
    name="shop", instructions="Answer questions about orders.", tools=[get_order], model=model
)
result = asyncio.run(
    Runner.run(agent, "When did A-100 arrive?", run_config=RunConfig(tracing_disabled=True))
)

print(result.final_output)
for item in result.new_items:
    print(" ", item.type)
print(json.dumps(get_order.params_json_schema))
```

```
Your headphones arrived 5 days ago.
  tool_call_item
  tool_call_output_item
  message_output_item
{"properties": {"order_id": {"description": "The order number, such as A-100.", "title": "Order Id", "type": "string"}}, "required": ["order_id"], "title": "get_order_args", "type": "object", "additionalProperties": false}
```

It read the `Args:` section of the docstring to describe the parameter. That is the main difference from the
`@tool` decorator you built. To use a real model, pass a model name instead of the fake, or leave `model` out
for the SDK's default.

`tracing_disabled=True` matters. **Tracing is on by default and uploads traces, including inputs and
outputs, to OpenAI's dashboard** when an API key is set. That is useful in development. Decide deliberately
whether customer data may go there.

## Context: giving tools your objects

Tools need a database handle or the current user. Never let the model supply those; pass them through context:

```python
@function_tool
def get_order(ctx: RunContextWrapper[RefundDesk], order_id: str) -> str:
    """Look up an order's item, total and days since delivery."""
    return ctx.context.get_order(order_id).model_dump_json()


await Runner.run(agent, message, context=desk)
```

When the first parameter is a `RunContextWrapper`, the SDK fills it in and leaves it out of the schema. This
is a security boundary as well as a convenience. If `customer_id` comes from context, no prompt injection can
make the agent read another customer's orders.

## Structured results

Set `output_type` to a pydantic model and `result.final_output` is an instance of it:

```python
refunds = Agent(name="refunds", instructions=POLICY, tools=[...], output_type=Decision)
```

The run continues until the model produces something that validates as a `Decision`.

## Two ways to use a second agent

**Handoff**: the other agent takes over. It sees the conversation, and it answers the user.

```python
triage = Agent(name="triage", instructions="Hand refund requests over.", handoffs=[refunds])
```

To the model this is one more tool, named `transfer_to_refunds`. When it is called, the runner swaps the active
agent, so the next request carries the refund agent's instructions and tools. `result.last_agent` tells you
who finished.

**Agent as a tool**: the other agent does a job and reports back. The first agent keeps the conversation.

```python
french = Agent(name="french", instructions="Translate to French.")
lead = Agent(name="lead", tools=[french.as_tool("to_french", "Translate text to French.")])
```

Here the inner agent received only `"Hello"`, not the conversation, and the final speaker was still `lead`.
Use a handoff when responsibility moves and an agent-tool when you want an answer back.
[Module 09](../../09-multi-agent-systems/README.md) builds both by hand.

## Guardrails

An input guardrail inspects the user's message and can stop everything:

```python
@input_guardrail(run_in_parallel=False)
async def no_card_numbers(ctx, agent, user_input) -> GuardrailFunctionOutput:
    found = re.search(r"\b(?:\d[ -]?){13,16}\b", str(user_input)) is not None
    return GuardrailFunctionOutput(output_info={"card_number": found}, tripwire_triggered=found)
```

When it trips, `Runner.run` raises `InputGuardrailTripwireTriggered`. Two details matter:

- **By default input guardrails run alongside the first model call**, to save time. The model may already have
  received the text you wanted to block. If the point is that the model must *not* see it, set
  `run_in_parallel=False`.
- Input guardrails belong to the *first* agent in a run. Put the check on triage, not on an agent reached by
  handoff. To check each tool call instead, use tool guardrails.

## Approvals and resuming

This is what the hundred-line version could not do. Mark a tool as needing approval, and the run *returns*
instead of blocking:

```python
import asyncio

from agents import Agent, RunConfig, Runner, RunState, function_tool
from scripted_model import ScriptedModel

QUIET = RunConfig(tracing_disabled=True)
paid = []


@function_tool(needs_approval=True)
def issue_refund(order_id: str) -> str:
    """Refund an order."""
    paid.append(order_id)
    return "refunded"


def build(script):
    return Agent(name="refunds", tools=[issue_refund], model=ScriptedModel(script))


async def before_lunch() -> str:
    agent = build([("issue_refund", {"order_id": "A-200"})])
    result = await Runner.run(agent, "Refund A-200", run_config=QUIET)
    waiting = [i.name for i in result.interruptions]
    print("final_output:", result.final_output, "| waiting for:", waiting)
    return result.to_state().to_string()


async def after_lunch(saved: str) -> None:
    agent = build(["All done."])
    state = await RunState.from_string(agent, saved)
    for item in state.get_interruptions():
        state.approve(item)
    result = await Runner.run(agent, state, run_config=QUIET)
    print("final_output:", result.final_output, "| paid:", paid)


saved = asyncio.run(before_lunch())
print("saved state:", len(saved), "characters of JSON")
asyncio.run(after_lunch(saved))
```

```
final_output: None | waiting for: ['issue_refund']
saved state: 7879 characters of JSON
final_output: All done. | paid: ['A-200']
```

The run is now a string. Put it in a database row, show the pending call to a supervisor, and rebuild the run
when they click a button tomorrow. Note what you must do yourself: store the string, decide who may approve,
and handle an approval that never comes. Treat the saved state as sensitive, since it contains the
conversation.

`needs_approval` can also be a function of the arguments, so small refunds pass straight through.

## Sessions

By default each run starts empty. A session loads history before a run and saves new items after it:

```python
session = SQLiteSession("customer-42", "conversations.db")
await Runner.run(agent, "I am Sam", session=session)
await Runner.run(agent, "Who am I?", session=session)  # sees the first exchange
```

This is storage, not memory management. A long conversation grows until it is too big or too expensive, and
the techniques from [module 05](../../05-memory-and-state/README.md) still apply.

## What goes wrong

**The $59 refund that asked for approval.** While building this module's lab, we wrote the tool like this,
with an approval rule of `amount > 100`:

```python
@function_tool(needs_approval=needs_approval)
def issue_refund(ctx, order_id: str, amount: float) -> str: ...
```

A $59 refund still paused. The model had sent `59`, an integer. The parameter is a `float`, so validation turned
it into `59.0`. The SDK noticed that the arguments your rule judged were not identical to the ones the tool
would receive, and played safe by requiring approval. The behaviour is defensible: a rule should not approve one
value and run another. It is also invisible until you test it. Declaring `amount: int | float` fixes it, since
nothing is converted. Lesson: **test the case where approval is *not* needed too.**

**The error message that says nothing.** Suppose a tool raises `ValueError("A-300 is outside the 30-day
window")`. The model sees:

```
An error occurred while running the tool.
```

The default hides the exception, which protects you from leaking internals but leaves the model unable to explain
or recover. Pass `failure_error_function` to say what is safe to reveal:

```python
def explain_error(ctx, error: Exception) -> str:
    if isinstance(error, ValueError):
        return f"Refused: {error}"  # our own rules: safe, and the model needs them
    return "The tool failed. Do not retry."
```

**Runs that end early.** `max_turns` defaults to 10. Beyond that you get `MaxTurnsExceeded`. Catch it and give the
user a proper answer.

**Assuming every feature works on every model.** The SDK can use other providers, but some features (hosted
tools, server-side conversation state) depend on OpenAI's API. Run your tests against the provider you will
deploy.

## When to use it

It fits when you want a loop-shaped agent, handoffs, and pause-and-resume approvals with little ceremony,
especially if you already use OpenAI models. Look elsewhere when the order of steps must be guaranteed (a graph is
clearer) or when you need automatic checkpoints after every step. Here, state is saved when *you* save it.

## Check yourself

1. Your guardrail blocks messages containing card numbers, yet a card number shows up in the provider's logs.
   What is the likely cause?

<details><summary>Answer</summary>

Guardrails run in parallel with the first model call by default, so the text was already sent when the tripwire
fired. Use `run_in_parallel=False`. Also check tracing, which uploads inputs unless disabled.
</details>

2. When would you pass `customer_id` as a tool parameter, and when through context?

<details><summary>Answer</summary>

Through context whenever it decides what the caller may access: identity must come from your authenticated
session, not from text a model produced. A parameter is right only if the user may legitimately choose among
several, for example an administrator, and then the tool must still check permission.
</details>

3. A supervisor approves a refund two days after the run paused, and the order has been refunded by phone in the
   meantime. What stops a second payment?

<details><summary>Answer</summary>

Not the SDK: it will run the approved call. `RefundDesk.issue_refund` refuses because the order is already in the
ledger. Approval says the action was *acceptable*; only the system that owns the data knows whether it is still
*valid*.
</details>

4. Handoff or agent-as-tool: a support agent needs a summary of a 40-page contract to answer one question.

<details><summary>Answer</summary>

Agent as a tool. The support agent keeps the conversation and wants an answer back. It also keeps 40 pages out of
the main context.
</details>

**Next:** [LangGraph](03-langgraph.md), or build this one in
[Lab 01](../labs/lab01_openai_agents/README.md) first.

## Further reading

- [OpenAI Agents SDK documentation](https://openai.github.io/openai-agents-python/)
- [Human in the loop](https://openai.github.io/openai-agents-python/human_in_the_loop/)
- [Handoffs](https://openai.github.io/openai-agents-python/handoffs/)
