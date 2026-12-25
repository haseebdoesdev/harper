# Lab 02: the agent loop

Now connect a model to your tools. The loop is short, but the first version most people write can run
forever, mistakes a cut-off reply for an answer, and floods the model with huge results. You will start
simple and add one guard at a time.

**Time:** 2 to 3 hours. **Read first:** [lesson 3](../../lessons/03-the-agent-loop.md).

**Edit:** `starter.py`. You may use `Tool`, `ToolRegistry`, `Message` and the other basics from `aiprep`,
since you built the tool layer in lab 01. Do not use `aiprep.Agent`: that is what you are building.

```bash
uv run pytest modules/03-tools-and-agent-loop/labs/lab02_agent_loop -k step1
```

The tests drive your loop with `FakeLLM`, a model that replays a script. That is how you test agents
in real projects too: fast, free, and able to simulate a badly behaved model on demand.

## Step 1: the loop

Write a first `run_agent`. Build the message list from `history` plus the task, then repeat, at most
`max_steps` times:

1. Call `llm.complete(messages, system=system, tools=list(tools))`.
2. Update `steps` and `usage`, and append `response.to_message()`.
3. If the model has finished, return a `Run`.
4. Otherwise execute each tool call and append each result.

Append `response.to_message()` instead of building your own message. It carries the provider's original
content, which some models need back unchanged.

**It works when** `-k step1` passes.

## Step 2: cap large results

Write `truncate`. One careless tool call can return a megabyte. Keep both the start *and* the end, since
the end of a log or traceback is usually the interesting part. State how much was removed, so that the
model knows its view is incomplete.

**It works when** `-k step2` passes.

## Step 3: parallel execution

Write `execute_all` using a `ThreadPoolExecutor`, truncate its results, and call it from `run_agent`.
`pool.map` preserves the input order. The results must be in the order of the calls, not the order of
completion. Handle an empty list, since a pool with zero workers is an error.

**It works when** `-k step3` passes. One test only succeeds if two calls really overlap.

## Step 4: break repetition

Write `RepeatGuard.check`, then use it in the loop. Convert the arguments to a canonical string with
`json.dumps(args, sort_keys=True)`, so that key order does not matter, and count.

When the guard objects, do not run the tool, but still answer the call: append an error result that
contains the guard's message. Every call needs exactly one result, in order, even when one of three
parallel calls was refused.

**It works when** `-k step4` passes.

## Step 5: stop for the right reasons

`Run.stopped` tells the caller what happened:

| Value | When |
|---|---|
| `done` | The stop reason is `end_turn`: the model finished |
| `max_steps` | The step limit was reached |
| `token_budget` | Input plus output tokens reached `max_tokens_total` |
| `model_stopped` | Any other stop reason: cut off, refused, unknown |

Check the token budget *after* appending the tool results. If you stop between a call and its result,
the transcript is invalid and nobody can resume it.

Also call `on_event` for text, calls, results and errors. User interfaces and logs hang off this hook.

**It works when** `-k step5` passes.

## Step 6: a conversation

Write `Chat.send`. Each message starts a new run, with the previous run's messages as history. This is
all there is to a chat agent's memory.

**It works when** all tests pass.

## See it run

```bash
uv run python modules/03-tools-and-agent-loop/labs/lab02_agent_loop/solution.py
```

```text
  call  find_product({"product": "lamp"})
  call  check_stock({"sku": "desk"})
result  {"sku": "A-100"}
 error  ValueError: no SKU 'desk'. SKUs look like A-100: use find_product
  call  find_product({"product": "desk"})
  call  check_stock({"sku": "A-100"})
result  {"sku": "B-200"}
result  {"sku": "A-100", "units": 3}
  call  check_stock({"sku": "B-200"})
result  {"sku": "B-200", "units": 0}
  text  We have 3 lamps in stock. Desks are sold out.
```

The scripted model guesses a SKU, gets an error that says what to do, and recovers. With a key in `.env`,
the same command uses a real model. Run it a few times: does it always take the same path?

Then compare your code with [`aiprep/agent.py`](../../../../aiprep/agent.py). It raises exceptions where
you return `stopped`. When is each design better?

## Stretch goals

1. **Last words.** When a limit is reached, make one more call without tools to ask for a summary of
   what was found and what is missing.
2. **Serial writes.** Let tools be marked as having side effects. Run those one at a time and the rest in
   parallel.
3. **A time limit.** Add `max_seconds`. What do you do about a tool that is still running?
4. **A terminal chat.** Wrap `Chat` in an `input()` loop with streaming progress from `on_event`.
