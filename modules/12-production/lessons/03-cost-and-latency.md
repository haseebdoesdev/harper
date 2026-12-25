# Cost and latency

Your agent works and people like it. Then the invoice arrives, or somebody says it is slow. Both problems have the
same root: tokens and model calls. So they often have the same cures.

Two rules before any technique. **Measure first**: guesses about where the money goes are usually wrong. And **keep
the evals running**, because almost every saving can also cost quality.

## Where the money goes

Each model call has three prices: input tokens, cached input tokens and output tokens. For Claude Opus 5.6 that is
$4, $0.20 and $20 per million (December 2026). Output is five times as expensive as input. Yet in agents, input
usually dominates.

The reason is the loop. The model remembers nothing between calls, so every step sends the whole history again.
Take an agent with 6,000 tokens of instructions and tools, whose history grows by 1,500 tokens per step, over 10
steps:

```python
from aiprep.cost import PRICES

PREFIX, GROWTH, OUTPUT, STEPS = 6_000, 1_500, 300, 10
CACHE_WRITE = 1.25  # Anthropic's price for writing a 5-minute cache entry, relative to input
price = PRICES["claude-opus-5-6"]


def run_cost(cached: bool) -> float:
    total = 0.0
    for step in range(STEPS):
        prompt = PREFIX + GROWTH * step
        # Each step sends everything the step before it sent, plus what is new.
        old = PREFIX + GROWTH * (step - 1) if step else 0
        if cached:
            total += old * price.cached_input + (prompt - old) * price.input * CACHE_WRITE
        else:
            total += prompt * price.input
        total += OUTPUT * price.output
    return total / 1_000_000


sent = sum(PREFIX + GROWTH * s for s in range(STEPS))
print(f"input tokens sent over the run: {sent:,}")
print(f"no cache:   ${run_cost(False):.3f}")
print(f"with cache: ${run_cost(True):.3f}  ({1 - run_cost(True) / run_cost(False):.0%} less)")
print(f"output:     ${STEPS * OUTPUT * price.output / 1e6:.3f} of either")
```

```text
input tokens sent over the run: 127,500
no cache:   $0.570
with cache: $0.179  (69% less)
output:     $0.060 of either
```

The final prompt has 19,500 tokens, but we sent 127,500. Input grows with the **square** of the number of steps.
Double the steps to 20, and it is 405,000 tokens: more than three times as much.

So look at cost per **task**, not per call. If one task needs three attempts, add up all three. A cheaper model
that takes twice as many steps may not be cheaper.

## Where the time goes

A useful approximation:

```text
task time = model calls × time to first token
          + output tokens ÷ tokens per second
          + tool time
```

An example with invented but typical numbers: 6 calls × 1.2 s, plus 1,800 tokens at 60 per second, plus 4 s of
tools. That is 7.2 + 30 + 4 = 41 seconds. Nearly three quarters is **writing**. A faster database will not help
here. Less output will.

Input length has a much smaller effect on time than output length, until prompts become very long. For money it is
the other way round. Remember that when you choose a technique.

## The cheapest techniques: do less

Before you add any infrastructure:

- **Fewer steps.** One tool that returns the order with its customer and its shipment replaces three calls. See
  [Module 03](../../03-tools-and-agent-loop/README.md).
- **Smaller tool results.** Return ten rows, not a thousand. Everything a tool returns is sent again on every later
  step.
- **Less output.** Ask for the format you need: "Answer in at most three sentences." Structured output leaves out
  the small talk.
- **Parallel work.** Let the model request several tools at once, and run them at the same time. The time is then
  that of the slowest, not the sum.
- **Lower reasoning effort** where the task is simple, if the model has such a setting. Check with evals.
- **No model at all.** If a rule or an SQL query answers the question, use that.

These also make the agent better, since a shorter context has less in it to distract the model.

## Prompt caching

**Prompt caching** is a feature of the provider. When a new prompt begins with exactly the same tokens as a recent
 one, the provider reuses the work already done for that part. You pay a small fraction for the reused part, and
 the answer starts sooner. The output does not change: only the repeated reading is skipped.

This is why the example above became 69% cheaper. In an agent, each prompt is the previous one plus something at
the end, which is ideal.

The details differ (both checked December 2026):

| | Anthropic | OpenAI |
|---|---|---|
| Switch it on | `cache_control` in the request | automatic |
| Minimum prompt | 512 tokens on the newest models | 1,024 tokens on GPT-5.6 and later |
| Writing | 1.25 × input price (5 min) or 2 × (1 hour) | 1.25 × (30 min) or 2.5 × (12 hours) |
| Reading | 0.05 × on Opus 5.6 | 0.1 × |

There is one more benefit. On Anthropic's API, cached tokens do not count towards the limit on input tokens per
minute for most models. So caching also raises the traffic you can handle.

### Keep the prefix stable

Caching compares from the beginning. **The first different token ends the match**, and everything after it is paid
in full. Hence one rule: stable things first, changing things last.

```text
tools → system prompt → documents → conversation → today's date and the question
└────────── the same for everyone ─────────┘        └──── changes every time ────┘
```

Things that quietly break it:

- "Current time: 14:32:07" at the top of the system prompt. This is the classic one. Every request is new.
- Tools in a random order, for example from a Python `set`.
- JSON written with a different key order each time. Use `sort_keys=True`.
- Editing old messages, for example to shorten them. Do it rarely and in large blocks, because each edit costs a
  full rewrite.

Do not assume that it works. Look at `usage.cached_input_tokens` in the response. If it is zero on the second step
of a run, something in your prefix is changing.

## Response caching

**Response caching** is your own. You store a finished answer and return it when the same request comes again. No
 model call, no cost, a few milliseconds. The lab builds one.

The danger is answering the wrong question. So the cache key has to contain everything that can influence the
answer: messages, system prompt, tool definitions, schema, model. And the **tenant**. If you leave that out, the
cache is a very efficient way to show one customer's data to another.

Do not store:

- answers that depend on live data, unless being out of date for the length of the TTL is acceptable
- tool calls: a replayed "refund this order" is a second refund
- incomplete answers and refusals

It suits public FAQs, classification of repeated inputs, and evals that you run again and again. In open
conversation, two people rarely type exactly the same words, so measure the hit rate before you rely on it.

### Semantic caching, with care

"How do I reset my password?" and "I forgot my password" deserve the same answer. A **semantic cache** compares
embeddings ([Module 04](../../04-rag-and-vector-search/README.md)) and returns a stored answer when a question is
*similar enough*. Look at some similarities, here from the course's simple offline embedder:

```python
from aiprep import HashEmbedder

pairs = [
    ("Cancel order A-17", "Cancel order A-18"),
    ("Is the warranty transferable?", "Is the warranty not transferable?"),
    ("How do I reset my password?", "I forgot my login, what now?"),
]
for a, b in pairs:
    va, vb = HashEmbedder().embed([a, b])
    print(f"{va @ vb:.2f}  {a!r} / {b!r}")
```

```text
0.78  'Cancel order A-17' / 'Cancel order A-18'
0.89  'Is the warranty transferable?' / 'Is the warranty not transferable?'
0.30  'How do I reset my password?' / 'I forgot my login, what now?'
```

The two pairs with *different* answers score high, and the pair with the *same* answer scores low. A real embedding
model does much better on the third pair, but numbers, names and negations stay difficult: similar text is not the
same as same answer. If you use one, restrict it to a narrow set of public questions, choose the threshold from
labelled pairs, and leave out anything that contains an id.

## Routing

Not every request needs your strongest model. **Routing** sends easy ones to a smaller, cheaper one. There are
several ways:

- **By feature.** Classification uses the small model, contract review the large one. No cleverness, and usually
  the best start.
- **By classifier.** A small model or a rule judges the difficulty first.
- **By cascade.** The small model tries, a check decides whether the result is good enough, and if not the large
  one takes over.

The sums for a cascade, with 3,000 tokens in and 400 out:

```python
from aiprep.cost import Price

# Opus 5.6 and Haiku 5.5: input, output, cached input (not used here)
big, small = Price(4.00, 20.00, 0.20), Price(0.10, 0.50, 0.01)  # per million tokens


def call_cost(price: Price, tokens_in: int = 3_000, tokens_out: int = 400) -> float:
    return (tokens_in * price.input + tokens_out * price.output) / 1_000_000


def cascade(answered_by_small: float) -> float:
    """Everybody tries the small model; the rest pay for the big one as well."""
    return call_cost(small) + (1 - answered_by_small) * call_cost(big)


print(f"big model only: ${call_cost(big) * 1000:.2f} per 1,000 requests")
for share in (0.3, 0.7, 0.9):
    print(f"small handles {share:.0%}: ${cascade(share) * 1000:.2f}")
```

```text
big model only: $20.00 per 1,000 requests
small handles 30%: $14.50
small handles 70%: $6.50
small handles 90%: $2.50
```

Impressive, but it all depends on the check. For extraction, code can verify the result: does the total add up? For
open text the check is hard, and a model that says "I am sure" is no evidence. An escalated request also takes
longer, since it waited for two models. Measure the quality of the *routed* system, not of each model alone.

Do not switch models within a conversation without a reason. Prompt caches belong to one model, so the switch makes
you pay for the whole history again.

## Batching

Some work has no user waiting: labelling a million tickets, nightly summaries, evals. Providers sell this capacity
at a discount. Anthropic's Message Batches cost 50% less, for input and output alike. A batch holds up to 100,000
requests or 256 MB. Most finish within an hour, and the limit is 24 hours. Results stay available for 29 days. The
discount can be combined with prompt caching.

The shape of the code (a fragment, it needs an API key):

```python
batch = client.messages.batches.create(
    requests=[
        {
            "custom_id": ticket.id,
            "params": {
                "model": "claude-opus-5-6",
                "max_tokens": 1024,
                "messages": [{"role": "user", "content": f"Classify this ticket:\n{ticket.text}"}],
            },
        }
        for ticket in tickets
    ]
)
# Later, when client.messages.batches.retrieve(batch.id).processing_status == "ended":
for result in client.messages.batches.results(batch.id):
    save(result.custom_id, result.result)
```

Results come back **in any order**, so match them by `custom_id`, never by position. Individual requests can fail
while the others succeed, so check each `result.type`.

A multi-step agent does not fit into one batch, because step two needs the result of step one. You can run it in
rounds, all first steps and then all second steps, if you have the patience.

## Latency has a tail

Averages hide the problem. Say so in **percentiles**: p50 is the middle request, and p99 is the one that 99% are
faster than. An agent that makes twenty calls meets the slow 1% in about one run in five (1 − 0.99²⁰ = 18%). The
tail of one call becomes the normal experience of a run.

A **hedged request** attacks the tail. If there is no answer after the time that 95% of calls need, send the same
request again and take whichever finishes first:

```python
import random

rng = random.Random(1)


def latency() -> float:
    """Usually about 2 s, but one call in twenty hits a slow replica."""
    return rng.uniform(1.5, 2.5) + (rng.uniform(8, 15) if rng.random() < 0.05 else 0)


def percentile(xs: list[float], p: float) -> float:
    return sorted(xs)[int(len(xs) * p)]


N, HEDGE_AFTER = 50_000, 2.6
plain = [latency() for _ in range(N)]
hedged, extra = [], 0
for _ in range(N):
    first = latency()
    if first > HEDGE_AFTER:
        extra += 1
        first = min(first, HEDGE_AFTER + latency())
    hedged.append(first)
for name, xs in (("plain", plain), ("hedged", hedged)):
    print(
        f"{name:7} p50 {percentile(xs, 0.5):4.1f}s  p95 {percentile(xs, 0.95):4.1f}s  p99 {percentile(xs, 0.99):4.1f}s"
    )
print(f"extra calls: {extra / N:.1%}")
```

```text
plain   p50  2.0s  p95  2.5s  p99 15.5s
hedged  p50  2.0s  p95  2.5s  p99  4.9s
extra calls: 4.9%
```

The p99 falls to a third for 5% more calls. This assumes that slowness is random. If the whole provider is
overloaded, hedging adds load exactly when it hurts. Hedge only calls without side effects, only once each, and
only below a cap.

Finally, **perceived** speed counts too. Forty seconds with visible progress feel shorter than twenty in front of a
spinner. Stream, as in [lesson 1](01-serving-agents.md).

## Set a limit

A bug, a loop or an attacker can spend a month's budget in a night. Limits belong in code, not in a dashboard that
somebody looks at on Monday:

- steps and tokens per run
- money per tenant per day
- a spending cap in your provider's console, as the last line of defence

Watch out when checking the balance. You know the cost of a call only afterwards. If twenty calls start together,
all of them see the same healthy balance. So **reserve** the worst case first (`max_tokens` at the output price),
and correct it afterwards. You build this in the lab.

## What to do first

1. Record tokens, cached tokens, cost and duration for every call, with tenant and feature.
2. Look at the ten most expensive runs. There is often a bug: a loop, or a tool that returns a megabyte.
3. Turn on prompt caching and check that it hits.
4. Reduce steps, tool results and output.
5. Move work that can wait to batches.
6. Only then route between models, with evals.

## What goes wrong

- **`max_tokens` set too low to save money.** The answer is cut off, and you retry and pay twice. You pay for what
  is written, not for the limit.
- **Optimising the price per token.** The price per solved task is what counts.
- **A cache that hides a broken change.** You deploy a new prompt, and old answers keep coming. Put the prompt
  version in the key.
- **An average that looks fine.** One customer uses 60% of the budget, and only a breakdown by tenant shows it.

## When not to bother

At a hundred requests a day, an engineer's afternoon costs more than a year of savings. Turn on prompt caching, set
the limits, and work on quality. Prices also tend to fall while your system waits to be optimised, so avoid
complexity that only pays off at today's prices.

## Check yourself

1. An agent goes from 10 to 20 steps. Why does the cost more than double?
2. Your system prompt starts with the current time. What does it cost you?
3. What must a response cache key contain, apart from the text of the question?
4. A task takes 40 seconds, of which 30 are output. Which will help more: a shorter prompt or a shorter answer?
5. When is a semantic cache dangerous?

<details><summary>Answers</summary>

1. Every step sends the whole history again, so the total input grows with the square of the number of steps.
2. The prefix differs from the first line on, so nothing after it is ever read from the cache. You pay the full
   price, plus the surcharge for writing if you asked for caching.
3. The tenant, and everything else that can change the answer: earlier messages, system prompt, tools, schema,
   model, limits.
4. A shorter answer. Writing takes most of the time here.
5. When texts that look alike need different answers: other ids, amounts, dates or negations. Also when answers are
   personal.

</details>

**Next:** build [lab 2](../labs/lab02_llm_gateway/README.md), or read on: [Queues and durable
 jobs](04-queues-and-durable-jobs.md)

## Further reading

- [OpenAI: prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching)
- [Claude API: batch processing](https://platform.claude.com/docs/en/build-with-claude/batch-processing)
- [The Tail at Scale](https://research.google/pubs/the-tail-at-scale/) by Jeffrey Dean and Luiz André Barroso, on
  why slow outliers dominate large systems and what to do about it
