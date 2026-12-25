# Module 13: Open models and multimodal

Until now the model has been a service that reads and writes text. In this module you take it apart:
run it on your own hardware, shrink it, retrain it, and give it eyes and ears.

## What you will be able to do

- Choose an open model by licence, size and your own evaluation, and serve it to an agent
- Work out what hardware a model needs, including the memory that most estimates miss
- Decide whether fine-tuning is the right treatment, and argue the case with numbers
- Build a training dataset that is free of leaks, duplicates and personal data
- Explain LoRA and QLoRA from the matrices up, and run a real training script
- Choose between supervised tuning, preference tuning and distillation
- Add images, documents and voice to an agent, and control what they cost

## Before you start

You need modules [01](../01-llm-fundamentals/README.md) (tokens and attention),
[02](../02-prompt-and-context-engineering/README.md) and
[03](../03-tools-and-agent-loop/README.md). Module
[10](../10-evals-and-observability/README.md) helps, because every decision here rests on an
evaluation. You should be comfortable with matrix multiplication in numpy. Lab 01 uses the chain rule,
and its README lays out what to derive.

**You do not need a GPU.** All three labs run on a laptop in seconds, offline, with numpy. Lesson 4
also contains a full QLoRA script for when you have access to one.

**Time:** about 13 hours: 6 for the lessons, 5 for the labs, 2 for stretch goals and the quiz.

## Lessons

| # | Lesson | The question it answers |
|---|---|---|
| 1 | [The open model landscape and running locally](lessons/01-open-model-landscape.md) | Which model, under what terms, on what server? |
| 2 | [Quantization and hardware sizing](lessons/02-quantization-and-hardware.md) | Will it fit, and how fast will it be? |
| 3 | [When to fine-tune](lessons/03-when-to-fine-tune.md) | Is training the right treatment, and what data does it need? |
| 4 | [LoRA and QLoRA](lessons/04-lora-and-qlora.md) | How do you train a huge model on one GPU? |
| 5 | [Preference tuning and distillation](lessons/05-preferences-and-distillation.md) | What if you can judge but not demonstrate, or already have a better model? |
| 6 | [Multimodal agents](lessons/06-multimodal-agents.md) | How do you handle images, documents and speech? |

## Labs

| Lab | You build | After lesson | Time |
|---|---|---|---|
| [03: Quantize a model](labs/lab03_quantization/README.md) | 8-bit, 4-bit and NF4 quantizers, and a memory calculator | 2 | 90 min |
| [02: Build a fine-tuning dataset](labs/lab02_finetuning_dataset/README.md) | A pipeline from raw tickets to masked training examples | 3 | 2 h |
| [01: LoRA from scratch](labs/lab01_lora_from_scratch/README.md) | An adapter with hand-derived gradients | 4 | 90 min |

The table follows the order of the lessons, not the lab numbers. The labs are independent, so any
order works.

```bash
uv run pytest modules/13-open-models-and-multimodal/labs/lab03_quantization                # your code
LAB=solution uv run pytest modules/13-open-models-and-multimodal/labs/lab03_quantization   # the reference
```

Finish with the [quiz](quiz.md). Next is [module 14: AI architecture](../14-ai-architecture/README.md),
where these choices become parts of a system design.

Model names, prices, licences and library versions were checked in December 2026. This is the
fastest-moving module in the course, so check them again before you rely on them.
