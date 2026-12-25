"""An orchestrator plans tasks at run time; workers do them in parallel; a final call merges."""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, Field

from aiprep import LLM, LLMError, Message, Tracer, get_llm


class Task(BaseModel):
    id: str = Field(description="Short unique id such as t1")
    instructions: str = Field(
        description="Everything the worker needs: objective, scope, and the output to return. "
        "It sees nothing else except the results of tasks in depends_on"
    )
    depends_on: list[str] = Field(description="Ids of tasks whose results this one needs")


class Plan(BaseModel):
    tasks: list[Task]


@dataclass
class TaskResult:
    status: Literal["ok", "failed", "skipped"]
    output: str


@dataclass
class Report:
    text: str
    plan: Plan
    results: dict[str, TaskResult] = field(default_factory=dict)


PLAN_SYSTEM = """Split the goal into the fewest tasks that cover it without overlap.
Use one task if it does not split. Add a dependency only when a task truly needs another's
result: independent tasks run at the same time."""

WORKER_SYSTEM = """You are a focused worker. Do exactly the task given, nothing more.
Return findings, not commentary. If you cannot do it, say what is missing."""

SYNTHESIS_SYSTEM = """Answer the goal using only the task results. Resolve contradictions
explicitly. If a task failed or was skipped, say what is missing instead of filling the gap."""


def plan_problem(plan: Plan, max_tasks: int) -> str | None:
    """Why the plan cannot run, or None if it can."""
    ids = [t.id for t in plan.tasks]
    if not 1 <= len(ids) <= max_tasks:
        return f"expected 1 to {max_tasks} tasks, got {len(ids)}"
    if len(set(ids)) != len(ids):
        return "task ids are not unique"
    for t in plan.tasks:
        unknown = set(t.depends_on) - set(ids)
        if unknown:
            return f"task {t.id} depends on unknown tasks {sorted(unknown)}"
    done: set[str] = set()
    while len(done) < len(ids):
        ready = {t.id for t in plan.tasks if t.id not in done and set(t.depends_on) <= done}
        if not ready:
            return f"tasks {sorted(set(ids) - done)} depend on each other in a cycle"
        done |= ready
    return None


async def make_plan(llm: LLM, goal: str, max_tasks: int = 6) -> Plan:
    """Ask for a plan. If it is invalid, say why and ask once more."""
    messages = [Message.user(f"Goal: {goal}\nUse at most {max_tasks} tasks.")]
    for _ in range(2):
        plan = await llm.aparse(messages, Plan, system=PLAN_SYSTEM)
        problem = plan_problem(plan, max_tasks)
        if not problem:
            return plan
        messages += [
            Message.assistant(plan.model_dump_json()),
            Message.user(f"That plan cannot run: {problem}. Return a corrected plan."),
        ]
    raise LLMError(f"no valid plan: {problem}")


async def run_task(llm: LLM, task: Task, inputs: dict[str, TaskResult]) -> TaskResult:
    """Run one worker in a clean context: its instructions and the results it depends on."""
    prompt = task.instructions
    if inputs:
        given = {task_id: r.output for task_id, r in inputs.items()}
        prompt += f"\n\n<inputs>\n{json.dumps(given, indent=2)}\n</inputs>"
    try:
        response = await llm.acomplete(prompt, system=WORKER_SYSTEM)
    except Exception as e:  # one worker's failure must not sink the others
        return TaskResult("failed", f"{type(e).__name__}: {e}")
    if response.stop_reason != "end_turn":
        return TaskResult("failed", f"stopped with {response.stop_reason}")
    return TaskResult("ok", response.text)


async def run_plan(
    llm: LLM, plan: Plan, max_concurrency: int = 4, tracer: Tracer | None = None
) -> dict[str, TaskResult]:
    """Run every task as soon as its dependencies finish. Results are in plan order."""
    tracer = tracer or Tracer()
    slots = asyncio.Semaphore(max_concurrency)
    running: dict[str, asyncio.Task[TaskResult]] = {}

    async def run(task: Task) -> TaskResult:
        inputs = {d: await running[d] for d in task.depends_on}
        broken = [d for d, r in inputs.items() if r.status != "ok"]
        if broken:
            return TaskResult("skipped", f"needs {', '.join(broken)}")
        # Take a slot only when ready to work, or waiting tasks could fill every slot.
        async with slots:
            with tracer.span("worker", task=task.id) as span:
                result = await run_task(llm, task, inputs)
                span.set(status=result.status)
                return result

    async with asyncio.TaskGroup() as group:
        for task in plan.tasks:
            running[task.id] = group.create_task(run(task))
    return {task_id: t.result() for task_id, t in running.items()}


async def orchestrate(
    llm: LLM,
    goal: str,
    *,
    worker_llm: LLM | None = None,
    max_tasks: int = 6,
    max_concurrency: int = 4,
    tracer: Tracer | None = None,
) -> Report:
    """Plan, run, synthesize. `worker_llm` may be a cheaper model than the planner."""
    plan = await make_plan(llm, goal, max_tasks)
    results = await run_plan(worker_llm or llm, plan, max_concurrency, tracer)
    if not any(r.status == "ok" for r in results.values()):
        raise LLMError("every task failed: " + "; ".join(r.output for r in results.values()))
    listing = [
        {"task": t.instructions, "status": results[t.id].status, "result": results[t.id].output}
        for t in plan.tasks
    ]
    response = await llm.acomplete(
        f"Goal: {goal}\n\n<results>\n{json.dumps(listing, indent=2)}\n</results>",
        system=SYNTHESIS_SYSTEM,
    )
    if response.stop_reason != "end_turn":
        raise LLMError(f"synthesis stopped with {response.stop_reason}")
    return Report(response.text, plan, results)


def scripted(messages: list[Message]) -> str | Plan:
    """Plays planner, workers and synthesizer for the offline demo."""
    prompt = messages[-1].content
    if "<results>" in prompt:
        return (
            "Choose Postgres: the team knows it and it covers both needs. Its cost is unverified."
        )
    if prompt.startswith("Goal:"):
        return Plan(
            tasks=[
                Task(
                    id="t1", instructions="List what Postgres offers for JSON data.", depends_on=[]
                ),
                Task(
                    id="t2", instructions="List what MongoDB offers for JSON data.", depends_on=[]
                ),
                Task(id="t3", instructions="Find the hosting cost of each.", depends_on=[]),
                Task(id="t4", instructions="Compare the two on features.", depends_on=["t1", "t2"]),
            ]
        )
    if "hosting cost" in prompt:
        raise TimeoutError("pricing page did not respond")
    return re.sub(r"\s+", " ", f"(findings for: {prompt})")[:90]


def main() -> None:
    llm = get_llm(fallback=scripted)
    tracer = Tracer()
    goal = "Should our four-person team store product data in Postgres or MongoDB?"
    report = asyncio.run(orchestrate(llm, goal, tracer=tracer))
    for task in report.plan.tasks:
        result = report.results[task.id]
        print(f"{task.id} {task.depends_on or ''} {result.status}: {result.output[:80]}")
    print(f"\n{report.text}")


if __name__ == "__main__":
    main()
