# Module 02: Prompt and context engineering

A model does what its input leads it to do. This module teaches you to control that input: to write
prompts that say what you mean, to get data back in a shape your code can use, to decide what goes
into a limited context, and to know whether a change made things better.

Everything later in the course rests on this. A tool description is a prompt. Retrieval is context
selection. An agent that goes wrong on step 30 nearly always has a context problem.

## What you will be able to do

- Write a prompt whose every line has a purpose, and assemble it in code from stable and changing
  parts.
- Choose between instructions, examples, reasoning and more context, based on how the output fails.
- Get schema-valid data from a model, repair malformed output, and catch output that is well formed
  but wrong.
- Work out what a growing context costs, and cut it without losing what matters.
- Measure prompt changes, release them gradually, and roll them back.

## Before you start

- [Module 01: LLM fundamentals](../01-llm-fundamentals/README.md), for tokens, attention, caching
  and stop reasons.
- Python type hints and [pydantic](https://docs.pydantic.dev/latest/) basics.

No API key is needed. With one, the lab demos run against a real model.

**Time:** 10 to 12 hours: about 4 for the lessons, 6 for the labs, and the rest for the quiz and one
stretch goal.

## Lessons

| # | Lesson | The question it answers |
|---|---|---|
| 01 | [The anatomy of a prompt](lessons/01-prompt-anatomy.md) | What goes into a prompt, and in what order? |
| 02 | [Examples and reasoning](lessons/02-examples-and-reasoning.md) | When should I show, and when should I let it think? |
| 03 | [Structured outputs](lessons/03-structured-outputs.md) | How do I get data I can rely on? |
| 04 | [Context engineering](lessons/04-context-engineering.md) | What should the model see, and what should it not? |
| 05 | [Prompt iteration and versioning](lessons/05-prompt-iteration-and-versioning.md) | How do I know that a change helped? |

## Labs

| Lab | You build | After lesson |
|---|---|---|
| [01: Structured extractor](labs/lab01_structured_extractor/README.md) | An invoice reader that validates, repairs and checks its own output | 03 |
| [02: Prompt optimizer](labs/lab02_prompt_optimizer/README.md) | Templates, scoring, an automatic prompt search, and a registry with rollback | 05 |

Run a lab's tests against your code, or against the reference answer:

```bash
uv run pytest modules/02-prompt-and-context-engineering/labs/lab01_structured_extractor
LAB=solution uv run pytest modules/02-prompt-and-context-engineering/labs/lab01_structured_extractor
```

## Finish

Take the [quiz](quiz.md). You are ready to move on if you can explain, without looking:

1. why a timestamp in a system prompt can multiply your bill;
2. why "retry on form, escalate on content" is a rule worth following;
3. why a prompt that scores 100% may be worse than one that scores 90%.

**Next:** [Module 03: Tools and the agent loop](../03-tools-and-agent-loop/README.md)
