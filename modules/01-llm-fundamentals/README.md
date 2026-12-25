# Module 01: LLM fundamentals

You can use a language model without knowing how it works, in the way that you can drive without knowing what
a gearbox does. That lasts until something goes wrong. This module opens the bonnet, far enough to predict how
models behave, what they cost and why they fail.

## What you will be able to do

- Explain how a model turns text into a probability for every possible next token, and how training gets it there.
- Predict which inputs will use many tokens, and which tasks tokenization makes hard.
- Implement attention, multiple heads and a KV cache in numpy, and say what each is for.
- Call any model API with streaming, correct handling of stop reasons, and sensible retries.
- Choose a model for a task by measuring, and estimate its bill before building.

## Prerequisites

- [Module 00](../00-orientation/README.md), with a working environment.
- For lesson 3 and lab 2: what a matrix product is. The lesson works through the numbers by hand.

## Lessons

| # | Lesson | Time |
|---|---|---|
| 1 | [How LLMs work](lessons/01-how-llms-work.md) | 45 min |
| 2 | [Tokens and context windows](lessons/02-tokens-and-context-windows.md) | 40 min |
| 3 | [Attention from scratch](lessons/03-attention-from-scratch.md) | 60 min |
| 4 | [Model APIs, streaming and errors](lessons/04-model-apis-streaming-and-errors.md) | 50 min |
| 5 | [Choosing models and controlling cost](lessons/05-choosing-models-and-cost.md) | 40 min |

## Labs

| Lab | You build | After lesson | Time |
|---|---|---|---|
| [lab01_bpe_tokenizer](labs/lab01_bpe_tokenizer/README.md) | The tokenizer algorithm behind GPT-style models | 2 | 90 min |
| [lab02_attention](labs/lab02_attention/README.md) | Multi-head attention with a KV cache | 3 | 2 h |
| [lab03_resilient_client](labs/lab03_resilient_client/README.md) | A client wrapper that survives outages, rate limits and broken streams | 4 | 2 h |

Then take the [quiz](quiz.md).

**Total time:** about 10 hours.

Lab 2 is the most mathematical in the course. If you are here mainly to build products and it is slowing you down,
do steps 1 to 3 and come back later. Do not skip lab 3.

**Next:** [Module 02: Prompt and context engineering](../02-prompt-and-context-engineering/README.md)
