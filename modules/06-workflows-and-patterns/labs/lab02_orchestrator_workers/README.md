# Lab 2: Orchestrator and workers

You will build a system that takes any question, lets a model split it into tasks, runs them concurrently in the right order, survives failing workers, and says honestly what is missing from the answer.

**You will practise:** validating plans, scheduling a graph with `asyncio`, isolating failures, synthesis. **Time:** 3 to 4 hours. **Read first:** [Lesson 4](../../lessons/04-orchestrator-workers.md). The part of [Lesson 6](../../lessons/06-planners-graphs-and-search.md)
on graphs helps too.

## Run it

```bash
uv run pytest modules/06-workflows-and-patterns/labs/lab02_orchestrator_workers
uv run python modules/06-workflows-and-patterns/labs/lab02_orchestrator_workers/solution.py   # demo
```

In the demo one worker times out. Notice which tasks still run, and what the final answer says about it.

## Step 1: `plan_problem`

Return why a plan cannot run, or `None`. Check the number of tasks, unique ids, unknown dependencies and cycles, in that order. For cycles: keep a set of finished tasks, and repeatedly add those whose dependencies are all in it. If a pass adds nothing and tasks remain, they
form a cycle.

The tasks may be listed in any order. A plan whose first task depends on its last is fine.

**It works when** `test_plan_problems` passes.

## Step 2: `make_plan`

Ask for a `Plan` with `await llm.aparse(...)` and check it. If there is a problem, add the model's plan and your explanation to the messages and try once more. After a second failure, raise `LLMError` with the reason.

## Step 3: `run_task`

The worker gets its instructions and, if it has dependencies, their outputs as JSON inside `<inputs>` tags. It gets nothing else, not even the goal. That is why the plan's instructions must stand alone.

It must **never raise**. An exception becomes `TaskResult("failed", ...)`, and so does any stop reason except `end_turn`.

## Step 4: `run_plan`

Start one `asyncio` task per plan task, inside a `TaskGroup`, and keep them in the `running` dictionary. Each one:

1. awaits `running[d]` for each dependency
2. returns `"skipped"` if any of them is not `"ok"`
3. takes a slot from the semaphore, then runs the worker inside a tracer span

Two things to think about:

- A task may await a later entry in `running`. This works because `create_task` does not start running anything until the current code awaits, and by then the dictionary is complete.
- The order of 1 and 3 matters. Try it the other way round and run `test_dependencies_run_first_and_pass_results`. It has one slot and a five-second limit.

**It works when** the concurrency tests pass. One uses a barrier that opens only when three workers are inside at the same moment, so running them one after another cannot pass.

## Step 5: `orchestrate`

Plan with `llm`, run with `worker_llm` if given, and raise `LLMError` if no task succeeded. Then send the goal and a JSON list of each task's instructions, status and result to the synthesizer. Include the failures.

**It works when** all tests pass.

## Try it for real

Ask a real question from your work. Print the plan before reading the answer. Are the instructions good enough that *you* could do each task without seeing the others? If not, improve `PLAN_SYSTEM` or the field descriptions, not the workers.

Then compare with a single call that gets the same question. Is the difference worth several times the tokens?

## Stretch goals

1. **Workers with tools.** Give each worker an `Agent` with a search tool. What do you do about its step limit?
2. **Retry.** Retry failed tasks once, but only for errors that a retry can fix.
3. **Timeouts.** Limit each worker with `asyncio.timeout`. Remember that `acomplete` runs in a thread, which keeps running after the timeout.
4. **Critical path.** Use the tracer's span times to print which chain of tasks decided the total time.
5. **Replan.** After the first tasks finish, let the orchestrator change those that have not started.
