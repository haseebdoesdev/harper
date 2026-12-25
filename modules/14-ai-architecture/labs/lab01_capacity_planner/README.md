# Lab 01: Capacity planner

**Time:** 90 to 120 minutes. **Before you start:** [Lesson 05](../../lessons/05-capacity-and-cost-modelling.md).

Someone in a planning meeting asks: "20,000 support requests a day. What will it cost, will we hit
the rate limit, and how many workers do we need?" You are going to build the tool that answers in
one second, and then use it to find out which of your guesses is worth checking.

The planner takes two descriptions as input: the *shape* of one agent run (`AgentRun`) and the
*traffic* (`Workload`). Everything else is derived.

```bash
uv run pytest modules/14-ai-architecture/labs/lab01_capacity_planner
uv run python modules/14-ai-architecture/labs/lab01_capacity_planner/starter.py
```

## Step 1: tokens for one run

Build `run_usage`. An agent makes several model calls per run, and **every call resends the whole
history**. If the first prompt is 1,100 tokens and each turn adds 200 (50 of output, 150 of tool
result), three calls send 1,100 + 1,300 + 1,500 = 3,900 tokens, not 3,300.

With caching, each call reads the *previous* prompt from the cache and pays full price only for
what is new. Assume the system prompt is already cached by some earlier run, so call 1 reads that.

`Usage.input_tokens` counts every prompt token, cached or not. `cached_tokens` is the part of it
that was read from cache.

**It works when** the three `step1` tests pass. If you got 3,300, you forgot the growing history.

## Step 2: monthly cost

Build `monthly_cost` from `run_usage` and `aiprep.cost.cost_usd`.

**It works when** `step2` passes. Try `caching=False` on the same workload: for the lab's support
agent the bill roughly triples.

## Step 3: peak load and concurrency

Build `peak_runs_per_second` and `concurrent_runs`. A day has 86,400 seconds, but nobody sends
traffic evenly, so multiply by the peak factor. Then apply Little's law: the average number of
things in progress equals the arrival rate times how long each one takes.

**It works when** `step3` passes. The unit check: runs/second × seconds = runs.

## Step 4: the quota

Build `quota_use` and the two properties on `QuotaUse`. Providers cap requests, input tokens and
output tokens per minute, separately. Two traps:

- The request limit counts *model calls*, not agent runs.
- On the Claude API, tokens read from cache do not count towards the input limit. Check your own
  provider: this rule is not universal.

**It works when** `step4` passes, and `bottleneck` names the limit you would hit first.

## Step 5: size the worker pool

Little's law gives an *average*. Real arrivals bunch up and some runs are slow, so a pool sized for
the average is overloaded about half the time. Build `queue_waits`, a small discrete-event
simulation: each run takes the slot that frees up soonest and waits if none is free. A heap holding
"when does each slot become free" makes this a few lines.

Then `slots_needed` finds the smallest pool that keeps the 95th percentile wait under a target.

**It works when** the four `step5` tests pass. `sample_traffic` is provided and gives you a
realistic peak hour.

## Step 6: which assumption matters?

Every input is a guess before launch. Build `sensitivity`: raise each token input by 50%, one at a
time, and report how much the bill moves, biggest first.

**It works when** `step6` passes. Now run `main()`. Which guess should you go and measure? Is it
the one people argue about in meetings?

## Reflect

1. `steps` moves the bill by more than 50% when it grows by 50%. Why is that?
2. Which would you do first to cut this bill: shorten the system prompt, or cap tool results?
3. The pool needs about 1.4 times the average concurrency. What happens to that ratio at 10 times
   the traffic? Predict, then change `runs_per_day` and check.

<details><summary>Answers</summary>

1. Steps multiply output tokens (a linear effect) and also lengthen the history that every later
   call resends (a quadratic effect). The sum grows faster than the step count.
2. Tool results. The system prompt is always read from cache at a twentieth of the input price, so
   50% more of it adds 4%. Tool results enter once at full price and are then re-read: 13%.
3. It falls towards 1. Random bunching averages out as traffic grows, so large pools run
   efficiently at higher utilisation than small ones.

</details>

## Stretch goals

- **Cache writes.** Anthropic charges 1.25 times the input price to write a five-minute cache
  entry, and `cost_usd` ignores that. Add it. How far off was the simple model?
- **A cold cache.** At 3 a.m. there may be no other run within the cache lifetime. Add the
  probability that the system prompt is cold, derived from the arrival rate.
- **Two models.** Route a share of runs to a cheaper model and find the share that meets a budget.
- **Uncertainty.** Replace each input with a (low, likely, high) range, sample 10,000 combinations
  and report the 10th, 50th and 90th percentile bill. This is the number to show finance.
