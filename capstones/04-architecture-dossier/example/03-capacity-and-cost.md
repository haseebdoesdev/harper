# 3. Capacity and cost

Inputs are in `dossier.yaml`. Measured on 100 real cases with the prototype unless marked as a guess.

## Tokens and cost

| | `reader` | `investigator` |
|---|---|---|
| Model | `claude-sonnet-5-6` | `claude-opus-5-6` |
| Runs a day | 2,600 | 2,100 |
| Steps per run | 1 | 7 |
| Input tokens per run (cached) | 2,700 (1,800) | 76,650 (66,550) |
| Output tokens per run | 350 | 3,150 |
| Cost per run | $0.0055 | $0.1167 |
| **Cost per month** | **$427** | **$7,353** |

Total: **$7,780 a month** against a budget of $10,000, or about 10 cents per exception. Prices are list prices from December
2026. Information-only messages, 500 a day, are closed by rule and never reach the investigator.

Not included: evals (about $600 a month), hosting ($400), and the surcharge for writing to the prompt cache, which adds
about 9% to the investigator. Together they bring the total to roughly $9,400. That is inside the budget, without much room.

## Peak load

The busiest hour carries 3 times the average, from a year of TMS logs.

- Arrivals at peak: 2,600 / 86,400 × 3 = 0.09 a second.
- In progress on average at peak: **3.5 runs** (Little's law).
- We allow 10 at once. At this small scale random bunching is large compared with the average, so we take nearly three times.
  All ten fit in one process, because they mostly wait for the network. We run two processes, for restarts.

## Provider limits

At peak the investigator uses 3.4% of its tightest limit (output tokens) and the reader 0.5%. Not a constraint. A replay of a
whole day's backlog is limited to 10 runs at once, so it is not one either.

## What the estimate depends on

Each input 50% higher, one at a time:

| Input | Monthly cost |
|---|---|
| Runs per day | +50% |
| Output tokens per step | +32% |
| Tool result size | +12% |
| System prompt | +3% |
| Task size | +3% |

Steps matter most and are the least certain, so here is the investigator's step count on its own:

| Average steps | Total per month |
|---|---|
| 5 | $5,530 |
| **7 (measured on 100 cases)** | **$7,780** |
| 9 | $10,108 |
| 12 (the limit) | $13,746 |

**The budget breaks at 9 steps.** So average steps per run is on the dashboard with an alert at 8. The likely cause would be a new
tool that returns too little, forcing repeat calls.

## If traffic triples

7,800 exceptions a day would cost about $23,300 a month and use about 10% of the provider limit. Nothing in the design changes
except the concurrency setting. The review desk breaks first: 15% of exceptions still need full handling by people, and that grows
with traffic.
