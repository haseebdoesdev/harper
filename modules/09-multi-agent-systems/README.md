# Module 09: Multi-agent systems

When one agent is not enough, and how to know. You will build a supervisor with parallel workers, specialists that hand over a live conversation, and an experiment that shows when several opinions beat one, and what they cost.

**Time:** 11 to 13 hours, more than half of it in the labs.

**Before you start:** finish [module 03](../03-tools-and-agent-loop/README.md) (the agent loop) and [module 06](../06-workflows-and-patterns/README.md) (workflows). [Module 08](../08-agent-frameworks/README.md) helps but is not required: everything here is
built with `aiprep` and plain Python, so that nothing is hidden. Labs 01 and 03 use threads and `asyncio.gather`.

## What you will be able to do

- Decide, with a measured baseline, whether a task deserves more than one agent.
- Choose between supervisor, handoff, pipeline and blackboard designs, and explain the trade-off.
- Write briefs and reports that survive the gap between two contexts.
- Prevent lost updates when agents share state.
- Read and speak the A2A protocol to agents you do not own.
- Put limits on a team and account for its full cost.

## Lessons

| # | Lesson | Key question |
|---|---|---|
| 1 | [When many agents beat one](lessons/01-when-many-agents-beat-one.md) | What are you really splitting? |
| 2 | [Topologies](lessons/02-topologies.md) | Who decides what happens next? |
| 3 | [Communication and shared state](lessons/03-communication-and-shared-state.md) | Could a stranger act on this message? |
| 4 | [Agents from different owners: A2A](lessons/04-a2a.md) | How do you work with an agent you cannot see into? |
| 5 | [Failure modes and cost](lessons/05-failure-modes-and-cost.md) | Did the team earn its place? |

## Labs

| Lab | You build | Do it after |
|---|---|---|
| [01 Supervisor](labs/lab01_supervisor/README.md) | A lead agent that delegates in parallel, within a budget, and survives a failed worker | Lesson 3 |
| [02 Handoffs](labs/lab02_handoffs/README.md) | A support desk whose specialists transfer the conversation without looping | Lesson 3 |
| [03 Agent debate](labs/lab03_agent_debate/README.md) | Voting and debate, measured per correct answer | Lesson 5 |

Finish with the [quiz](quiz.md). The [deep research capstone](../../capstones/01-deep-research-agent/README.md) builds on Lab 01, and the
[support platform capstone](../../capstones/02-support-platform/README.md) on Lab 02.

## Running things

From the repository root:

```bash
# test your code, then the reference solution
uv run pytest modules/09-multi-agent-systems/labs/lab01_supervisor
LAB=solution uv run pytest modules/09-multi-agent-systems/labs/lab01_supervisor

# watch it work (offline, or with a real model if you set a key)
uv run python modules/09-multi-agent-systems/labs/lab01_supervisor/solution.py
```

Lesson 4 runs a small A2A server in its own throwaway environment; the commands are in the lesson.
