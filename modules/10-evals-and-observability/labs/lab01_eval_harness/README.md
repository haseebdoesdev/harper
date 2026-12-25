# Lab 01: An evaluation harness

You are going to build the program that answers the question "did my change help?". It loads a set of cases,
runs a system over them, grades the results, puts error bars on the score, compares two versions, and decides
whether the new one may ship.

The system under test sorts support tickets into `billing`, `technical` or `account`, and marks the urgent
ones. The dataset has twelve tickets, two of which are tricky on purpose.

**Time:** 2 to 3 hours. **Files:** edit [`starter.py`](starter.py); the data is in
[`data/tickets.jsonl`](data/tickets.jsonl).

```bash
uv run pytest modules/10-evals-and-observability/labs/lab01_eval_harness
```

Run it now. Everything fails. Work through the steps in order, and use `-k step1` to run the tests of one
step.

## Step 1: load the dataset

Write `load_cases`. The file is in JSON Lines format: one JSON object per line.

**Why be strict?** A dataset is edited by hand, by several people, for years. Two cases with the same id
silently become one, and a missing field turns up an hour later as a strange score. Every error should name
the line, because the person reading it has a file with 400 lines open.

**You know it works when** the `step1` tests pass, including the ones with broken files.

## Step 2: a grader

Write `json_field`. It is a function that *returns* a grader. `json_field("category")` checks one field, and
you can combine as many as you like.

**Why one grader per field?** "3 of 12 failed" tells you little. "`urgent` is wrong in 3 of 12, `category` in
none" tells you where to look.

**The trap:** `json.loads("null")` succeeds and returns `None`. So does `json.loads("[1]")`, which returns a
list. Bad output from the system must become a failed grade with a reason, never an exception.

## Step 3: run everything

Write `run_eval`. Use a `ThreadPoolExecutor`, since the time goes into waiting for the model.

There are two kinds of exception here, and they need opposite treatment:

- The **system** raises: a timeout, a refusal, a crash. That is a result, and the result is "failed". Record it
  and go on. One bad case must not throw away the other 399.
- A **grader** raises: your eval has a bug. Stop loudly. If you swallowed it, every case would "fail", and you
  would spend the afternoon fixing a system that was fine.

**You know it works when** the parallelism test passes. It uses a barrier that opens only when four calls are
in progress at the same time.

## Step 4: summaries

Write `pass_at_k`, `pass_all_k` and `by_tag`. (`case_rate` and `pass_rate` are given.)

With one trial per case, the first two are the same. With several, the gap between them measures how
unreliable the system is. If `pass_at_k` is 95% and `pass_all_k` is 60%, the system knows how to do the job
and does not do it dependably.

*If you came here from lesson 3, this is a good place to stop. Come back after lesson 5.*

## Step 5: error bars

Write `wilson_interval`. The formula, with `p = passed / total`:

```
denominator = 1 + z² / n
centre      = (p + z² / 2n) / denominator
margin      = z * sqrt(p(1 - p) / n + z² / 4n²) / denominator
```

Clamp the result to the range from 0 to 1.

**Check yourself first:** what should the interval be for 20 out of 20? If your answer has zero width, read
lesson 5 again.

## Step 6: compare two versions

Write `compare`. For each case, subtract the baseline's rate from the candidate's. The mean of those
differences is `delta`, and their spread gives the interval: `1.96 * sqrt(variance / n)`, where `variance`
is the sample variance, which divides by `n - 1`.

Return the names of the cases that got worse and better too. In practice people read those lists more than the
interval.

## Step 7: the gate

Write `gate`. It returns the reasons to block, and an empty list means "may ship". A critical case that got
worse blocks the release however good the average is.

## See it work

```bash
uv run python modules/10-evals-and-observability/labs/lab01_eval_harness/solution.py
```

```text
v1: 83% of 12 cases, 95% CI 55% to 95%
  by tag: account 75%, billing 100%, plain 100%, technical 75%, tricky 0%, urgent 100%
  FAIL tech-04: category: want 'technical', got 'billing'
  FAIL acct-04: urgent: want False, got True
v2: 100% of 12 cases, 95% CI 76% to 100%
  by tag: account 100%, billing 100%, plain 100%, technical 100%, tricky 100%, urgent 100%

v2 - v1: +16.7%, 95% CI -5.4% to +38.7%
fixed: ['tech-04', 'acct-04']  broke: []
gate: may ship
```

Read this critically. The candidate fixed two cases and broke none, and the interval for the difference still
includes zero. Twelve cases are too few to prove a gain of 17 points. The gate lets it through because it asks
a weaker question: is there evidence of *harm*? The v2 prompt was also written by somebody who had seen those
two failures. What would you want to run before you believed the 100%?

The models here are scripted, so the numbers never change. With a key in `.env` the same program evaluates a
real model.

## Stretch goals

1. **Add ten cases** that a real model gets wrong. Harder than it sounds.
2. **Exact test.** Add a sign test p-value to `Comparison`, and compare its verdict with the interval's.
3. **Clusters.** Give cases a `group`, and compute the interval over group averages.
4. **Cache** results on disk, keyed by a hash of the prompt, the input, the model and the trial number.
5. **Cost.** Make the system return usage as well as text, and add the cost per case to the report and to the
   gate.
