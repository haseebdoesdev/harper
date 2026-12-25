# Lab 02: handoffs

A broadband company has a front desk, a billing specialist and a technical specialist. The customer talks to one of them at a time, and each can pass the conversation on. You will build the mechanism that frameworks call a handoff, including the parts that go wrong: customers sent in circles, transfers without explanation, and two transfers in one turn.

**Time:** 2.5 hours. **Read first:** [lesson 2](../../lessons/02-topologies.md) and [lesson 3](../../lessons/03-communication-and-shared-state.md).

**Edit:** `starter.py`. **Test:**

```bash
uv run pytest modules/09-multi-agent-systems/labs/lab02_handoffs
```

The idea fits in one sentence: **a handoff is a tool call that your loop answers by changing the system prompt and tools for the next model call.** The `Desk` holds one list of messages and the name of the active specialist.

## Step 1: the transfer graph

`can_transfer_to` lists who each specialist may hand over to. Together these lists form a graph.

- In `__post_init__`, raise `ValueError` if the active specialist or any transfer target does not exist. A misspelled name should fail at start-up and not in front of a customer.
- In `transfer_tools`, return one `Tool` for each target of the active specialist, named `transfer_to_<name>`. Put the target's description in the tool's description, so the model knows when to use it. Its schema is `Handoff.model_json_schema()`, with a required reason and summary.

**How to know it works:** `[t.name for t in broadband_desk(None).transfer_tools()]` is `['transfer_to_billing', 'transfer_to_technical']`, and `Desk(None, {}, "nobody")` raises `ValueError`.

## Step 2: answer the calls of one turn

A model may ask for several things at once: look up charges *and* transfer, or transfer to two people. `run_tools` must append exactly one result per call, and return the accepted transfer or `None`.

- Ordinary tools go to a `ToolRegistry` built from the active specialist's tools.
- Refuse a transfer that is not in the graph, one that comes after another was accepted, one beyond the limit, and one without a valid reason and summary. Each refusal is a tool result with `is_error` true that says what to do instead.

Check names against the graph even though the model was only offered valid ones. Models occasionally invent tool names, especially when an earlier part of the conversation contains them.

**How to know it works:** the tests for this step also need `send`, so read your refusal texts aloud. Would a person know what to do next?

## Step 3: change hands

`hand_off` sets the new active specialist and prepares the history it will see, in one of two modes:

- `"brief"`: replace the history with a single user message containing who handed over, the reason, the summary, and the customer's latest text.
- `"full"`: keep everything, but copy each message with `native=None`. That field holds provider-specific blocks, such as signed reasoning, which belong to the old system prompt and tools. `dataclasses.replace` makes the copy.

**How to know it works:** after step 4, `-k "context or reasoning"` passes.

## Step 4: the conversation loop

`send` appends the customer's message and loops for up to `max_steps`:

- Call the model with the *active* specialist's instructions, its tools and its transfer tools. Look these up inside the loop, because they change after a handoff.
- On `end_turn`, return a `Reply` with the text, who said it, and the path.
- Otherwise run the tools. If a transfer was accepted, hand over and add the new name to the path.

The number of handoffs left is `max_handoffs - (len(path) - 1)`. It starts fresh with each customer message, since a long conversation may legitimately move several times, but not in response to one sentence.

**How to know it works:** all ten tests pass, and running your file prints

```
customer: Account C-77. I was charged twice this month.
billing: You were charged $40 twice on 3 June. I have flagged one for refund.
  path: triage -> billing

customer: Thanks. Also, my internet is not working.
technical: Your line has been down since 09:10. We expect it back by 14:00.
  path: billing -> technical
```

The second path starts at billing. The active specialist persists between messages.

## Stretch goals

- **Compare the modes.** With a real model, run the same conversation in `full` and `brief`. Count input tokens after the second handoff, and note any question the customer had to answer twice.
- **Keep a case file.** Add a small dictionary (account, issue, promises made) that every specialist can read and update by tool. Does it make `brief` as good as `full`?
- **Hand off to a person.** Add a `human` target that ends the automated conversation and returns the summary for a support agent.

**Next:** [lesson 4, A2A](../../lessons/04-a2a.md)
