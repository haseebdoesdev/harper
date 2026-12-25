# Lab 01: a supervisor with parallel workers

A company ships with NorthPost and wonders about moving to SwiftShip. The answer needs costs, delivery records and contract terms, three questions that do not depend on each other. You will build a lead agent that writes three briefs, runs three specialists at the same time, survives when one of them fails, and cannot
spend more than you allow.

**Time:** 3 hours. **Read first:** [lesson 2](../../lessons/02-topologies.md) and [lesson 3](../../lessons/03-communication-and-shared-state.md).

**Edit:** `starter.py`. **Test:**

```bash
uv run pytest modules/09-multi-agent-systems/labs/lab01_supervisor
```

`dossier.py` holds the fictional data and one tool per specialist. The dataclasses, the supervisor's prompt and the team are given. A worker is an ordinary `aiprep.Agent`: you built that loop in module 03, so here you use it.

## Step 1: render a brief

`Brief` has four required fields. Write `render`, which turns the last three into the text a worker receives. The worker sees this text and nothing else, so label each part clearly.

**How to know it works:** print `Brief(worker="costs", objective="o", output_format="f", out_of_scope="x").render()` and ask yourself whether a stranger would know which part is the job and which is off limits.

## Step 2: the delegate tool

The supervisor has a single tool. Write `delegate_tool`:

- Take the schema from `Brief.model_json_schema()` and add an `enum` with the workers' names to the `worker` property. The model can then see which names are valid.
- List each worker's name and description in the tool's description. That is all the supervisor knows about its team.
- Return `Tool("delegate", description, schema, fn=Brief)`. The function is never executed by a registry here, because you handle the calls yourself in step 4.

**How to know it works:** `-k schema` passes.

## Step 3: run one worker

`run_worker` builds a *fresh* `Agent` from the worker's settings and the brief, runs it and returns a `Report`. Three points:

- **Never raise.** Catch `Exception` and return a report with status `failed` and the error's type and message. One provider timeout must not throw away the work of the others.
- **Count failed work.** When a run raises you get no result object, but the tokens are gone. Give each worker its own `Tracer`, and add up `input_tokens` and `output_tokens` from the spans named `llm`.
- **One tracer per worker** also keeps the traces apart, since the workers run in different threads.

**How to know it works:** in a shell, make a `Supervisor` with a `FakeLLM(["fine"])`, run a brief, then do the same with a `FakeLLM([])`. The second returns a failed report instead of crashing.

## Step 4: delegate in parallel

`delegate_all(calls, remaining)` receives all the tool calls of one turn. First decide, then run:

1. Go through the calls in order. If the arguments do not validate, answer with which fields are wrong. If the worker does not exist, list the names. If `remaining` assignments have already been accepted, say that the budget is spent. The rest are accepted.
2. Run the accepted briefs in a `ThreadPoolExecutor` with `max_parallel` threads. `pool.map` returns results in the order of its input.
3. Return one tool result per call, **in the order of the calls**, plus the reports.

Every call needs an answer, including refused ones. Providers reject a history in which a tool call has no result. And word the refusals for the model: "Delegation budget spent. Answer with the reports you have." tells it what to do next.

**How to know it works:** in a shell, call `delegate_all` with one good call and one that names an unknown worker, and `remaining=1`. You get two messages, in order, and one report. Once step 5 is done, `-k "same_time or explained"`
passes. Its first test starts workers that wait for each other, so it can only pass if they really overlap.

## Step 5: the supervisor's loop

Write `TeamResult.usage` (the supervisor plus all the reports; `Usage` supports `+`) and `run`:

- Call the model with the messages, `SUPERVISOR_PROMPT` and the tool.
- On `end_turn`, return the result. On anything other than `tool_use`, raise `LLMError`: a truncated answer must not pass for a finished one.
- Otherwise call `delegate_all` with what is left of `max_delegations`, append the results and continue.
- After `max_rounds`, raise `StepLimitExceeded`.

Failed assignments count against the budget. If they did not, a broken worker could be retried until your money ran out.

**How to know it works:** all twelve tests pass, and running your file prints

```
[ok] costs: NorthPost $77,376/month, SwiftShip $68,605: $8,771 less.
[ok] reliability: NorthPost 97.1% on time, SwiftShip 91.4%, but on only 1,200 parcels.
[ok] contracts: Leaving NorthPost before 31 March costs $18,000. SwiftShip locks in 24 months.

Do not switch yet. SwiftShip saves $8,771 a month but is late three times as often, its record rests on 1,200 parcels, and leaving before 31 March costs $18,000.

tokens: supervisor 522, whole team 1039
```

Offline token counts are estimates. The point is the ratio: half the cost would be invisible if you logged only the lead. With a key set, the lead writes its own briefs. Print them (`report.brief.render()`) and judge them with the stranger test.

## Stretch goals

- **Was it worth it?** Give one `Agent` all three tools and the same question. Compare tokens, time and answer with a real model.
- **Deadlines.** Return a failed report for a worker that takes more than 20 seconds. What happens to its thread?
- **Cheaper workers.** Pass a smaller model as `worker_llm` and see which reports get worse.
- **Check the claims.** Before returning, verify that every number in the final text occurs in a report, and send it back once if not.

**Next:** [Lab 02: handoffs](../lab02_handoffs/README.md)
