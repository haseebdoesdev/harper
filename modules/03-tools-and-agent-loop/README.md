# Module 03: Tools and the agent loop

This is the heart of the course. You will build an agent from nothing: turn functions into tools, read
the JSON that travels between you and the model, write the loop that connects them, and then use it to
build an agent that answers business questions from a real database.

**Time:** 10 to 12 hours, about half of it in the labs.

**Before you start:** finish [module 01](../01-llm-fundamentals/README.md) (messages, tokens, stop
reasons) and [module 02](../02-prompt-and-context-engineering/README.md) (JSON Schema and structured
outputs). You need to be comfortable with Python functions, type hints and exceptions. Lab 03 uses basic
SQL.

## What you will be able to do

- Decide whether a problem needs an agent, a workflow or a single call, and defend the choice.
- Read and write the raw tool calling JSON of the Anthropic and OpenAI APIs.
- Implement an agent loop with limits, parallel calls, error feedback and a clear outcome.
- Design tools that models use correctly, and fix the ones they do not.
- Diagnose a misbehaving agent from its trace.
- Explain ReAct, and why most agents no longer parse text.

## Lessons

| # | Lesson | Key question |
|---|---|---|
| 1 | [What an agent is](lessons/01-what-is-an-agent.md) | When should a model choose the steps? |
| 2 | [Tool calling on the wire](lessons/02-tool-calling-on-the-wire.md) | What do you and the model really send each other? |
| 3 | [The agent loop from scratch](lessons/03-the-agent-loop.md) | What is wrong with `while True`? |
| 4 | [Designing tools](lessons/04-designing-tools.md) | Why does the same model shine for one team and fail for another? |
| 5 | [Planning, stopping and error recovery](lessons/05-planning-stopping-and-recovery.md) | How do you keep a long run on course? |
| 6 | [ReAct, and what became of it](lessons/06-react.md) | How did this work before tool calling APIs? |

## Labs

| Lab | You build | Do it after |
|---|---|---|
| [01 Tool decorator](labs/lab01_tool_decorator/README.md) | `@tool`: type hints to JSON Schema, validation, safe execution | Lesson 2 |
| [02 Agent loop](labs/lab02_agent_loop/README.md) | A loop with limits, parallel calls and repeat detection | Lesson 3 |
| [03 Data analyst agent](labs/lab03_data_analyst_agent/README.md) | An agent that explores a SQL database and proves its numbers | Lesson 6 |

Labs 01 and 02 build your own versions of [`aiprep/tools.py`](../../aiprep/tools.py) and
[`aiprep/agent.py`](../../aiprep/agent.py). Do not read those files until you have finished the labs, then
compare.

Finish with the [quiz](quiz.md).

## Running things

From the repository root:

```bash
# test your code, then the reference solution
uv run pytest modules/03-tools-and-agent-loop/labs/lab01_tool_decorator
LAB=solution uv run pytest modules/03-tools-and-agent-loop/labs/lab01_tool_decorator

# watch a finished agent work (offline, or with a real model if you set a key)
uv run python modules/03-tools-and-agent-loop/labs/lab02_agent_loop/solution.py
```

Lesson code runs from the repository root too. Within a lesson, later blocks use names defined in
earlier ones, so run them in order in one session, such as a notebook or `uv run python`.

**Next module:** [04 RAG and vector search](../04-rag-and-vector-search/README.md)
