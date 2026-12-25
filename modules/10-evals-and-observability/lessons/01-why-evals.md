# Why evals

## The problem

You change one line of a prompt because a customer complained. The complaint goes away. You try three
other messages by hand, they look fine, and you ship. A week later someone notices that refunds over
$100 are now being sent to the wrong team. Nobody can say whether your change did it, or a model update,
or whether it was always like that.

Ordinary software has an answer to this: a test suite. You run it, and it says what broke. The same idea
works for systems built on language models, but three things make it harder.

**The output is not a fixed value.** "Your refund is on its way" and "We have sent your money back" are
both right. `assert output == expected` fails on one of them.

**The output is not repeatable.** Ask twice and you may get two different answers, one right and one
wrong. A single passing run is weak evidence.

**Nothing crashes.** A wrong answer has the same type, the same status code and the same confident tone
as a right one. Failures do not announce themselves.

An **evaluation**, or eval, is a test built for these conditions: a set of inputs, a way to run your
system on them, and a way to decide how good each result is.

## The intuition: evals replace opinions with a number you can argue about

Without evals, every discussion about quality is a contest between anecdotes. "It feels worse since
Tuesday." "It worked when I tried it." With one, the discussion becomes: "The new prompt fixes 12 cases
and breaks 4. Are those 4 acceptable?" People can still disagree, but they disagree about something
real.

The number also changes how fast you can move. Teams with a trusted eval can try a new model on the day
it is released, because finding out whether it is better takes an hour. Teams without one spend weeks
clicking around, or stay on the old model because switching feels risky.

## The vocabulary

These terms are used throughout the module. They follow the
[definitions Anthropic uses for agent evals](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents).

| Term | Meaning | Example |
|---|---|---|
| Task, or case | One input with success criteria | "I was charged twice" should be routed to billing |
| Trial | One attempt at a task | The third of five runs of that case |
| Grader | Logic that scores one aspect of a trial | Does `category` equal `billing`? |
| Transcript, or trace | Everything that happened in the trial | Messages, tool calls, results, timings |
| Outcome | The state of the world afterwards | There is a refund row in the database |
| Eval suite | A set of tasks that measure one thing | 80 ticket routing cases |

The difference between the transcript and the outcome matters most for agents. An agent that says "I have
booked your flight" has produced a transcript that looks like success. Whether a booking exists is the
outcome. Grade the outcome whenever you can observe it.

## The mechanism: the smallest eval that works

An eval needs no framework. Here is a complete one, with a scripted model so that you can run it offline.

```python
from aiprep import FakeLLM

PROMPT = "Reply with one word, the team for this ticket: billing, technical or account."

cases = [
    ("I was charged twice", "billing"),
    ("The export button does nothing", "technical"),
    ("Change the email on my profile", "account"),
    ("The invoice page shows error 500", "technical"),
]


def model(messages):
    """Stands in for a real model: sees the word 'invoice' and jumps to billing."""
    ticket = messages[-1].content.lower()
    if "charged" in ticket or "invoice" in ticket:
        return "Billing"
    return "account" if "profile" in ticket else "technical"


llm = FakeLLM(model)
passed = 0
for ticket, expected in cases:
    got = llm.complete(ticket, system=PROMPT).text.strip().lower()
    passed += got == expected
    print("ok  " if got == expected else "FAIL", ticket, "->", got)
print(f"{passed}/{len(cases)} passed")
```

```text
ok   I was charged twice -> billing
ok   The export button does nothing -> technical
ok   Change the email on my profile -> account
FAIL The invoice page shows error 500 -> billing
3/4 passed
```

Twenty lines, and you already know something you did not know before: this system confuses *where* a
problem appears with *what* the problem is. That is specific enough to act on. You can add a sentence to
the prompt, run the same four cases again, and see whether the fourth now passes and the other three
still do.

Notice what `.strip().lower()` is doing. The model said `Billing`, with a capital letter, and the label
is `billing`. Without normalization the first case would have failed, and you would have gone looking for
a problem in the prompt when the problem was in the grader. **Eval bugs look exactly like system bugs.**
When a score surprises you, read the failing transcripts before you touch the system.

## The loop that evals make possible

```mermaid
flowchart LR
    A[Look at real outputs] --> B[Name the failure]
    B --> C[Write cases that show it]
    C --> D[Change the system]
    D --> E[Run the evals]
    E -->|worse or no change| D
    E -->|better| F[Ship]
    F --> A
```

The first box is the one that people skip. It is tempting to start by listing qualities you want
("helpful", "accurate", "concise") and writing a grader for each. You then get a dashboard of scores that
move for reasons nobody understands. Start from failures you have seen instead. Reading fifty real
transcripts and writing down what is wrong with each is the most valuable hour you can spend on an AI
system, and lesson 2 shows how to do it.

This is sometimes called **eval-driven development**: write the cases for a capability before you build
it, watch them fail, and work until they pass. It is test-driven development with one difference. A unit
test suite should be at 100%. An eval suite at 100% is either guarding against regressions, which is
useful, or too easy to teach you anything.

## Two kinds of suite

It helps to keep those two jobs apart.

**A capability suite** asks: how good is this system at something hard? It should start with a low pass
rate. Its purpose is to show progress and to compare approaches. If you score 95% on it, look for harder
cases.

**A regression suite** asks: does everything that used to work still work? It should be close to 100%,
and a drop is a reason to stop. When a capability case has passed reliably for a while, move it here.

Mixing them gives you a number that is hard to read. A suite at 82% could be a capability suite with
healthy headroom, or a regression suite with a fire in it.

## Offline and online

Everything so far is **offline** evaluation: a fixed dataset, run before you release. It is repeatable
and safe, and it covers only what you thought of.

**Online** evaluation looks at real traffic after release. Users ask things that you never imagined, in
languages you did not test. The usual signals are:

- **Explicit feedback**, such as thumbs up and down. It is easy to collect and badly biased: few people
  click, and those who do are often angry.
- **Implicit feedback**: the user rephrased the question, asked for a human, edited the draft before
  sending it, or came back with the same problem the next day. These are harder to collect and more
  honest.
- **Sampled grading**: run your graders on a random 1% of live traffic, and watch the trend.
- **A/B tests**: give two versions to two random groups and compare a business metric.

The two feed each other. Failures found online become cases offline, so each mistake is made only once.

## What does it cost?

Worked example. A support agent uses about 6,000 input and 500 output tokens per ticket. At $4 per
million input tokens and $20 per million output tokens (the list price of Claude Opus 5.6 in December
2026):

```python
cases, trials = 100, 3
per_run = 6_000 * 4 / 1e6 + 500 * 20 / 1e6
judge = 2_000 * 4 / 1e6 + 200 * 20 / 1e6
print(f"one ticket ${per_run:.3f}, judging it ${judge:.3f}")
print(f"full suite ${cases * trials * (per_run + judge):.2f}")
```

```text
one ticket $0.034, judging it $0.012
full suite $13.80
```

Fourteen dollars is cheap next to shipping a broken agent and expensive as something that runs on every
keystroke. So teams layer their checks: fast code checks on every commit, the full suite before a
release, sampled grading in production. Batch APIs, which trade speed for a lower price, suit nightly
runs well.

The larger cost is people. Somebody who understands the domain has to decide what a good answer is.
There is no way around that, and a team that hands it over completely to a model has moved the problem
to a place where it cannot see it.

## What goes wrong

**Measuring what is easy.** Counting words and checking for keywords is easy, so it gets done. If nobody
would act on a change in the number, delete the grader.

**One average for everything.** An overall 90% can hide 100% on easy tickets and 40% on refunds. Tag your
cases and look at each group.

**Trusting public benchmarks.** A leaderboard says how models do on the leaderboard's tasks. It is good
for choosing which three models to try. It says nothing about your prompt, your tools or your customers.

**Teaching to the test.** If you tune a prompt against 40 cases for a month, the score on those 40 cases
stops meaning much. Keep some cases that you look at rarely.

**No eval for the eval.** A grader is code or a prompt, so it can be wrong. Lesson 3 is about
finding out how wrong.

**Waiting for the perfect suite.** Twenty cases taken from real failures beat a plan for a thousand.
Early on, changes have large effects, and small suites can see large effects.

## When not to bother

A throwaway script, a prototype for a demo tomorrow, or a tool that only you use and always check
yourself does not need a suite. Your eyes are the eval. The moment that changes is when somebody else
relies on the output, or when you are about to make a second change to something that works.

## Check yourself

1. An agent replies "Done, I have cancelled your subscription." What would you grade, and why is the
   reply itself not enough?
2. Your suite went from 70% to 95% in a month. Give one good and one bad explanation.
3. A colleague suggests using thumbs-up rate as the only quality metric. What would you say?
4. Why is a regression suite at 88% worse news than a capability suite at 60%?

<details>
<summary>Answers</summary>

1. Grade the outcome: is the subscription cancelled in the billing system, and only that one? The reply
   is something the model wrote. It can be written without the tool having been called, or after the
   tool failed.
2. Good: the system got better at what the cases measure. Bad: you tuned the prompt to these exact
   cases, or a grader was loosened. Fresh cases that nobody has tuned against tell the two apart.
3. Few users vote, and the ones who do are not typical. A friendly wrong answer can also earn a thumbs
   up. Use it as one signal and as a source of transcripts to read.
4. The regression suite holds things that used to work, so 88% means that 12% of them broke. A
   capability suite is meant to contain things the system cannot do yet.

</details>

## Next

[Lesson 2: Building datasets](02-building-datasets.md)

## Further reading

- [Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents),
  Anthropic: the vocabulary above, and practical advice for agents.
- [LLM evals: everything you need to know](https://hamel.dev/blog/posts/evals-faq/), Hamel Husain and
  Shreya Shankar: a long, opinionated and useful list of questions and answers.
