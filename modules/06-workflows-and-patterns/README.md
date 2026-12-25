# Module 06: Workflows and patterns

Module 03 gave a model tools and let it decide everything. Often that is more freedom than the job
needs. This module covers the structures between a single call and a free-running agent: a handful of
patterns that appear in nearly every production system, what each costs, and how to tell which one a
problem calls for.

## What you will be able to do

- Decide whether a task needs one call, a workflow or an agent, and defend the choice with numbers
- Build chains with gates, and routers that know when to give up
- Run model calls in parallel, combine votes, and predict when voting helps
- Let a model plan work at run time while your code keeps the plan safe
- Build a revision loop that stops, and returns its best draft
- Recognise when a plan should be a graph, and when search is worth its price

## Prerequisites

- [Module 02](../02-prompt-and-context-engineering/README.md): structured outputs
- [Module 03](../03-tools-and-agent-loop/README.md): the agent loop
- Python's `asyncio` at the level of `gather` and `await`. Lesson 3 recaps what you need

**Time:** 11 to 14 hours. About 4 for the lessons, 7 to 10 for the labs.

## Lessons

| # | Lesson | You will learn |
|---|---|---|
| 1 | [Workflows and agents](lessons/01-workflows-and-agents.md) | The spectrum of control, and how errors compound |
| 2 | [Chaining and routing](lessons/02-chaining-and-routing.md) | Splitting work into steps with gates, and into specialised paths |
| 3 | [Parallelization and voting](lessons/03-parallelization-and-voting.md) | Sectioning, map-reduce, and the arithmetic of majorities |
| 4 | [Orchestrator-workers](lessons/04-orchestrator-workers.md) | Plans written by a model, checked and run by code |
| 5 | [Evaluator-optimizer and reflection](lessons/05-evaluator-optimizer.md) | Revision loops, and why self-criticism alone disappoints |
| 6 | [Planners, graphs and tree search](lessons/06-planners-graphs-and-search.md) | Plan-and-execute, replanning, DAGs, beam search |

## Labs

| Lab | You will build | After lesson |
|---|---|---|
| [lab01_support_router](labs/lab01_support_router/README.md) | A support desk with routing, a refund chain and a human fallback | 2 |
| [lab02_orchestrator_workers](labs/lab02_orchestrator_workers/README.md) | A planner whose tasks run concurrently as a graph | 4 |
| [lab03_evaluator_optimizer](labs/lab03_evaluator_optimizer/README.md) | A writing loop with checks, a judge and three ways to stop | 5 |

Finish with the [quiz](quiz.md). Next: [Module 07: MCP](../07-mcp/README.md).
