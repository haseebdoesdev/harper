# Lab 03: the refund desk on Pydantic AI

The same desk a third time, as a loop with types all the way through. The new idea is the last step: the agent's *claims* are checked against the ledger, so it cannot tell a customer that money is coming when it is not.

**Time:** 2 hours. **Read first:** [lesson 5](../../lessons/05-pydantic-ai-adk-claude.md).

**Edit:** `starter.py`. **Test:**

```bash
uv run pytest modules/08-agent-frameworks/labs/lab03_pydantic_ai
```

`refund_desk.py` is the same file as in the other labs. `scripted_model` in the starter shows how a `FunctionModel` works: a function from messages to a response. `LIMITS` is given and caps each case at 8 model requests.

## Step 1: tools

Fill in `get_order` and `issue_refund`. The desk is `ctx.deps`.

The two tools fail differently, on purpose:

- An unknown order number may be a typo the model can fix by rereading the message. Raise `ModelRetry` with a hint.
- A refund refused by a rule is final. *Return* `"Refund refused: ..."`. A retry would push the model to look for a way around the rule.

The docstrings are part of the interface: the model sees the descriptions, including the `Args`.

**How to know it works:** `-k documented` passes once step 2 does.

## Step 2: run it

Write a first version of `handle`: call `agent.run_sync` with the message, `deps=desk`, the model and `usage_limits=LIMITS`, and return `result.output`. Because of `output_type`, that is already a `Decision`.

The output validator runs on every decision, so make `matches_ledger` simply return `output` for now. Step 4 gives it a job.

**How to know it works:** `-k "small or corrected or answer or runaway or documented"` passes.

## Step 3: approvals

Three changes:

1. In `issue_refund`, if the amount is above `APPROVAL_LIMIT` and `ctx.tool_call_approved` is false, raise `ApprovalRequired()`.
2. Set the agent's `output_type` to `[Decision, DeferredToolRequests]`. A run can now end in two ways.
3. In `handle`, loop while the output is a `DeferredToolRequests`. For each call in `.approvals`, ask `approve(tool_name, args)`. Store `True` or `ToolDenied("...")` in `DeferredToolResults().approvals[tool_call_id]`. Run again with
   `message_history=result.all_messages()`, `deferred_tool_results=...` and `usage=result.usage`.

Passing `usage` matters. Without it each resume gets a fresh allowance, and an agent that keeps asking for approval never reaches the limit.

**How to know it works:** `-k "large or rejected"` passes.

## Step 4: check the claim

A model can finish with `action="refunded"` without having called the tool. Everything validates, since the *shape* is right. Write `matches_ledger`: for a `Decision`, compare the claimed amount (zero if denied) with `desk.refunds` for that order. If they differ, raise `ModelRetry` and
say what the ledger shows. Return a `DeferredToolRequests` untouched.

This is a general pattern: **let the system of record check the model's statement about what it did.**

**How to know it works:** all eight tests pass, and running your file prints

```
[offline] no PYDANTIC_AI_MODEL, replaying a scripted model

approval requested: issue_refund({'order_id': 'A-200', 'amount': 1200}) -> approved
order_id='A-200' action='refunded' amount=1200.0 message='Your $1,200 is on its way.'
ledger: {'A-200': 1200.0}
```

For a real model set `PYDANTIC_AI_MODEL` to `provider:model` along with that provider's key. The library prints a short banner to stderr; `PYDANTIC_AI_NO_BANNER=1` hides it.

## Stretch goals

- **Compare all three.** Write the contract tests from [lesson 6](../../lessons/06-choosing-and-migrating.md): one table of cases, one small adapter per lab, assertions only on the ledger.
- **Smoke test.** Run the agent with `TestModel()` and explain each step of what happens. Which of your rules does it run into?
- **Approve tomorrow.** Store the message history as JSON between the two runs and resume in another process.

**Next:** [lesson 6, choosing and migrating](../../lessons/06-choosing-and-migrating.md)
