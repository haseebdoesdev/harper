# Lesson 2: Chaining and routing

## The problem

Here is a prompt from many first versions of a support bot, slightly shortened:

> You are a support agent. Work out what the customer wants. If it is a refund, find the order number,
> check that it was delivered less than 30 days ago, and approve or deny. If it is a technical problem,
> give troubleshooting steps. If it is about their account, never ask for a password. Be friendly. Always
> mention the order number for refunds. Do not promise anything we cannot do...

It works until it does not, and then every fix breaks something else. Tightening the refund rules makes the
technical answers stiff. When a refund is wrongly approved, you cannot tell whether the model misread the
date, misunderstood the policy or simply wrote the wrong sentence, because it all happened in one opaque
step.

The two oldest patterns fix this by dividing the work. **Chaining** divides it by *time*: first this, then
that. **Routing** divides it by *kind*: this sort of thing goes here.

## Chaining

A chain is a sequence of calls in which each works on the output of the previous one, with ordinary code in
between.

```mermaid
flowchart LR
    T[Ticket] --> E[Model: extract order id] --> D[Code: apply policy] --> W[Model: draft reply] --> G{Code: gate}
    G -- pass --> R[Send]
    G -- "fail: retry once with reason" --> W
    G -- fail twice --> H[Human]
```

Look at what each box is. The model does what models are good at: reading messy language and writing pleasant
language. Code does what code is good at: comparing 45 with 30. The decision about money is never made by a
model, so no clever ticket can talk it into a refund.

This shape, **model reads, code decides, model writes**, is worth remembering. It fits a surprising share of
business processes.

### Where to cut

Split where one of these is true:

- **The steps need different context.** Extraction needs the ticket. Drafting needs the ticket and the
  decision, but not the policy document.
- **There is something to check in between.** A step whose output you can validate is a good step.
- **The steps need different models.** A small one to extract, a better one to write.

Do not split where the second step needs everything the first one thought. "Analyse the contract" followed by
"write the analysis" passes a lossy summary to a model that would have done better with the contract. Each
cut discards information, so each cut needs a reason.

### Gates

A **gate** is a check between steps that can stop the chain. It is what turns a chain from "several chances to
fail" into something more reliable than one call. This gate from Lab 1 sits between the draft and the customer:

```python
def draft_problem(decision, order_id, instruction, reply):  # shortened
    if amounts(reply) != amounts(instruction):
        return f"amounts must be exactly {sorted(amounts(instruction))}"
    if decision == "approve" and order_id not in reply:
        return f"the reply must mention order {order_id}"
    if decision != "approve" and re.search(r"\b(approved|refunded)\b", reply, re.I):
        return "the reply must not say that a refund was approved"
    return None
```

It does not judge whether the reply is *good*. It checks the few things that would be expensive to get wrong,
by comparing the text with facts that code already has. If the model writes 300.00 for 30.00, the reply never
leaves the building.

What should happen when a gate says no? Retry **with the reason**. Repeating the same prompt mostly repeats the
same mistake, while "your last draft was rejected: amounts must be exactly [30.0]" is new information. Retry
once or twice, then hand over to a person. If the gate often fails on the first attempt, fix the prompt. A
retry is a safety net, not a design.

## Routing

A router classifies the input and sends it to a specialised handler. Each handler has its own short prompt, its
own tools and possibly its own model, and you can improve one without touching the others.

### Designing the categories

The categories matter more than the prompt. Good ones are:

- **Defined by what happens next**, not by topic. "Refund" and "technical" lead to different processes. "Angry
  about a refund" and "polite about a refund" do not, so they are one category.
- **Few.** Five clear routes beat twenty overlapping ones.
- **Explicit about ties.** Tickets do not respect your taxonomy. "The lamp is broken and I want my money back" is
  both. Decide which wins, and write it in the prompt: *if the customer reports a fault and asks for money back,
  choose refund*.
- **Honest about the rest.** Without an "other", the model must force everything into a wrong box.

### Rules first, then the model

If a ticket mentions smoke, an injury or a lawyer, you do not want a classifier's opinion. Check cheap,
unambiguous rules before the model runs:

```python
import re

URGENT = re.compile(r"\b(lawyer|lawsuit|legal action|injur\w*|fire|smoke|electric shock)\b", re.I)
```

This rule will sometimes fire on "please fire off a reply". That is fine. Sending a harmless ticket to a person
costs a minute, and missing a real fire costs much more. Rules like this should be tuned to over-trigger.

### Knowing when not to route

A router that must always choose will be confidently wrong. Give it a way out. In Lab 1 the model returns a
category plus a boolean, `confident`, described as "false if the ticket fits several categories or none". Tickets
without confidence go to a person.

Why a boolean and not a score from 0 to 1? Because a model asked for a number will write a plausible one, like
0.85, without it meaning that it is right 85% of the time. A yes/no question with a clear definition is easier to
answer consistently. Even so, *measure* it: are the confident ones really right more often? If not, the flag is
decoration.

### Measuring a router

You need labelled examples: fifty to a hundred real tickets with the correct route. Then look at two numbers
together.

- **Coverage** (automated share): how many tickets were routed at all, and not sent to a person.
- **Accuracy on those**: of the routed tickets, how many went to the right place.

Either is easy to cheat alone. Send everything to humans except the three obvious tickets, and accuracy is 100%.
Reporting both shows the trade: "we automate 82% at 97% accuracy".

Then read the **confusion matrix**, which counts each pair of (correct route, chosen route):

| correct ↓ / chosen → | refund | technical | account | human |
|---|---|---|---|---|
| **refund** | 31 | 4 | 0 | 2 |
| **technical** | 1 | 38 | 2 | 3 |
| **account** | 0 | 0 | 17 | 2 |

(Illustrative numbers.) Accuracy is 86 of 93, or 92%, which sounds like one problem. The matrix shows that it is
mostly one *cell*: refunds sent to technical support. That is a missing tie-break rule, and one sentence may fix
it.

Errors do not cost the same either. A technical ticket in the refund queue is a delay. A legal threat in the
technical queue is a disaster. Weigh the cells by their cost before you decide where to work.

### Routing by difficulty

A second use of routing is cost: send easy requests to a cheap model and hard ones to an expensive one. *RouteLLM*
trained such routers on human preference data and reported cost reductions of more than half in some cases without
losing response quality.

The arithmetic is simple. The prices per request below are made up. Substitute your own.

```python
def cost_per_1000(easy_share, escalation_error=0.0, small=0.002, large=0.02, router=0.0003):
    """Dollars per 1,000 requests. Misrouted easy work is retried on the large model."""
    easy = easy_share * (small + escalation_error * large)
    return 1000 * (router + easy + (1 - easy_share) * large)


print("all large:       ", 1000 * 0.02)
print("70% easy:        ", round(cost_per_1000(0.7), 2))
print("70%, 10% retried:", round(cost_per_1000(0.7, 0.1), 2))
```

```text
all large:        20.0
70% easy:         7.7
70%, 10% retried: 9.1
```

The saving is real, and it comes with two warnings. The retry line assumes that you *notice* a bad cheap answer.
And judging difficulty from the question alone is hard, since short questions can be deep. An alternative is a
**cascade**: always try the small model, run a check, and escalate if it fails. It needs a reliable check, which
is Lesson 5's subject. Before building either, test the simplest option: one model at a lower effort setting, if
your provider has one.

## Combining them

Lab 1 is a router whose refund branch is a chain with a gate, and whose every failure ends with a person. That
last part is a pattern of its own. In `handle`, any `LLMError` (a refusal, a truncated reply, invalid JSON)
becomes "human". **Decide where failures go before you decide anything else.** A system that fails towards a
person can be launched while it is still imperfect.

## What goes wrong

- **Errors pass silently.** Step 1 extracts the wrong order number, and steps 2 to 4 process it perfectly. Validate
  at the start of each step, not only at the end.
- **Truncated output treated as complete.** Check the stop reason after *every* call in the chain.
- **The handler cannot refuse.** A refund handler that receives a login problem should be able to say "not mine"
  and send it back or to a person. Otherwise router errors become wrong answers.
- **Latency adds up.** Four calls of three seconds are twelve seconds. Run what you can at the same time, which is
  the next lesson.
- **Categories drift.** You launch a new product, and "other" doubles. Track the share of each route over time.

## When not to use them

If one call with a clear prompt passes your evaluation, a chain adds latency and code for nothing. And if you find
yourself adding routes every week, the problem has more variety than a list can hold. Consider an agent with good
tools.

## Check yourself

1. Why does the refund chain not ask the model whether the order is inside the 30-day window?
2. A colleague adds a third retry to the gate because "it sometimes needs it". What do you look at first?
3. Your router reports 99% accuracy. Which other number do you ask for?
4. "My invoice is wrong and I can't log in to fix it." How should the design handle this?

<details>
<summary>Answers</summary>

1. The dates are data and the rule is exact. Code is always right about it, costs nothing, can be tested, and cannot
   be persuaded by the customer.
2. How often the first draft fails, and for which reason. Frequent failures mean that the drafting prompt lacks
   something. More retries hide that and add latency.
3. Coverage. If 70% of tickets went to people, 99% on the rest may only show that the easy ones are easy.
4. It has two intents. Options: a tie-break rule, returning a *list* of categories and running both handlers, or
   `confident: false` and a person. What it must not do is answer one half and silently ignore the other.

</details>

Next: build it in [Lab 1](../labs/lab01_support_router/README.md), then continue to
[Lesson 3: Parallelization and voting](03-parallelization-and-voting.md)

## Further reading

- [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents): prompt chaining and
  routing
- [RouteLLM: Learning to Route LLMs with Preference Data](https://arxiv.org/abs/2406.18665) (Ong et al.)
