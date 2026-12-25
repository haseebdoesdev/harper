# Lab 01: your first agent

**Time:** 60 to 90 minutes. **You need:** [lesson 4](../../lessons/04-your-first-agent.md).

You will build a study coach. You tell it how many hours a week you have, and it works out how long parts of
this course will take. It must look the numbers up, not guess, so it gets two tools and a loop.

Work in `starter.py`. Run the tests for one step at a time from the course root:

```bash
uv run pytest modules/00-orientation/labs/lab01_first_agent -k step1
```

At the start, every test fails with `NotImplementedError`. That is expected.

## Step 1: ask a question

Write `ask(llm, question)`. Call the model once and return the text of its reply.

*Why:* everything else is built on this one call.

*It works when* `-k step1` passes.

## Step 2: write the tools

Write the bodies of `module_hours` and `weeks_needed`. The `@tool` decorator is already in place, so the
signature and docstring are what the model will see. Read them as if you knew nothing else.

- `module_hours` finds the topic in `COURSE_HOURS`, ignoring case and surrounding spaces. Models write
  "RAG", "rag" and "Rag" interchangeably. For an unknown topic, raise a `ValueError` whose message lists the
  valid ones.
- `weeks_needed` divides and rounds **up**: 25 hours at 6 a week is 5 weeks. Raise a `ValueError` if
  `hours_per_week` is zero or less.

*Why a good error message matters:* in step 3 the model will read it and use it to correct itself.

*It works when* `-k step2` passes.

## Step 3: run a tool safely

Write `run_tool(tools, name, args)`. It returns two things: text for the model, and whether the call failed.

- Find the tool by name. If there is none, return a message that lists the names that do exist, and `True`.
- Otherwise call `.run(args)` on it and return the text and `False`.
- If it raises, return the error's message and `True`. Do not let the exception escape.

*Why:* a crash ends the whole run. An error message gives the model a chance to recover.

*It works when* `-k step3` passes.

## Step 4: the loop

Write `run_agent(llm, tools, task, max_steps)`:

1. Start a list of messages with `Message.user(task)`. Import `Message` from `aiprep`.
2. Call the model with the messages, `system=SYSTEM` and the tools. `SYSTEM` holds the standing instructions.
3. Append `response.to_message()`.
4. If there are no tool calls, return the text.
5. Otherwise run **every** requested tool and append one `Message.tool_result(tool_call, text, is_error=failed)`
   for each. Go back to 2.
6. After `max_steps` model calls without an answer, raise `RuntimeError`.

*It works when* all tests pass, and the demo prints a plan:

```bash
uv run python modules/00-orientation/labs/lab01_first_agent/starter.py
```

Print each tool call as it happens. It is the easiest way to see what the agent is doing.

## If you are stuck

| Test failure | Likely cause |
|---|---|
| `script ran out` | your loop keeps going after the final answer |
| only one tool result in the history | you `return` or `break` inside the loop over tool calls |
| `tool_call_id` differs | you built the message by hand instead of using `Message.tool_result` |
| `4` weeks instead of `5` | you used `//` or `round`; look at `math.ceil` |

## Stretch goals

1. **Talk to it.** Configure a provider ([lesson 3](../../lessons/03-environment-setup.md)) and replace the fixed
   task with a `while True:` loop around `input()`. Keep the message history between questions so that "and at 10
   hours a week?" works.
2. **Fill in the real course.** Replace `COURSE_HOURS` with all 15 modules, and add a tool that lists them.
3. **Break it.** Change the docstring of `weeks_needed` to "Does a calculation." Run ten questions against a real
   model with each version. Does the behaviour change?
4. **Handle a cut-off reply.** `response.stop_reason` can be `"max_tokens"`, meaning that the reply was truncated.
   The loop you wrote returns the half-finished text as if it were an answer. Make it raise instead. Module 03
   treats this properly.
