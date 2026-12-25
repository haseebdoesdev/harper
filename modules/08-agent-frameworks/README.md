# Module 08: Agent frameworks

You have built an agent loop, memory and an MCP client by hand. Now you will build one small system, a refund desk, in the
frameworks teams actually use, and learn to judge them by what happens on the hard case: a refund that must wait for a
person.

**Time:** 12 to 14 hours, about half of it in the labs.

**Before you start:** finish [module 03](../03-tools-and-agent-loop/README.md) (the loop),
[module 05](../05-memory-and-state/README.md) (checkpoints) and
[module 06](../06-workflows-and-patterns/README.md) (workflows versus agents). Lessons assume you can read `async` Python.

**Install the extras once:**

```bash
uv sync --all-extras
```

## What you will be able to do

- Evaluate a framework on your own problem in half a day, with evidence.
- Build agents with the OpenAI Agents SDK, LangGraph and Pydantic AI, including typed results and human approval.
- Read CrewAI, Google ADK and Claude Agent SDK code, and say where each fits.
- Test framework code offline with fake models.
- Keep business rules out of the framework, so that changing your mind later is affordable.

## Lessons

| # | Lesson | Key question |
|---|---|---|
| 1 | [How to judge a framework](lessons/01-judging-a-framework.md) | What does it do that a hundred lines would not? |
| 2 | [The OpenAI Agents SDK](lessons/02-openai-agents-sdk.md) | How do you pause a loop and continue tomorrow? |
| 3 | [LangGraph](lessons/03-langgraph.md) | What do you gain by drawing the path? |
| 4 | [CrewAI](lessons/04-crewai.md) | What is the framework saying on your behalf? |
| 5 | [Pydantic AI, Google ADK, Claude Agent SDK](lessons/05-pydantic-ai-adk-claude.md) | Types, events or a finished agent? |
| 6 | [Choosing and migrating](lessons/06-choosing-and-migrating.md) | How do you make the choice reversible? |

## Labs

All three build the same refund desk. Do at least two, or the comparison is lost.

| Lab | You build | Do it after |
|---|---|---|
| [01 OpenAI Agents SDK](labs/lab01_openai_agents/README.md) | Triage, handoff, guardrail, and approvals that pause the run | Lesson 2 |
| [02 LangGraph](labs/lab02_langgraph/README.md) | A state machine that survives a restart in the middle of an approval | Lesson 3 |
| [03 Pydantic AI](labs/lab03_pydantic_ai/README.md) | A typed agent whose claims are checked against the ledger | Lesson 5 |

Finish with the [quiz](quiz.md).

## Running things

From the repository root:

```bash
# test your code, then the reference solution
uv run pytest modules/08-agent-frameworks/labs/lab01_openai_agents
LAB=solution uv run pytest modules/08-agent-frameworks/labs/lab01_openai_agents

# watch it work
uv run python modules/08-agent-frameworks/labs/lab01_openai_agents/solution.py
```

Everything runs offline with scripted models. Labs 01 and 03 use the frameworks' own model layers instead of `aiprep`'s, so
their settings for a real model differ; each brief says which variable to set.

## A note on versions

Code and claims were checked in December 2026 against `openai-agents` 0.30.0, `langgraph` 1.3.6, `pydantic-ai-slim` 2.84.0,
`crewai` 1.15.54, `google-adk` 2.17.1 and `claude-agent-sdk` 0.2.205. These libraries change quickly. If something here
does not match what you see, trust the installed package and its documentation.
