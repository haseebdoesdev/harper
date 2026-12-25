# Module 10: Evals and observability

You can now build agents. This module is about knowing whether they work. You will build the tools that let
a team change a prompt on Tuesday and say on Wednesday, with numbers, whether that was a good idea: an
evaluation harness, a calibrated LLM judge, and an analyzer that reads agent traces and points at what went
wrong.

**Time:** 12 to 14 hours, about half of it in the labs.

**Before you start:** finish [module 03](../03-tools-and-agent-loop/README.md) (the agent loop) and
[module 02](../02-prompt-and-context-engineering/README.md) (structured outputs). The statistics start from
zero. You need nothing beyond averages and square roots.

## What you will be able to do

- Turn a pile of real conversations into a dataset that is worth measuring against.
- Choose between code, model and human graders, and write each kind well.
- Measure how often an LLM judge is wrong, and correct for it.
- Grade agents by outcome, and check their path against rules.
- Say whether a difference between two versions is real, and how many cases you need to tell.
- Trace an agent, map the trace to OpenTelemetry, and find loops and hidden failures in it.
- Put all of this into CI as a gate that people trust.

## Lessons

| # | Lesson | Key question |
|---|---|---|
| 1 | [Why evals](lessons/01-why-evals.md) | Why is "it looks better" not enough? |
| 2 | [Building datasets](lessons/02-building-datasets.md) | Which cases, and how many? |
| 3 | [Graders and calibration](lessons/03-graders-and-calibration.md) | Who decides what is good, and how often are they wrong? |
| 4 | [Evaluating agents and trajectories](lessons/04-evaluating-agents.md) | Do you grade the destination or the road? |
| 5 | [Statistics for evals](lessons/05-statistics.md) | Is four points better really better? |
| 6 | [Tracing and OpenTelemetry](lessons/06-tracing-and-opentelemetry.md) | What did it do in those 32 seconds? |
| 7 | [Evals in CI](lessons/07-evals-in-ci.md) | How do you make sure that the evals are run? |

## Labs

| Lab | You build | Do it after |
|---|---|---|
| [01 Eval harness](labs/lab01_eval_harness/README.md) | Datasets, graders, parallel trials, confidence intervals, a release gate | Lesson 3 (steps 1 to 4), lesson 5 (steps 5 to 7) |
| [02 LLM judge](labs/lab02_llm_judge/README.md) | A judge, its error rates, and a correction for them | Lesson 3 |
| [03 Trace analyzer](labs/lab03_trace_analyzer/README.md) | A tool that explains what an agent did and flags known failure shapes | Lesson 6 |

Finish with the [quiz](quiz.md).

## Running things

From the repository root:

```bash
# test your code, then the reference solution
uv run pytest modules/10-evals-and-observability/labs/lab01_eval_harness
LAB=solution uv run pytest modules/10-evals-and-observability/labs/lab01_eval_harness

# see a finished one work (offline, or against a real model if you set a key)
uv run python modules/10-evals-and-observability/labs/lab01_eval_harness/solution.py
```

## Where this goes next

The harness from Lab 01 comes back in [module 11](../11-safety-and-security/README.md), where the cases are
attacks, and in the capstones, each of which asks for an eval suite as part of the work.
