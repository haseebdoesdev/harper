# LLMOps: changing a system that is running

On Friday someone improves one sentence in the system prompt: "Be concise." The tests pass, because the code is the
same. On Monday support reports that the agent no longer asks for the order number and guesses instead. Nobody
knows what changed, since the prompt was edited in a web form.

**LLMOps** is the practice of running such systems: releasing, observing, and going back. Much of it is ordinary
 software operation. This lesson covers what is different when a sentence can break the product, and when a failure
 looks like a polite, fluent, wrong answer.

## A release is more than code

These all change behaviour:

- the code
- the model and its settings
- the prompts
- tool names, descriptions and schemas
- the documents in the search index
- limits, such as the maximum number of steps

If you version only the code, you cannot answer "what was running on Monday?" So put everything into one
**release** and give it an identity:

```python
import hashlib
import json
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Release:
    """Everything that changes behaviour, versioned as one thing."""

    code: str  # git commit of the image
    model: str
    prompt: str
    tools: tuple[str, ...]
    max_steps: int = 8
    index: str = "docs-2026-12-20"

    @property
    def id(self) -> str:
        body = json.dumps(asdict(self), sort_keys=True).encode()
        return hashlib.sha256(body).hexdigest()[:10]


stable = Release("4be1c0d", "claude-opus-5-6", "You are a support assistant.", ("order_status",))
edited = Release("4be1c0d", "claude-opus-5-6", "You are a support agent.", ("order_status",))
print("stable:", stable.id)
print("one word of the prompt changed:", edited.id)
```

```text
stable: 2af2fa8a33
one word of the prompt changed: 32c35c5006
```

The id comes from the content, so nobody can forget to increase it. Write it into **every** log line and trace.
Later you can compare quality, cost and errors by release, and that is the basis for everything that follows.

Where do prompts live? In the repository, beside the code: with review, history and tests. A prompt tool with a web
form is attractive when subject experts write the prompts. If you use one, it must provide the same: versions, a
check before publication, and a way back. "Anyone can edit production at any time" is not a feature.

## Before the release: evals as a gate

CI runs unit tests on every change, with a scripted model, in seconds and free of charge. They check your code.
They say nothing about whether the answers are good.

For that you have [evals](../../10-evals-and-observability/README.md): a set of realistic cases with graders. Run
them for **every** change to the list above, including "only one word". A useful gate has three parts:

1. **Must pass:** safety cases and earlier incidents. One failure blocks.
2. **Must not get worse:** overall quality, compared with the running version and with a margin for noise.
3. **Must be affordable:** cost and duration per task within limits.

Models vary, so run each case several times. A result that moves from 91% to 90% on 100 cases means nothing.

Evals contain only what you thought of. Real users will do something else. That is why the release does not end
here.

## Shadow mode

With **shadow** traffic, the new version receives a copy of real requests. Users see only the old version's answer.
You compare the two in peace, at no risk to users.

It has limits. You pay for both. And the shadow must not **act**: if its tools send e-mails or refunds, customers
get two. Replace writing tools with stand-ins that only record what would have happened. From that point on, the
shadow's conversation no longer follows reality, so shadow mode works best for the first steps of a run and for
agents that only read.

## Canary

In a **canary** release, a small share of the users gets the new version for real. If it goes well, the share
grows: 1%, 5%, 25%, 100%. If not, only a few were affected.

Assign users, not requests. Otherwise a person gets one version in the morning and another in the afternoon, in the
middle of a conversation. A hash provides a fixed assignment without a database:

```python
import hashlib
from collections import Counter


def variant(user_id: str, experiment: str, canary_percent: int) -> str:
    """The same user always gets the same answer; each experiment splits users differently."""
    digest = hashlib.sha256(f"{experiment}:{user_id}".encode()).digest()
    bucket = int.from_bytes(digest[:8], "big") % 100
    return "canary" if bucket < canary_percent else "stable"


users = [f"user-{i}" for i in range(10_000)]
at_5 = {u for u in users if variant(u, "support-v13", 5) == "canary"}
at_25 = {u for u in users if variant(u, "support-v13", 25) == "canary"}
print(Counter(variant(u, "support-v13", 5) for u in users))
print("everyone at 5% is still in at 25%:", at_5 <= at_25)
```

```text
Counter({'stable': 9488, 'canary': 512})
everyone at 5% is still in at 25%: True
```

The name of the experiment goes into the hash. Without it, the same unlucky 5% would be the test group for every
release.

Two rules from Google's handbook on canaries apply here too. Compare the canary with the stable version **at the
same time**, not with last week, because weekdays differ. And look at the two groups **separately**: if 5% of the
traffic has an error rate of 20%, the total shows only one more percent, which nobody notices.

### Is it really worse?

After 100 conversations, the canary resolves 88% and the stable version 92%. Roll back? That could be chance. A
**confidence interval** states the range in which the true difference probably lies:

```python
import math


def drop_interval(
    stable_ok: int, stable_n: int, canary_ok: int, canary_n: int
) -> tuple[float, float]:
    """95% confidence interval for how much the success rate changed (canary - stable)."""
    p, q = stable_ok / stable_n, canary_ok / canary_n
    margin = 1.96 * math.sqrt(p * (1 - p) / stable_n + q * (1 - q) / canary_n)
    return q - p - margin, q - p + margin


def decide(low: float, high: float, tolerance: float = 0.02) -> str:
    if low > -tolerance:
        return "promote"  # even the pessimistic end is acceptable
    if high < 0:
        return "roll back"  # even the optimistic end is worse
    return "keep collecting"


for canary_ok, canary_n in [(88, 100), (880, 1_000), (4_580, 5_000), (4_350, 5_000)]:
    low, high = drop_interval(18_400, 20_000, canary_ok, canary_n)
    print(f"{canary_ok}/{canary_n}: change {low:+.1%} to {high:+.1%} -> {decide(low, high)}")
```

```text
88/100: change -10.4% to +2.4% -> keep collecting
880/1000: change -6.0% to -2.0% -> roll back
4580/5000: change -1.3% to +0.5% -> promote
4350/5000: change -6.0% to -4.0% -> roll back
```

The first two lines have the same rate of 88%. With 100 cases you know nothing yet, with 1,000 you do. This has a
practical consequence: **small canaries find large faults only.** 1% of 2,000 conversations a day is 20 a day. You
will notice a crash, but not a loss of three points. With little traffic, use a larger share for longer, or rely
more on evals.

A caution: if you check every hour and stop at the first good result, you will be fooled by chance more often than
5% of the time. Fix the number of cases in advance. For *rolling back*, stopping early is fine, since that mistake
is cheap.

## Which numbers?

Errors and latency are not enough. An agent that invents an answer returns status 200, fast. You need several
layers:

| Layer | Examples | How soon |
|---|---|---|
| System | errors, latency, 429s, share of traffic on the fallback | minutes |
| Behaviour | steps per run, tool errors, refusals, step limit reached, answer length | minutes |
| Cost | tokens and dollars per task, cache hits | minutes |
| Quality | a judge model on a sample, thumbs up and down | hours |
| Result | problem solved, contacted support again, refunds | days |

**Behaviour** is the underrated layer. It costs nothing, needs no judge, and moves early. If the average number of
 steps goes from 3.1 to 4.6 after a release, something has changed, even if no error appears. Compare these numbers
 by release.

Thumbs up and down are rare, and angry people click more often. Use them to find cases, not as a measure of
quality. Every bad conversation you find becomes a new eval case. That loop from production back to the tests is
what makes a system better over the months.

## Rolling back

The first response to a bad release is to go back, not to understand. Understanding can wait until nobody is
suffering. So the way back must be **fast** (minutes), **practised**, and **complete**: model, prompt, tools and
code together. An old prompt with new tools is a combination nobody has tested.

What makes rollback hard is state:

- **Conversations** begun with the new version hold calls to tools that the old one does not have.
- **Jobs** half done with new step names ([lesson 4](04-queues-and-durable-jobs.md)).
- **Database changes** that the old code does not understand. Add first, remove a release later.
- **Response caches** with answers from the bad version. If the release id is part of the key, this solves itself.

Beside rollback, have a **kill switch**: a setting that turns off one dangerous ability, such as the refund tool,
without a deploy. Decide in advance who may use it, at three in the morning, without asking.

## The model changes too

**You upgrade.** A new model is better on average and different in detail. Prompts written to make up for an old
 weakness can do harm. Treat it as a full release: evals, canary, the old version kept ready.

**Your model is retired.** Providers switch old models off. For public models, Anthropic promises at least 60 days'
 notice, and requests to retired models then fail (checked December 2026). Cloud platforms have their own
 schedules. Put the dates in the team calendar. With good evals a change takes days. Without them it takes weeks of
 arguments.

**An alias moves.** Some providers offer names that always point to the newest version. Then your system can change
 without a release of yours. In production use a fixed version if there is one.

**The world changes.** Users ask new things, documents become outdated, a tool's API changes its format. Nothing
 was released, and quality still falls. This is **drift**. Run the evals on a schedule too, and regularly read a
 sample of real conversations. An hour a week of reading teaches you more than most dashboards.

## When something happens

1. **Limit the damage:** roll back, use the kill switch, or lower the canary to zero.
2. **Find those affected:** by release id, in the logs. Did the agent *do* anything that must be undone?
3. **Preserve the evidence:** traces of the bad runs, before retention deletes them.
4. **Explain it:** which change, and why did no check notice?
5. **Add a case:** to the evals that must pass, so that this fault cannot return unseen.

Write it down without blame. "The prompt was changed without evals because the evals take 40 minutes" leads to a
repair. "Sam was careless" does not.

## A plan for a small team

You do not need a platform to begin:

- Prompts in Git, a release id in every log line
- 50 eval cases that run on every change of prompt, model or tool
- A canary at 10% through the hash above, with a switch back to zero
- One dashboard: errors, latency, steps, cost and refusals, by release
- One hour a week for reading conversations

Add tools when this hurts, not before. [Module 14](../../14-ai-architecture/README.md) covers what changes when
many teams share one platform.

## What goes wrong

- **Three changes in one release.** New model, new prompt, new tool. Quality falls, and nobody knows why. Change
  one thing at a time.
- **The canary gets the easy traffic.** Only internal users, only English. The result says nothing about the rest.
- **Alerts on everything.** After two weeks nobody reads them. Alert on what a person must act on now, and put the
  rest on the dashboard.
- **A judge model that changes at the same time** as the system it judges. Keep the judge fixed during a
  comparison.

## When less is enough

An internal tool with ten users does not need a canary: they will tell you. Keep versioned prompts, a few evals and
a way back. The effort should match the damage a bad answer can do. An agent that suggests meeting titles needs
less than one that moves money.

## Check yourself

1. Name four things besides code that belong in a release.
2. Why does the experiment's name go into the hash?
3. The canary has 45 successes in 50 cases (90%), and stable has 92%. What do you do?
4. Errors and latency are unchanged after a release, but the average number of steps rose by half. Is that a
   problem?
5. Why can you not simply run an agent with a refund tool in shadow mode?

<details><summary>Answers</summary>

1. Model and settings, prompts, tool definitions, the search index, limits.
2. So that each experiment draws its own group. Otherwise the same users would always get the untested version, and
   effects of earlier experiments would mix in.
3. Collect more. With 50 cases the uncertainty is far larger than two points.
4. Probably. Each run costs more and takes longer, and the agent may be struggling with a tool or a prompt. Look at
   the traces.
5. The shadow would really pay out refunds. Replace the writing tools with stand-ins that only record the call.

</details>

**Next:** the [quiz](../quiz.md), then [Module 13: Open models and
 multimodal](../../13-open-models-and-multimodal/README.md)

## Further reading

- [Google SRE Workbook: Canarying Releases](https://sre.google/workbook/canarying-releases/)
- [Anthropic: model deprecations](https://platform.claude.com/docs/en/about-claude/model-deprecations)
