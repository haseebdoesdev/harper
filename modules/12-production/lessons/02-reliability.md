# Reliability

Your agent depends on at least one service you do not control: the model provider. It will be slow, it will refuse
you when you send too much, and sometimes it will be down. Your tools add more such services. This lesson covers
the standard defences (timeouts, retries, idempotency and circuit breakers) and what changes when the caller is an
agent.

A small sum shows why it matters. Suppose each call succeeds 99.5% of the time, and a run makes 20 calls to models
and tools. The chance that all of them succeed is 0.995 to the power 20, about 90%. One run in ten fails, although
every part looks excellent on its own dashboard. Long chains need recovery in the middle, not only good parts.

## Know your failures

Everything starts with one question: **would the same request work if I sent it again?**

| Failure | Typical status | Try again? |
|---|---|---|
| Rate limit | 429 | Yes, after the time in `Retry-After` |
| Provider overloaded | 529, 503 | Yes, with growing pauses |
| Server error | 500, 502, 504 | Yes |
| Connection lost, timeout | none | Yes, **if repeating is safe** |
| Malformed request | 400 | No. It is a bug |
| Bad key, no permission | 401, 403 | No. Alert someone |
| Refusal, or output cut off | 200 | Not the same request. Change something |

Failures that pass by themselves are called **transient**. The last row deserves attention. Model APIs report some
failures as success: status 200 with a stop reason of `refusal` or `max_tokens`. No retry library sees those. Your
code has to check the stop reason ([Module 01](../../01-llm-fundamentals/README.md)).

Even 429 is not always transient. Anthropic's API returns a 429 when an organisation reaches its monthly spending
cap. According to its documentation (checked December 2026), that response has no `retry-after` header and carries
the error code `enforced_spend_limit_reached`. Waiting thirty seconds will not help.

## Timeouts

A call without a timeout can wait for ever, holding a slot, a connection and a user. So everything that crosses a
network gets a timeout. The question is which value.

Amazon's engineers describe a sound method: decide how many false timeouts you accept, and read the value from your
measured latencies. If you accept that 0.1% of healthy calls are cut off, set the timeout at the 99.9th percentile,
the duration that 99.9% of calls stay under.

Model calls vary far more than database calls. An answer of 100 tokens and one of 8,000 differ by a minute or more.
That makes one timeout for the whole call a poor tool: too short for long answers, too long to notice a dead
connection. Stream instead, and use two limits:

- **Time to first token:** is the provider answering at all?
- **Time between chunks:** is it still alive?

Above these sits the **deadline** of the run from [lesson 1](01-serving-agents.md). Every inner timeout should be
the smaller of its own limit and the time that remains. A 60-second model call makes no sense when the user will be
cut off in 5.

Check your SDK's defaults. The Anthropic Python SDK waits up to 10 minutes per attempt and retries twice, so one
line of code can take half an hour. That suits a batch script. It does not suit a chat window.

## Retries

A retry is the cheapest repair there is, and also a way to turn a small problem into a large one. Three rules keep
it under control.

**1. Back off, with jitter.** When a provider stumbles, all its clients fail together. If each waits exactly one
 second, they all return together and knock it over again. **Exponential backoff** doubles the pause every time.
 **Jitter** makes the pause random. This simulation shows which of the two spreads the load:

```python
import random

rng = random.Random(0)
BASE, CAP, CLIENTS, ATTEMPTS = 1.0, 30.0, 1_000, 5


def peak(delay) -> int:
    """All clients fail at t=0 and keep retrying. How many land in the worst 100 ms?"""
    arrivals: dict[int, int] = {}
    for _ in range(CLIENTS):
        t = 0.0
        for attempt in range(ATTEMPTS):
            t += delay(attempt)
            arrivals[int(t * 10)] = arrivals.get(int(t * 10), 0) + 1
    return max(arrivals.values())


print("fixed 1s   ", peak(lambda n: BASE))
print("exponential", peak(lambda n: min(CAP, BASE * 2**n)))
print("full jitter", peak(lambda n: rng.uniform(0, min(CAP, BASE * 2**n))))
```

```text
fixed 1s    1000
exponential 1000
full jitter 173
```

Exponential backoff alone does not flatten the peak. All thousand clients still arrive in the same 100
milliseconds, only later. Randomness is what separates them.

**2. Retry in one layer only.** Suppose your tool retries three times, the agent calls the tool three times, and
 the API client retries the whole run three times. One broken service now gets 27 calls. Amazon's example has a
 stack five layers deep with three tries in each, which multiplies the load on the database by 243. Choose one
 layer. For model calls, the provider's SDK already does it well: it backs off, and it respects `Retry-After`. That
 is why the gateway in lab 2 has no retry loop.

**3. Limit the total.** If 1% of calls fail, retries add 1% load. If everything fails, three tries triple the load
 at the worst moment. A **retry budget** caps retries at a share of normal traffic, for example 10%. When it is
 used up, fail at once.

### Agents retry too

An agent is a retry layer that you did not write. When a tool returns "error: timeout", the model will often call
it again, and again. That is useful when the arguments were wrong, because the model corrects them. It is harmful
when the service is down.

Tell the model which case it is. An error message is an instruction:

```text
Poor:   Error: 503
Better: The order system is not available right now. Do not call this tool again in this
        conversation. Tell the user that you cannot check orders at the moment.
```

And keep a step limit in code, for when the model does not listen.

## Idempotency

Your agent calls `refund(order="A-17")`. The payment service makes the refund, and then the connection drops before
the reply arrives. From your side it looks exactly like a call that never arrived. Do you retry? If yes, you may
pay twice. If no, perhaps the customer never gets the money.

An operation is **idempotent** if doing it twice has the same effect as doing it once. Reading is idempotent. So is
"set status to shipped". "Add 42 dollars" is not, but you can make it so with an **idempotency key**: a unique name
for the *intention*. The receiver stores the key together with the effect. When the key comes again, it returns the
first result and does nothing.

```python
import sqlite3
import uuid


class Payments:
    """A tool backend that honours idempotency keys."""

    def __init__(self) -> None:
        self.db = sqlite3.connect(":memory:")
        self.db.execute(
            "CREATE TABLE refunds (key TEXT PRIMARY KEY, id TEXT, order_id TEXT, cents INT)"
        )

    def refund(self, key: str, order_id: str, cents: int) -> str:
        with self.db:  # one transaction: the key and the refund are saved together or not at all
            self.db.execute(
                "INSERT INTO refunds VALUES (?, ?, ?, ?) ON CONFLICT (key) DO NOTHING",
                (key, uuid.uuid4().hex[:8], order_id, cents),
            )
        refund_id, *saved = self.db.execute(
            "SELECT id, order_id, cents FROM refunds WHERE key = ?", (key,)
        ).fetchone()
        if saved != [order_id, cents]:
            raise ValueError("this key was already used for a different refund")
        return refund_id


payments = Payments()
run_id = "run_81"
first = payments.refund(f"{run_id}:refund:A-17", "A-17", 4200)
retry = payments.refund(f"{run_id}:refund:A-17", "A-17", 4200)  # the first reply was lost
count = payments.db.execute("SELECT COUNT(*) FROM refunds").fetchone()[0]
print("same refund returned:", first == retry, "| refunds made:", count)
try:
    payments.refund(f"{run_id}:refund:A-17", "A-17", 9900)
except ValueError as e:
    print("changed amount:", e)
```

```text
same refund returned: True | refunds made: 1
changed amount: this key was already used for a different refund
```

Three details carry the weight:

- The key and the refund are written **in one transaction**. Were they separate, a crash in between would leave a
  refund without a key.
- The `PRIMARY KEY` lets the database decide who was first. "Look, then insert" has a gap that two simultaneous
  requests can both pass through.
- The same key with different content is an error. Answering "done" would hide a bug.

Payment providers offer this directly. Stripe accepts an `Idempotency-Key` header, stores the first result (even if
it was a 500), and may remove keys once they are at least 24 hours old.

### Where does the key come from?

Not from the model. If you ask it for a unique id, it may invent a new one on each attempt, which defeats the
purpose. Not from a random number inside the tool either, for the same reason: every retry gets a fresh one.

Build it from what identifies the intention: the run and the action, as in `run_81:refund:A-17`. A retry inside the
run repeats the key, and a new run makes a new one. Think about what should count as "the same". With this key, one
run can refund one order only once. If two partial refunds are legitimate, the key has to include something more.

The same applies to your own API. Accept an `Idempotency-Key` from your clients for anything that starts work. Lab
3 does this for jobs.

## Circuit breakers

Retries help when a failure is short. When a provider is down for ten minutes, they do harm. Every user waits
through every timeout, slots fill up, and the struggling provider gets extra load.

A **circuit breaker** remembers recent failures and stops calling for a while.

```mermaid
stateDiagram-v2
    [*] --> Closed
    Closed --> Open: several failures in a row
    Open --> HalfOpen: cooldown has passed
    HalfOpen --> Closed: the probe succeeds
    HalfOpen --> Open: the probe fails
```

- **Closed:** normal. Calls pass, and failures are counted.
- **Open:** calls fail immediately, without touching the network.
- **Half-open:** one call, the **probe**, goes through. Its result decides.

The gain is speed. Without a breaker, a user waits 60 seconds to learn that the primary provider is down. With one,
the request goes to the backup at once.

This is how the lab's gateway uses it (a fragment):

```python
for route in self.tiers[tier]:
    if not route.breaker.allow():
        continue
    try:
        response = route.llm.complete(messages, system=system, tools=tools)
    except Exception as e:
        if not is_transient(e):
            raise
        route.breaker.failure()
        continue
    route.breaker.success()
    return response
```

A 400 does not count as a failure of the provider. It answered, and our request was wrong. If you count those, one
buggy caller can open the circuit for everyone.

## Fallbacks

When the primary is out, what then? In order of preference:

1. **The same model somewhere else.** Several models are available both from their maker and on a cloud platform.
   Behaviour is nearly the same, although features and limits can differ.
2. **Another model.** Prompts are tuned to a model, so quality may drop. Run your evals against the fallback
   *before* you need it ([Module 10](../../10-evals-and-observability/README.md)). An untested fallback is a guess.
3. **Less.** Search results without a summary, or a cached answer marked with its age.
4. **An honest message** and a way to reach a person.

Two traps. First, a fallback must be allowed to see the data. If your contract says that data stays in the EU, a
backup elsewhere is not an option. Second, do not switch models in the middle of a run without testing it. The new
model gets a history in another model's style, and some provider-specific content, such as thinking blocks, cannot
be passed on.

## What goes wrong

- **Retrying a 400 for ever.** The request will be just as wrong the tenth time.
- **The invisible fallback.** The primary's key expired in March. The backup has carried all the traffic since, at
  three times the price, and nobody noticed. Alert on the share of traffic that goes to the fallback.
- **Retries that hide a slope.** The success rate stays at 100% while the first-attempt rate falls from 99% to 80%.
  Measure both.
- **A breaker per request.** A breaker created inside the request handler never remembers anything. It must live as
  long as the process.
- **Restarting the whole run after step 19 fails.** You pay for 18 steps again, and repeat their side effects. Save
  progress, as in [lesson 4](04-queues-and-durable-jobs.md).

## When not to use it

A script you run by hand needs a timeout and the SDK's retries, no more. A circuit breaker with nothing to fall
back on still protects you from piled-up waiting, but at low traffic it hardly matters. Add idempotency keys early,
though, even in a small system. Every action that costs money or sends a message needs one, and they are hard to
add after the first double refund.

## Check yourself

1. Which of these do you retry: 429 with `Retry-After: 12`, 400, 529, 401, a 200 with stop reason `max_tokens`?
2. Why is exponential backoff without jitter not enough?
3. A colleague generates the idempotency key with `uuid4()` inside the refund tool. What is wrong?
4. A tool, the agent and the client each try three times. How many calls can the failing service receive?
5. Why does a half-open breaker let only one call through?

<details><summary>Answers</summary>

1. 429 after 12 seconds, and 529 with backoff. Not 400 or 401. Not `max_tokens` with the same request: raise the
   limit or ask for less.
2. Clients that failed together wait the same time and return together. Only the random part separates them.
3. Every attempt gets a new key, so the receiver sees each one as a new refund. The key must stay the same when the
   attempt is repeated.
4. 3 × 3 × 3 = 27.
5. The provider may still be down or only just recovering. One call finds out. Hundreds would knock it over again,
   and all those users would wait for the timeout.

</details>

**Next:** [Cost and latency](03-cost-and-latency.md)

## Further reading

- [Timeouts, retries, and backoff with
  jitter](https://builder.aws.com/content/3EumjoZascWd1oZiEgL8ORlv3qE/timeouts-retries-and-backoff-with-jitter),
  from Amazon's builders' library. The best single text on the subject.
- [Stripe: idempotent requests](https://docs.stripe.com/api/idempotent_requests)
- [Claude API: rate limits](https://platform.claude.com/docs/en/api/rate-limits)
