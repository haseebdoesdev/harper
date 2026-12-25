# Lab 1: Context compaction

A support agent handles long tickets. Its tools return large logs, and after a few dozen steps the
prompt is mostly output nobody needs. You will build the component that sits between the agent and the
model and keeps the conversation inside a token budget.

**You will practise:** token accounting, safe cut points, structured summaries, escalating from cheap
to expensive. **Time:** 2 to 3 hours. **Read first:** [Lesson 2](../../lessons/02-managing-the-context-window.md).

## Run it

```bash
uv run pytest modules/05-memory-and-state/labs/lab01_context_compaction          # your code
LAB=solution uv run pytest modules/05-memory-and-state/labs/lab01_context_compaction
uv run python modules/05-memory-and-state/labs/lab01_context_compaction/solution.py   # demo
```

Work in `starter.py`. The `Summary` schema, the prompt and `render` are given. `Message` is a dataclass,
so `dataclasses.replace(m, content="...")` gives you a changed copy.

## Step 1: `estimate_tokens`

Add up the characters in every message's `content` and in every tool call's name and JSON arguments,
then divide by four.

The arguments matter. An agent that writes files puts the whole file into `args`, and an estimate that
only reads `content` sees nothing.

**It works when** `test_estimate_counts_text_and_tool_arguments` passes.

## Step 2: `clear_tool_results`

Replace the content of all but the last `keep` tool results with `CLEARED`. Return a new list and leave
the input alone, since the caller still owns the real history.

If you changed anything, also set `native=None` on the messages. Those are the provider's reasoning
blocks, which are tied to the history as it was. If you changed nothing, leave `native` in place.

**Watch out:** `positions[:-keep]` looks right and is wrong for `keep=0`, because `[:-0]` is empty.

**It works when** the four `test_clearing_*` tests pass.

## Step 3: `find_cut`

Return the index of the first message to keep. Start at `len(messages) - keep_recent`. While that
message is a tool result, move back, until you reach the assistant message that made the calls.

```text
index    0     1          2       3       4          5       6
         user  assistant  result  result  assistant  result  result
keep_recent=2 lands on 5, a result, so move back to 4
```

`keep_recent` is therefore a minimum. Keeping one message too many costs a few tokens. Orphaning a
result makes the provider reject the request.

**It works when** `test_cut_never_orphans_tool_results` passes.

## Step 4: `compact`

1. Split at the cut. If there is nothing before it, return the messages without calling the model.
2. Ask for a `Summary` of the old part with `llm.parse`. Wrap `render(old)` in `<transcript>` tags so it
   reads as data.
3. Build one user message containing the goal, facts, decisions and open items.
4. If the kept part has no user message, the request being worked on is in the old part. Append the last
   user message *verbatim*.
5. Return the summary message followed by the recent messages with `native=None`.

Step 4 of that list is easy to overlook. In an agent run there is often a single user message at the very
top, and it is the first thing a compaction removes.

**It works when** the `test_compact_*` tests pass.

## Step 5: `ContextManager.fit`

Return the messages unchanged if they fit. Otherwise try clearing, then compaction. If the result is
*still* over budget, raise `LLMError`.

Give `compact` the original messages, not the cleared ones: the summarizer should see the evidence, not
the placeholders.

**It works when** all tests pass. The caller must then use the returned list as its new working history.
If it keeps appending to the old one, every later turn compacts again.

## Try it for real

With a key in `.env`, run your `starter.py`. Then ask the model something that was only in the old part,
such as when the blue lamp restocks. If the summary lost it, improve `SUMMARY_SYSTEM`.

## Stretch goals

1. **Wire it into an agent.** Write a loop that calls `fit` before each model call and keeps the full
   transcript separately. Run it with a tool that returns 2,000 words.
2. **Clear in batches.** Add `clear_at_least`: skip clearing unless it frees that many tokens. Extend the
   simulation in Lesson 2 to choose a value.
3. **Protect some results.** Add `exclude_tools`, for results that cannot be fetched again.
4. **Test recall.** Build three long transcripts with five questions each, and measure how many answers
   survive compaction. That number is your summary prompt's score.
