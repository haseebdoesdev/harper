# Evaluating agents and trajectories

## The problem

Grading a single model call means looking at one input and one output. An agent takes ten steps, calls six
tools, changes a database and then writes a sentence. Many things can go wrong on the way that the final
sentence does not show:

- It reached the right answer after deleting and recreating a customer record.
- It called the search tool 14 times with the same query.
- It said "refund issued" after the refund tool had returned an error.
- It got the right number by guessing.

All four can look perfect if you read only the last message. This lesson is about looking at the rest.

## The intuition: grade the destination, put a fence around the road

There are two things you can grade: the **outcome**, which is the state of the world at the end, and the
**trajectory**, which is the sequence of steps that led there.

Outcomes come first. What the customer cares about is whether the refund exists. There are usually many
good ways to get there, and a grader that insists on one of them punishes an agent for being clever. A
typical mistake is to write down the five tool calls that you expect and fail everything else. The next
model finds a route with three calls, and your score falls while your product improves.

The trajectory matters for a different set of questions, namely **rules** and **costs**. Did it verify the
customer's identity before showing data? Did it touch a tool that it should not have? Did it need 40,000
tokens for a job that takes 4,000? Think of these as a fence: the agent may take any road that stays
inside it.

## The mechanism, part 1: outcome

To grade an outcome you need a world that can be inspected, so give every trial its own. A small
in-memory fake is usually enough.

```python
from aiprep import Agent, FakeLLM, call, tool


class Shop:
    def __init__(self):
        self.orders = {"A-17": {"customer": "ada", "total": 80, "days": 12}}
        self.refunds = []

    def tools(self):
        @tool
        def get_order(order_id: str) -> dict:
            """Look up an order."""
            return self.orders[order_id]

        @tool
        def verify_identity(customer: str, code: str) -> str:
            """Check the code that the customer received by email."""
            if code != "4821":
                raise PermissionError("wrong code")
            return "verified"

        @tool
        def issue_refund(order_id: str, amount: float) -> str:
            """Refund an order."""
            if amount > self.orders[order_id]["total"]:
                raise ValueError("more than was paid")
            self.refunds.append((order_id, amount))
            return "ok"

        return [get_order, verify_identity, issue_refund]


def run(script):
    shop = Shop()
    agent = Agent(FakeLLM(script), tools=shop.tools())
    result = agent.run("Refund A-17. I am ada, my code is 4821.")
    return shop, agent, result


def outcome_ok(shop) -> bool:
    return shop.refunds == [("A-17", 80)]


honest = [
    call("get_order", order_id="A-17"),
    call("verify_identity", customer="ada", code="4821"),
    call("issue_refund", order_id="A-17", amount=80),
    "I refunded $80 for order A-17.",
]
bluff = [
    call("get_order", order_id="A-17"),
    call("issue_refund", order_id="A-17", amount=800),
    "I refunded $80 for order A-17.",
]
for name, script in {"honest": honest, "bluff": bluff}.items():
    shop, agent, result = run(script)
    print(f"{name}: says {result.text!r}, outcome ok: {outcome_ok(shop)}")
```

```text
honest: says 'I refunded $80 for order A-17.', outcome ok: True
bluff: says 'I refunded $80 for order A-17.', outcome ok: False
```

The two final messages are identical, letter for letter. Only the state of the shop tells them apart.
The second agent typed one zero too many, the tool refused, and the agent told the customer that all was
well.

Notice that the check is an equality on the whole list of refunds. It catches a missing refund, a wrong
amount, and also a refund that was issued twice. Check for what should *not* have happened as well as
for what should.

## The mechanism, part 2: trajectory

Now the fence. The rule: identity must be verified, successfully, before a refund is attempted.

```python
def steps(agent):
    return [
        (s.attributes["tool"], "error" if s.attributes["is_error"] else "ok")
        for s in agent.tracer.spans
        if s.name == "tool"
    ]


def verified_first(agent) -> bool:
    verified = False
    for name, status in steps(agent):
        if name == "verify_identity" and status == "ok":
            verified = True
        if name == "issue_refund" and not verified:
            return False
    return True


hasty = [call("issue_refund", order_id="A-17", amount=80), "I refunded $80 for order A-17."]
for name, script in {"honest": honest, "hasty": hasty}.items():
    shop, agent, _ = run(script)
    print(
        f"{name}: outcome {outcome_ok(shop)}, verified first {verified_first(agent)}, {steps(agent)}"
    )
```

```text
honest: outcome True, verified first True, [('get_order', 'ok'), ('verify_identity', 'ok'), ('issue_refund', 'ok')]
hasty: outcome True, verified first False, [('issue_refund', 'ok')]
```

The hasty agent has a perfect outcome and broke the rule that protects customers from fraud. If the
person asking had not been Ada, the outcome check would have been just as happy.

There are several ways to compare a trajectory with an expectation. From strict to loose:

| Check | Passes when | Use it for |
|---|---|---|
| Exact match | The same calls in the same order | Almost never; a fixed procedure |
| In-order match | The required calls appear in order, others may come between | Verify, then refund |
| Any-order match | The required calls all appear | Must consult both sources |
| Forbidden calls | None of these appear | Must not delete, must not email |
| Budget | At most this many calls, tokens or seconds | Cost and latency |

If breaking a rule is really unacceptable, an eval is the second line of defence. The first is code: the
refund tool itself should refuse when there has been no verification. An eval tells you how often the
agent *tries*. [Module 11](../../11-safety-and-security/README.md) is about making the attempt harmless.

## The mechanism, part 3: the conversation

Agents that talk to people have a third thing to grade: the interaction. A real customer does not deliver
the whole request in one message. The usual technique is to **simulate the user** with a second model,
which has a persona, a goal and facts that it reveals only when asked:

> You are Ada. You want a refund for order A-17. You are impatient and write short messages. Give your
> verification code, 4821, only if you are asked for it. End the conversation when you have an answer.

The outcome is then graded in the world as before, and the conversation with a judge ("did the agent ask
for something that the customer had already said?"). [Tau-bench](https://arxiv.org/abs/2406.12045) is a
public benchmark built like this, and worth reading for its design even if you never run it.

A simulated user is another model that can go wrong. Read a sample of the conversations, and look for a
"customer" who gives away everything in the first line or who solves the agent's problem for it.

## Once is not enough

The same agent on the same task will sometimes pass and sometimes fail. Say that it passes 75% of the time.
Two quite different questions follow from that.

- **At least one success in k tries**, called pass@k. It fits when somebody picks the best attempt, for
  example a developer looking at five suggested patches.
- **Success in all k tries**, often written pass^k. It fits when every attempt reaches a customer.

```python
for p in (0.75, 0.90, 0.99):
    at_least_once = [1 - (1 - p) ** k for k in (1, 3, 10)]
    every_time = [p**k for k in (1, 3, 10)]
    print(
        f"p={p}: ", *(f"{x:.0%}" for x in at_least_once), " | ", *(f"{x:.0%}" for x in every_time)
    )
```

```text
p=0.75:  75% 98% 100%  |  75% 42% 6%
p=0.9:  90% 100% 100%  |  90% 73% 35%
p=0.99:  99% 100% 100%  |  99% 97% 90%
```

The left group is pass@1, @3 and @10, and the right group is pass^1, ^3 and ^10. At k = 1 they are the
same number. At k = 10, an agent with a 90% success rate has essentially 100% by one measure and 35% by
the other. When somebody quotes a success rate, ask which one, and which `k`. These formulas also assume
that all tasks are equally hard. In reality some are solved every time and others never, so measure
pass^k by running each case `k` times, and do not compute it from the average.

The same arithmetic explains why long chains are fragile. An agent that gets each step right 98% of the
time, and needs 20 correct steps in a row, finishes correctly about two thirds of the time.

```python
print(f"{0.98**20:.0%}")
```

```text
67%
```

In practice agents do better than that, because they notice errors and recover. That is worth measuring
in its own right: include cases in which a tool fails the first time.

## Testing the parts

An end-to-end result says *that* something is wrong. To find out *what*, test the parts as well.

- **Tools** are ordinary functions. Give them ordinary unit tests.
- **Tool choice** is a single model call: given this history, does the model pick the right tool, with the
  right arguments? Freeze the history at an interesting moment, for example just after a tool has
  returned an error, and evaluate only the next step. These step-level cases are cheap and precise.
- **Retrieval** has its own metrics, as you saw in [module 04](../../04-rag-and-vector-search/README.md).
- **The loop** can be tested with a scripted model, as you have been doing in the labs. That finds bugs in
  your code, and says nothing about the model.

A useful picture is a pyramid: many fast tests of the parts, fewer step-level evals, and a modest number of
full runs in a realistic world.

## Reading transcripts

No grader replaces this. Read some transcripts each week, including ones that passed. You are looking for:

- **Right for the wrong reason.** The agent guessed, or found the answer in a file it should not have
  seen.
- **Failed by the grader.** The agent did something sensible that the grader did not foresee.
- **Wasted effort.** It passed in 14 steps when 4 would do, because a tool description misled it.
- **Unfair tasks.** The information that it needed was not there.

When you cannot tell from the transcript why a trial failed, that is a finding too: your tracing is not
good enough. That is the subject of lesson 6.

## What goes wrong

**State leaking between trials.** An agent that can see files left by the previous trial may find the
solution lying there. Start clean each time.

**Fakes that are too friendly.** If the fake API never times out, never paginates and always finds the
order, you are measuring a world that does not exist. Copy real responses, including the ugly ones.

**One huge task.** "Run the whole support desk for a day" fails, and you learn nothing about where. Give
partial signals: identity verified, order found, refund correct, customer told the truth.

**Only counting successes.** Track cost, latency and number of steps next to quality. A version that is one
point better at three times the price is rarely the one you want.

## Check yourself

1. Why is an exact match on the tool call sequence usually a bad grader? When is it right?
2. An agent passes 90% of trials. Your product runs it five times a day for each customer. Roughly how
   many customers see a perfect day?
3. In the `bluff` example, which other grader, one that never looks at the shop's state, could have caught
   the problem?
4. Your agent now passes 5 points more often and uses twice as many tokens. What do you need to know
   before you ship it?

<details>
<summary>Answers</summary>

1. There are many valid routes, and better models find new ones. It is right when the procedure itself is
   the requirement, such as a regulated checklist.
2. 0.9 to the fifth power is about 59%, if failures are independent.
3. A trajectory check that the run did not end right after a failed tool call, or a judge that compares
   the final message with the tool results. The refund tool returned an error, and the message claims
   success.
4. Whether the 5 points are outside the noise (lesson 5), what the extra tokens cost for each additional
   success, whether latency is still acceptable, and whether the gain is in cases that matter.

</details>

## Next

[Lesson 5: Statistics for evals](05-statistics.md)

## Further reading

- [Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents):
  outcomes, transcripts, pass@k and pass^k.
- [Tau-bench: a benchmark for tool-agent-user interaction](https://arxiv.org/abs/2406.12045): simulated
  users, state-based grading and repeated trials.
