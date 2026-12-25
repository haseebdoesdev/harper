"""An orchestrator plans tasks at run time; workers do them in parallel; a final call merges."""

# ruff: noqa: F401  (you will need these imports as you fill in the steps)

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
    raise NotImplementedError("Step 1: count, unique ids, known dependencies, no cycles")


async def make_plan(llm: LLM, goal: str, max_tasks: int = 6) -> Plan:
    """Ask for a plan. If it is invalid, say why and ask once more."""
    raise NotImplementedError("Step 2: parse a Plan, check it, explain the problem and retry once")


async def run_task(llm: LLM, task: Task, inputs: dict[str, TaskResult]) -> TaskResult:
    """Run one worker in a clean context: its instructions and the results it depends on."""
    raise NotImplementedError("Step 3: build the prompt with inputs, call the worker, never raise")


async def run_plan(
    llm: LLM, plan: Plan, max_concurrency: int = 4, tracer: Tracer | None = None
) -> dict[str, TaskResult]:
    """Run every task as soon as its dependencies finish. Results are in plan order."""
    raise NotImplementedError(
        "Step 4: one asyncio task per plan task; await dependencies, then take a slot"
    )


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
    raise NotImplementedError("Step 5: plan, run, refuse if nothing succeeded, synthesize")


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
