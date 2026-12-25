# Lab 01: the refund desk on the OpenAI Agents SDK

A customer writes to a shop. A triage agent answers general questions and hands refund requests to a refund agent, which looks up the
order and refunds it. Above $100, a person has to agree first, and the agent must wait without blocking anything. You will also stop card numbers
from ever reaching the model.

**Time:** 2.5 hours. **Read first:** [lesson 2](../../lessons/02-openai-agents-sdk.md).

**Edit:** `starter.py`. **Test:**

```bash
uv run pytest modules/08-agent-frameworks/labs/lab01_openai_agents
```

You are given:

- `refund_desk.py`: orders, policy, the `Decision` type, and `RefundDesk`, which enforces the money rules by raising `ValueError`. Read it first; it is
  short. Do not change it.
- `scripted_model.py`: a fake `Model`. A string is a reply, a `Decision` is a typed reply, and `("tool", {...})` is a tool call. It records each request, so tests
  can check what the model was shown.

The pieces depend on each other, so the tests pass only once `handle` works. Until then check each step in a Python shell, as described.

## Step 1: tools that use your objects

Fill in `get_order`, `issue_refund` and `explain_error`.

The tools get the `RefundDesk` from `ctx.context`. The model never sees that parameter, which is the point: it can choose an order number but not whose database it
talks to. Return the order as JSON with `model_dump_json()`.

`explain_error` receives whatever a tool raised. The SDK's default message hides the reason, so the model cannot tell the customer why. Reveal our own rules (`ValueError`) and nothing
else, because any other exception may contain internals.

**How to know it works:** `explain_error(None, ValueError("too late"))` contains `too late`, and `explain_error(None, KeyError("db_password"))` does not contain `db_password`.

## Step 2: two agents and a handoff

In `build_agents`, create the refund agent first: `POLICY` as instructions, both tools, `output_type=Decision`. Give it a `handoff_description`; triage's model reads that when deciding.
Then create triage with `handoffs=[refunds]` and `input_guardrails=[no_card_numbers]`. Pass `model` to both, or one of them will try the real API. Return triage.

**How to know it works:** `build_agents(None).handoffs[0].name` is `refunds`.

## Step 3: decide what needs a person

Write `needs_approval`. It receives the parsed arguments. Then attach it to `issue_refund` in the decorator: `@function_tool(needs_approval=needs_approval, ...)`.

Notice that `amount` is `int | float` in the signature. Change it to `float` once everything passes, and see which test fails. Lesson 2 explains why.

**How to know it works:** in step 5, a $59 refund goes through and a $1,200 one stops.

## Step 4: a guardrail

In `no_card_numbers`, look for 13 to 16 digits, possibly separated by spaces or hyphens. You will need `import re`. Return a `GuardrailFunctionOutput` with `tripwire_triggered`. The
decorator already has `run_in_parallel=False`. Without it the first model call starts at the same time as the check, and the number has left the building.

**How to know it works:** test your pattern on `4111 1111 1111 1111` (trips) and on `Order A-200, call me on 555 0100` (does not).

## Step 5: run, pause, resume

Write `handle`:

1. Run triage with the message, `context=desk`, the session, `max_turns=8` and `RunConfig(tracing_disabled=True)`.
2. While `result.interruptions` is not empty: turn the result into a state with `to_state()`, ask `approve(name, arguments)` about each interruption, call `state.approve(item)` or
   `state.reject(item, rejection_message=...)`, and run again with the state as input.
3. If the guardrail trips, return a polite sentence asking the customer to remove the card number.

Use `while`, not `if`: after one approval the agent may request another. Give a reason when you reject. The model has to explain it to the customer.

**How to know it works:** all seven tests pass, and

```bash
uv run python modules/08-agent-frameworks/labs/lab01_openai_agents/starter.py
```

prints

```
[offline] no OPENAI_API_KEY, replaying a scripted model

approval requested: issue_refund({"order_id": "A-200", "amount": 1200}) -> approved
order_id='A-200' action='refunded' amount=1200.0 message='Your $1,200 is on its way.'
ledger: {'A-200': 1200}
```

Set `OPENAI_API_KEY` (and `LLM_MODEL` if you like) to use a real model. The approval will still be requested, because that is code and not a prompt.

## Stretch goals

- **Approve tomorrow.** Split `handle` in two: one function that returns `state.to_string()` when it pauses, another that loads it with `RunState.from_string` and continues. Prove it by running them
  in two separate Python processes.
- **Catch a lie.** Add an output guardrail that compares the `Decision` with `desk.refunds`. Lab 03 does this in Pydantic AI; compare.
- **Give up gracefully.** Handle `MaxTurnsExceeded` by returning a denied `Decision` that promises a human reply.

**Next:** [lesson 3, LangGraph](../../lessons/03-langgraph.md)
