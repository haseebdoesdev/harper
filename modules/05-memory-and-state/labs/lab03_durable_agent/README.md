# Lab 3: A durable agent

An agent issues refunds. It must survive being killed at any moment, wait days for approval without
holding a process open, and never refund twice. You will rebuild the agent loop on top of a log.

**You will practise:** event logs, resuming, idempotency keys, human approval. **Time:** 3 to 4 hours.
**Read first:** [Lesson 4](../../lessons/04-sessions-checkpoints-and-resuming.md).

## Run it

```bash
uv run pytest modules/05-memory-and-state/labs/lab03_durable_agent
uv run python modules/05-memory-and-state/labs/lab03_durable_agent/solution.py   # demo
```

The demo pauses for approval, crashes after the money moves, resumes, and makes one refund:

```text
1. waiting {'run-1/1/0': ('refund', {'order_id': 'A-1042', 'amount': 30.0})}
2. crashed: power cut after the money moved, before the result was saved
3. done - Refunded 30.00 for order A-1042 (rf_1).
refunds made: 1
```

The database tables are given. Look at them first, because their primary keys do much of the work.

## Step 1: `message_to_json` and `message_from_json`

Store every field, including `native`, a pair of provider name and list of blocks. Blocks may be pydantic
objects, which need `model_dump(mode="json", exclude_unset=True)`, or plain dictionaries after a reload.

**Watch out:** JSON has no tuples and no `ToolCall`. Rebuild both when reading.

## Step 2: `RunStore.load` and `append`

`append` writes one row in its own transaction. Do not use `INSERT OR REPLACE`: when a second worker
writes the same position, the `IntegrityError` is what protects the log.

## Step 3: `DurableAgent.run`

Write one loop that both starts and resumes:

1. Load the messages. If there are none, commit the task.
2. Find the last assistant message. If it has no tool calls, the run is done: return its text.
3. Count the results after it. Those calls are finished. Execute the remaining ones, and **commit each
   result before starting the next**.
4. If the log already has `max_steps` assistant messages, raise `StepLimitExceeded`.
5. Call the model. Raise `LLMError` for any stop reason except `end_turn` and `tool_use`, *before*
   committing, so that a truncated reply is not saved as an answer. Commit the reply and go round again.

For now, let `_waiting` return `False` and let `_execute` call `self.tools.execute`.

**It works when** `test_plain_run_and_rerun_of_a_finished_run`, `test_crash_in_the_model_call_loses_nothing`
and the step limit test pass.

## Step 4: `begin_attempt` and `_execute`

Every call has a key: `f"{run_id}/{turn}/{index}"`, from the position of the assistant message in the log
and of the call within it. It is the same after a restart, and different for every other call. Do not use
`tool_call.id` alone, since you do not control whether it is unique across runs.

`begin_attempt` inserts the key and reports whether it was new. In `_execute`:

- if the key is not new and the tool is not in `retry_safe`, return an error result saying that the
  outcome is unknown. Do not run the tool
- otherwise set `idempotency_key` to the key, execute, and reset it in a `finally` block

**It works when** the tests about unknown outcomes and reused keys pass. The tests simulate death with an
exception derived from `BaseException`, so catching too much will show up here.

## Step 5: approvals

- `approval` returns `True`, `False`, or `None` for undecided. `decide` keeps the first decision
- `_waiting` is true for a call that needs approval and has no decision
- in `run`, before executing a call, check `_waiting`. If it is true, return a `RunState` with status
  `"waiting"` and *all* undecided calls of this turn from `_pending`, so a person can review them together
- `_execute` returns a "Denied" error result for a refused call

There is no resume method. After a decision, someone calls `run` again and the loop finds its place.

**It works when** all tests pass.

## Try to break it

Write a tool that calls `os._exit(1)` half the time, use a file for the store, and run the script in a
shell loop until it finishes. Count the refunds. Then remove `"refund"` from `retry_safe` and compare what
the model is told.

## Stretch goals

1. **Add a lease.** Before running, claim the run in a table with an expiry time, so that two workers do
   not both spend tokens on it. Renew the lease after each step.
2. **Tell it the time.** If the pause lasted over an hour, append a user message with the current time
   before calling the model again.
3. **Record who approved.** Add a reviewer and a reason, and include the reason in a denial.
4. **Combine it with Lab 1.** Compact what is sent to the model while the log keeps everything. How will a
   resumed run know which compacted version to use?
