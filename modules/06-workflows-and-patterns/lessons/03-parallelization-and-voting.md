# Lesson 3: Parallelization and voting

## The problem

You summarise a 40-section report by summarising each section and then combining the results. At four seconds a
call, one after another, that is almost three minutes. Your program spends nearly all of it waiting for a server
that could have worked on all 40 sections at once.

There is a second, less obvious reason to make several calls. You ask a model whether a contract clause is risky.
It says no. Ask again, and it says yes. One answer hides how unsure the model is. Several reveal it.

These are the two forms of **parallelization**:

- **Sectioning:** *different* tasks at the same time. The aim is speed, and focus.
- **Voting:** the *same* task several times. The aim is reliability.

## Running calls at the same time

A model call is mostly waiting, so `asyncio` suits it. `aiprep`'s `acomplete` is the async version of `complete`,
and `asyncio.gather` starts several and collects the results **in the order you listed them**, whichever finishes
first.

```python
import asyncio
import time

from aiprep import FakeLLM


def slow_model(messages):
    time.sleep(0.2)  # a real call takes seconds
    return f"summary of {messages[0].content}"


async def map_reduce(llm, sections):
    partial = await asyncio.gather(*(llm.acomplete(s) for s in sections))
    return await llm.acomplete(" + ".join(r.text for r in partial))


llm = FakeLLM(slow_model)
start = time.perf_counter()
result = asyncio.run(map_reduce(llm, ["intro", "methods", "results", "discussion"]))
print(f"{len(llm.requests)} calls in {time.perf_counter() - start:.1f}s")
print(result.text)
```

```text
5 calls in 0.4s
summary of summary of intro + summary of methods + summary of results + summary of discussion
```

Five calls of 0.2 seconds took 0.4, not 1.0: one round for the four sections and one to combine them. The tokens
are the same either way. **Parallelism buys time, not money.**

### Three things you need in real code

**A limit.** Providers cap requests and tokens per minute. Forty calls at once may be fine and four thousand are
not. A semaphore allows a fixed number inside at a time:

```python
import asyncio


async def limited_gather(coroutines, limit):
    slots = asyncio.Semaphore(limit)

    async def run(coroutine):
        async with slots:
            return await coroutine

    return await asyncio.gather(*(run(c) for c in coroutines))
```

**Handling partial failure.** By default, the first exception inside `gather` is raised to you, and the other
results are lost to you, although you still pay for them. Decide what you want. With `return_exceptions=True` you
get exceptions in the results list and can retry or report the failed items. Never drop them silently. "Summary of
the 38 sections that worked" must say so.

**Attention to the slowest.** The total time is that of the *slowest* call, not the average. If one call in twenty
takes ten times as long, a batch of 40 will contain at least one such call about 87% of the time (1 − 0.95⁴⁰). Set a
timeout for each call.

## Sectioning

### Map-reduce

The report example is *map-reduce*: apply the same operation to each part (map), then combine (reduce). It suits
inputs that divide naturally, such as files, sections, tickets or search results. Two design points:

- **Each worker sees only its part.** Section 12 says "as shown above, the effect disappears", and the worker has no
  "above". Give every worker a little shared context, such as the title, the outline and the overall question.
- **Combining is the hard step.** Forty summaries may contradict or repeat each other. Ask workers for structured
  findings with a source, instead of prose, so the final step can compare them. If they do not fit in one prompt,
  combine in groups and then combine the groups.

### Different questions about the same input

You can also give several workers the *same* input and a different concern each. For a code review: one looks for
security problems, one for performance, one for missing tests. Each gets a short prompt and full attention, which
often finds more than a single prompt with a list of twelve things to check.

The guardrail pattern is the most common example in production: one call answers the user, while another checks
whether the request is allowed. They run together, so safety adds almost no waiting. If the check fails, discard the
answer. Do not let the answering call run *tools* before the check has passed, because an action cannot be discarded.
[Module 11](../../11-safety-and-security/README.md) builds this.

With prompt caching there is a detail to know. Parallel calls that share a long prefix all start before any of them
has finished writing the cache, so each may pay the full price. If the shared part is large, send one call first and
start the others when it begins responding.

## Voting

Run the same prompt several times and combine the answers. *Self-consistency* is the best-known version: sample
several chains of reasoning, and take the most common final answer. The original paper reported gains over ordinary
chain-of-thought prompting, among them +17.9% on the GSM8K maths benchmark.

### The arithmetic

Suppose each vote is right with probability *p* and votes are independent. How often is the majority right?

```python
from math import comb


def majority(p: float, n: int) -> float:
    """Chance that more than half of n independent votes are right."""
    return sum(comb(n, k) * p**k * (1 - p) ** (n - k) for k in range(n // 2 + 1, n + 1))


for p in (0.45, 0.70, 0.90):
    print(p, [round(majority(p, n), 3) for n in (1, 3, 5, 9)])
```

```text
0.45 [0.45, 0.425, 0.407, 0.379]
0.7 [0.7, 0.784, 0.837, 0.901]
0.9 [0.9, 0.972, 0.991, 0.999]
```

Read the first row carefully. If the model is wrong more often than right, **voting makes it worse**. Voting amplifies
whatever tendency exists. It cannot add knowledge that is not there.

The other rows are optimistic, because votes from the same model are *not* independent. If the prompt is misleading,
all nine votes are misled in the same way. The formula is the ceiling. To get closer to it, make the voters differ:
reword the question, change the order of the options, or use different models. And measure: run 100 labelled examples
with one vote and with five, and see whether the gain is worth five times the price.

Some recent models do not accept a temperature setting. Repeated calls still vary, but often less than you expect. If
all votes always agree, you are paying several times for one answer.

### Choosing the rule

Majority is only one option, and the right one depends on which mistake is worse.

| Rule | Use when | Example |
|---|---|---|
| Majority | Both errors cost about the same | Categorising feedback |
| Any vote triggers | Missing something is worse | Flagging unsafe content, finding vulnerabilities |
| All must agree | Acting wrongly is worse | Automatically deleting an account |
| No clear winner → person | You can afford some manual work | Contract review |

With "any" and p = 0.7 for spotting a real problem, three checks catch 1 − 0.3³ = 97% of them. False alarms rise in the
same way: if each check raises one 10% of the time, three do so 27% of the time.

**Agreement as a signal** is often the most useful product of voting. Five votes to nothing and three to two both give an
answer, but only the first should be acted on without a person. This tends to be more informative than asking the model
how confident it is.

### What cannot be voted on

Votes need answers that can be compared: a label, a number, yes or no. Five essays have no majority. For free text you can
generate several and have a judge pick the best ("best of n"), which is a small version of Lesson 5.

Judges have habits of their own. The paper that popularised LLM judges found position bias (favouring an answer because of
where it appears), verbosity bias (favouring longer answers) and self-enhancement bias (favouring its own style). When
comparing two answers, ask twice with the order swapped, and count it as a tie if the verdict changes.

## What goes wrong

- **Parallel tasks that depend on each other.** Two workers each write half of a module and choose different names for the
  same function. If B needs A's result, they are not parallel. Lessons 4 and 6 deal with dependencies.
- **Blocking code in async functions.** A normal `time.sleep` or a synchronous HTTP call inside `async def` stops *every*
  task. Wrap it with `asyncio.to_thread`, as `acomplete` does.
- **Parallel writes.** Reading at the same time is safe. Two workers editing one file or row is a race. Let workers
  return results, and let one place write them.
- **Voting on a bug.** If accuracy is 60% because the prompt is unclear, five votes are an expensive way to avoid fixing
  the prompt.

## When not to use it

Skip sectioning when the input fits in one prompt and the model handles it well, since a single call sees the connections
between parts. If nobody is waiting for the result, do not parallelise yourself. Use your provider's batch API, which is
slower and typically half the price ([module 12](../../12-production/README.md)). Skip voting when a real check exists.
Running the test suite once is better than asking five models whether the code looks right.

## Check yourself

1. Eight calls of 5 seconds run in parallel, and one takes 30. How long does the batch take? What do you add?
2. A classifier is right 48% of the time on hard cases. Will nine votes help?
3. You check user posts for threats of violence with three parallel calls. Which rule do you use, and what gets worse?
4. Why might five votes from one model improve results much less than the formula says?

<details>
<summary>Answers</summary>

1. 30 seconds. Add a timeout per call, with a retry or an explicit "missing" result.
2. For a two-way choice, no: below 50%, more votes make the majority *less* often right. (With many categories, 48% can
   still be the most common answer, so voting for the most frequent one may help. Test it.)
3. Any vote triggers a review, because a missed threat is the worse error. False alarms increase, so the outcome should be a
   person looking, not an automatic ban.
4. The votes share the model, the prompt and therefore the mistakes. The formula assumes independence.

</details>

Next: [Lesson 4: Orchestrator-workers](04-orchestrator-workers.md)

## Further reading

- [Self-Consistency Improves Chain of Thought Reasoning](https://arxiv.org/abs/2203.11171) (Wang et al.)
- [Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena](https://arxiv.org/abs/2306.05685) (Zheng et al.), on the biases of
  judges
- [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents): parallelization
