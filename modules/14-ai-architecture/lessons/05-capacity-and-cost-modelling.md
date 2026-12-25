# 05. Capacity and cost modelling

## The problem

Three questions will be asked before anyone approves your design. What will it cost? Will it cope at peak?
What happens if it succeeds and traffic triples? "It depends" is true and useless.

A model of the system, meaning a small program with your assumptions as inputs, answers all three. Its real
value is not the answer, which will be wrong. It is that it shows **which assumption the answer depends
on**, so that you know what to go and measure.

## Step 1: describe the shape of one run

For an agent, six numbers are enough.

| Input | Our example | Where to get it |
|---|---|---|
| System prompt and tool definitions | 6,000 tokens | Count it. It is a file |
| The task and anything fetched up front | 1,500 tokens | Average of real cases |
| Model calls per run | 5 | Traces of a prototype |
| Output per call, including reasoning | 400 tokens | Traces |
| Tool results per call | 1,200 tokens | Traces. Watch for the long tail |
| Seconds per step, model and tool | 6 s | Traces |

Before a prototype exists, guess, and mark each number as a guess. After it exists, use the *distribution*,
not one example: averages for cost, high percentiles for latency and limits.

## Step 2: count the tokens properly

Here is where most estimates go wrong. A model API is stateless, so **every call resends the entire
history.** Five calls do not send 7,500 tokens five times. They send:

```
call 1    7,500
call 2    9,100    + 400 output + 1,200 tool result
call 3   10,700
call 4   12,300
call 5   13,900
total    53,500
```

With *n* calls, a first prompt *P* and growth *g* per step, the total input is `nP + g × n(n − 1) / 2`. The
second part is quadratic. Doubling the steps more than doubles the tokens.

**Prompt caching** changes the price, not the count. When a prompt starts with the same bytes as a recent
one, the provider reads that part from a cache at a large discount. In an append-only agent loop, almost
everything in call *k* was in call *k − 1*:

```
call 1    6,000 cached    1,500 fresh     (another run already cached the system prompt)
call 2    7,500 cached    1,600 fresh
call 3    9,100 cached    1,600 fresh
call 4   10,700 cached    1,600 fresh
call 5   12,300 cached    1,600 fresh
total    45,600 cached    7,900 fresh
```

## Step 3: turn tokens into money

Prices for `claude-opus-5-6` in December 2026, per million tokens: $4.00 input, $0.20 cached input, $20.00
output.

```
fresh     7,900 × $4.00  / 1M = $0.0316
cached   45,600 × $0.20  / 1M = $0.0091
output    2,000 × $20.00 / 1M = $0.0400
                                -------
per run                         $0.0807
```

At 20,000 runs a day for 30 days: **$48,432 a month**. Without caching, all 53,500 input tokens cost full
price: $0.254 a run and **$152,400 a month**.

Two things follow. Half of the cost of a run is 2,000 output tokens, though they are under 4% of the tokens.
And caching is not an optimisation to add later. It is a factor of three, and it depends on an architectural
property: the prompt must be **append-only**. A timestamp at the top of the system prompt, or a tool list
that comes out in a different order each time, silently turns the second figure into the first.

How the two behave as runs get longer:

| Steps | Input tokens | Cost, cached | Cost, uncached |
|---|---|---|---|
| 1 | 7,500 | $0.015 | $0.038 |
| 2 | 16,600 | $0.031 | $0.082 |
| 5 | 53,500 | $0.081 | $0.254 |
| 10 | 147,000 | $0.170 | $0.668 |
| 20 | 454,000 | $0.372 | $1.976 |

From 5 steps to 20 is 4 times the steps, 4.6 times the cached cost and 7.8 times the uncached cost. Long runs
without caching are what surprise people on the first invoice.

**What this model leaves out.** Writing to the cache costs 1.25 times the input price on the Claude API, so
the 7,900 fresh tokens are really about $0.0395, which makes the run 10% dearer. Failed and retried calls are
billed as well. So are evals, development and other people's experiments. Hosting, search and tracing are
usually small beside the tokens, and staff are usually not. Add 20 to 30% for what you forgot, and say that
you did.

## Step 4: from a day to a peak

Capacity is about the worst hour, not the average one. Twenty thousand runs a day is 0.23 a second on
average. If the busiest hour carries three times the average, that is **0.69 runs a second**. Business
traffic in one time zone often has a peak factor of 3 to 5. Get yours from existing logs.

How many runs are in progress at once? **Little's law**: the average number in a system equals the arrival
rate times the average time each spends there.

```
L = λ × W = 0.69 runs/s × 30 s = 20.8 runs in progress
```

It holds whatever the distribution of arrivals or durations, as long as the system is stable, meaning work is
finished as fast as it arrives. Use it to sanity-check any capacity claim.

## Step 5: an average is not a size

It is tempting to run 21 workers. Look at what happens. This is one simulated peak hour with random arrivals
and long-tailed durations averaging 30 seconds:

| Slots | Median wait | 95th percentile wait |
|---|---|---|
| 19 | 190 s | 318 s |
| 21 | 23 s | 83 s |
| 23 | 0.7 s | 23 s |
| 25 | 0 s | 10 s |
| 28 | 0 s | 3.3 s |
| 31 | 0 s | 0 s |

At 21 slots, the "right" number, the typical user waits 23 seconds before anything starts. Two fewer and the
queue grows for the whole hour. Seven more and the wait nearly disappears. **Queues get dramatically worse as
utilisation approaches 100%**, so plan for headroom: here about a third more than the average.

The headroom shrinks with scale. At ten times the traffic the average is 208 and 220 slots are enough for the
same 5-second target, only 6% more. Small systems need proportionally more slack.

This also tells you what the workers are for. An agent run spends nearly all of its 30 seconds waiting for a
network reply. Thirty concurrent runs fit easily in one asynchronous process. The scarce resource is seldom
your CPU. It is usually the next one.

## Step 6: the provider's limits

Providers cap requests, input tokens and output tokens per minute, each separately. Compare the peak minute
with each cap. For our workload at 41.7 runs a minute, against Anthropic's published Start-tier limits for this
model in December 2026:

| Limit | At peak | Allowed | Used |
|---|---|---|---|
| Requests per minute | 208 | 4,000 | 5% |
| Input tokens per minute, uncached only | 329,167 | 2,000,000 | 16% |
| Output tokens per minute | 83,333 | 400,000 | 21% |

Output is the **bottleneck**: the first limit you will reach, at 4.8 times this peak. Knowing which it is tells
you which lever works. Trimming the prompt would do nothing here.

Details worth checking for your own provider:

- On the Claude API, cached reads do not count towards the input limit. Without caching this workload would use
  2.2 million tokens a minute and be **over** the limit. Caching is a capacity feature as well as a saving.
- Limits usually belong to the organisation, so other teams share them.
- A 60-per-minute limit may be enforced as 1 per second, so bursts fail sooner than the arithmetic suggests.
- Some providers also limit how *fast* usage may rise. Launching to everybody at 9:00 on Monday can fail even
  when the final level is allowed. A staged rollout avoids that.
- There may be a monthly spending cap. Anthropic's Start tier had one of $500, which this workload would pass
  within eight hours.

## Step 7: find the assumption that matters

Raise each input by 50%, one at a time, and see how the monthly bill moves.

```
steps               +65%
output_tokens       +29%
tool_result_tokens  +13%
task_tokens         +4%
system_tokens       +4%
```

Teams spend afternoons shortening the system prompt. It is the least important number here. The steps per run
matter 17 times as much, and it is also the number you know least about before building. So the most valuable
thing to do this week is to run a prototype on 50 real cases and count steps.

This is called a **sensitivity analysis**. Always include one. It turns "is your estimate right?" into "here is
what it hinges on, and here is how we will find out".

Then present a range, not a point. With steps between 4 and 8 and everything else fixed, this workload costs
between about $38,000 and $80,000 a month. "Probably about $50,000, up to $80,000 if tasks turn out longer; we
will know after the pilot" is an answer finance can use.

## The levers, in order

When the number is too high, work down this list. The early ones cost no quality.

1. **Make caching work.** Keep the prompt append-only and check the cached share in real usage data.
2. **Stop waste.** Cap and trim tool results, stop resending unused documents, end loops that repeat.
3. **Move what can wait to batch.** Anthropic and others charge half price for asynchronous jobs.
4. **Reduce steps.** One tool that returns what is needed beats three that each return part of it.
5. **Lower the reasoning effort** where evals show no loss.
6. **Use a cheaper model for some of the traffic.** On `claude-sonnet-5-6` the same tokens cost $24,216, half as
   much. This needs an eval first, and a cheaper model that takes more steps may not be cheaper.
7. **Change the shape.** Go back to [lesson 03](03-reference-architectures.md).

## What goes wrong

- **Multiplying one call's tokens by the number of steps**, and so missing the quadratic part.
- **Planning for the average.** Averages do not queue, but people do.
- **Cost per request instead of cost per completed task.** If 40% of runs succeed, each success costs 2.5 runs.
- **A spreadsheet nobody can change.** If the assumptions are not in one place with names, the first "what if"
  kills it.
- **Never comparing with reality.** Two weeks after launch, put measured values next to the assumptions. The
  gaps are the most useful thing you will learn.

## When not to do this

If the workload is 200 internal requests a day, write one line: "about 200 × $0.10 = $20 a day" and move on.
Model carefully when the bill, the limits or the latency could change the design.

## Check yourself

1. A run has a first prompt of 5,000 tokens, grows by 2,000 a step and takes 10 steps. How many input tokens is
   that in total?
2. Your service handles 3 runs a second and each takes 40 seconds. You have 100 slots. What happens?
3. Peak use is 90% of the output-token limit. A colleague suggests caching. Does it help?
4. Why would you present a sensitivity table to a finance director who only asked for one number?

<details><summary>Answers</summary>

1. 10 × 5,000 + 2,000 × 10 × 9 / 2 = 50,000 + 90,000 = 140,000. More than half is history.
2. Little's law needs 120 in progress on average, and there are 100 slots. The queue grows without limit for as
   long as the peak lasts. No clever scheduling helps: add slots, shorten runs or turn work away.
3. No. Caching affects input. Shorten outputs, lower effort, move some work to batch or another model, or ask
   for a higher limit.
4. The one number will be wrong. The table says what would make it wrong and by how much, so they can plan a
   reserve and you can agree on what gets measured first.

</details>

**Lab:** [Capacity planner](../labs/lab01_capacity_planner/README.md). You build the tool that produced every
number in this lesson.

**Next:** [06. Decisions and design reviews](06-decisions-and-design-reviews.md)

## Further reading

- [Claude pricing](https://platform.claude.com/docs/en/about-claude/pricing) and
  [rate limits](https://platform.claude.com/docs/en/api/rate-limits). Sources for the figures here, read in
  December 2026.
- [Little's law](https://en.wikipedia.org/wiki/Little%27s_law). The statement and its conditions.
