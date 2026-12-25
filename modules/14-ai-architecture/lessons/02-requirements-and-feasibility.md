# 02. Requirements and feasibility

## The problem

"We want an AI agent for customer support" is not a requirement. It names a solution and leaves out
the problem. If you build from that sentence, you will find out what people really wanted when you
show them the finished thing.

This lesson covers two jobs. **Requirements** turn a wish into statements you can test.
**Feasibility** asks whether a system that meets them can exist, at a price worth paying. Do them
together: each regularly kills or reshapes the other.

## Start with the work, not the model

Ask somebody who does the job today to show you ten real cases. Not a description of a typical case:
ten actual ones, in the order they arrived. An hour of this is worth a week of workshops. You are
looking for:

- **What arrives, and in what form?** Clean form data, or a photo of a crumpled receipt?
- **What do they look at before deciding?** Each source becomes a tool or a document set. If the
  answer is "I just know that supplier", you have found knowledge that is written down nowhere.
- **What do they do at the end?** Reply, update a record, move money? That is your list of actions,
  and it determines most of your risk.
- **Which cases are hard?** Ask about the last one they got wrong.
- **How long does it take, and how many are there?** Those two numbers are the entire business case.

Keep the ten cases. They are the first ten rows of your eval set.

## Is a model the right tool?

Go down this list and stop at the first "yes".

1. **Could the process be changed so the task disappears?** If customers ask where their order is
   because the confirmation email has no tracking link, add the link.
2. **Can ordinary code do it?** Rules you can write down should be written down. Code is cheaper,
   faster, testable and explainable.
3. **Can one model call do it?** Classify, extract, summarize, draft.
4. **Can a fixed sequence of calls do it?** If you can draw the flowchart, build the flowchart. See
   [module 06](../../06-workflows-and-patterns/README.md).
5. **Do the steps depend on what is found along the way?** Only now do you need an agent.

Then check that an agent is *survivable*. Three conditions should hold: somebody or something can
detect a bad result, a bad result can be undone or absorbed, and the value is high enough to pay for
many model calls. If an error is both invisible and permanent, no accuracy figure makes full autonomy
a good idea.

## Functional requirements: what it does, and what it will not do

Write each one so that a stranger could check it.

| Weak | Testable |
|---|---|
| Answers billing questions | Answers questions about invoices, payments and plan changes, using only the customer's own records and the published help centre |
| Escalates when needed | Hands over to a person, with a summary, when the customer asks for one, mentions legal action, or after two failed attempts |
| Is safe | Never issues a refund above $50. Enforced by the refund service, not the prompt |

The last row shows something important: **say what enforces it.** "The model is told not to" is a
preference. "The API rejects it" is a control. Only the second kind can carry a requirement that uses
the word "never".

The out-of-scope list deserves the same care, because a chat box invites people to type anything.
Decide in advance what happens with a medical question, a competitor comparison or a complaint about
an employee.

## Quality requirements: put numbers on them

### Correctness

One accuracy number hides the thing you care about. Split outcomes at least three ways: **right**,
**declined** (said it did not know, or handed over) and **wrong**. Then set a target for each,
because they have different costs.

Say an assistant handles 1,000 requests. Two designs:

| | Right | Declined | Wrong |
|---|---|---|---|
| A | 900 | 20 | 80 |
| B | 820 | 160 | 20 |

A is "90% accurate" and B is "82% accurate". If a decline costs $5 of staff time and a wrong answer
costs $40 in rework and goodwill, A's failures cost 20 × 5 + 80 × 40 = $3,300 and B's cost
160 × 5 + 20 × 40 = $1,600. B is less than half the price to run. Teams that report only accuracy
choose A.

Also ask: *how good are people at this?* If two experienced staff agree on the right category only
88% of the time, then 95% is not a demanding target. It is a meaningless one. Measure human agreement
on fifty cases before accepting a number.

### Latency

"Fast" depends on what the person is doing while waiting. State a percentile and which clock you
mean. Time to first token matters when someone watches text appear. Time to completion matters when
a program is waiting. For example: "first token within 1.5 s and a complete answer within 12 s, both
at the 95th percentile". Averages hide the slow tail, and an agent's slow tail is long because step
counts vary.

### Cost

State it per completed task, next to what the task costs today. "Under $0.25 per resolved ticket,
against about $5 now" lets everyone reason about trade-offs. A monthly cap comes from that number and
the volume.

### Availability

Every dependency multiplies. A request that needs your service (99.95% available), the model provider
(99.5%), the CRM (99.9%) and a search index (99.8%) succeeds 0.9995 × 0.995 × 0.999 × 0.998 = 99.15%
of the time, about six hours of trouble a month. So the useful requirement is not "99.9% available".
It is *what happens when the model is down*: a queue, a second provider, a plain form, or an honest
message.

### Privacy and compliance

Ask early, because the answers can rule out whole designs:

- Which personal or confidential data goes into the prompt? Can it be left out?
- Where may it be processed and stored, and for how long? Does the provider keep it?
- Does the system make a decision *about a person*? GDPR Article 22 gives people the right not to be
  subject to a decision based solely on automated processing when it has legal or similarly
  significant effects, with limited exceptions and a right to human intervention.
- Is the use on a regulated list? In the EU, Annex III of the AI Act lists high-risk uses such as
  recruitment and credit scoring. Those obligations were postponed in 2026 and apply from
  2 December 2027, while transparency duties under Article 50, such as telling people they are talking
  to a machine, have applied since 2 August 2026.

You are not the lawyer. Your job is to bring them a precise description of the data flow early enough
that the answer can still change the design.

## Feasibility: four tests

### 1. Can a model do it?

Do not debate this. Test it. Take 30 to 50 real cases, write a plain prompt, use the most capable
model you are allowed to use, and paste in the right context *by hand*. This separates two questions
that people mix up:

- If it fails even with perfect context and the best model, the task may be beyond today's models or
  badly specified. Better retrieval will not save it.
- If it succeeds, the rest is engineering: getting that context there automatically, then making it
  cheaper.

Two days of this answers what a month of architecture meetings cannot.

### 2. Do the steps compound?

An agent that must get every step right multiplies its step reliability. In the worst case, with
independent steps and no recovery:

| Reliability per step | 5 steps | 10 steps | 20 steps |
|---|---|---|---|
| 90% | 59% | 35% | 12% |
| 95% | 77% | 60% | 36% |
| 99% | 95% | 90% | 82% |

Real agents beat this table because they can notice an error and retry. But they only notice if the
environment tells them: a failed test, a rejected API call, a total that does not add up. So when the
arithmetic looks bad you have three design moves: fewer steps, better steps, or a check after each
one.

### 3. Does the money work?

Let *H* be what a case costs when a person handles it, *A* the cost of an agent attempt, *c* the share
the agent completes alone, *e* the share of those completed cases that are wrong, and *E* the cost of
an error. The saving per case is:

```
saving = c × H − c × e × E − A
```

Take H = $5, A = $0.08, c = 40%, e = 3% and E = $40:

```
saving = 0.40 × 5 − 0.40 × 0.03 × 40 − 0.08 = 2.00 − 0.48 − 0.08 = $1.44 per case
```

At 20,000 cases a day that is $28,800 a day. Look at the sizes of the terms. The model bill is eight
cents. **Errors cost six times as much as tokens.** Halving the model price saves four cents a case.
Halving the error rate saves 24 cents.

Now solve for the error rate at which the saving is zero: e = (cH − A) / (cE) = 1.92 / 16 = 12%.
Above 12% wrong, the system destroys value however cheap it is. That is your quality requirement, and
it came from arithmetic, not from somebody's favourite number. Set the target well below it, because
E is always a guess and usually an underestimate.

### 4. Can the organisation run it?

Who reviews the cases it declines? Who updates the documents it reads? Who is called at 2 a.m.? Who
owns the eval set after launch? A system with no answer to these is infeasible in the same way as one
that is too slow.

## Worked example

*"Use AI to screen incoming supplier contracts."*

Ten real cases with the legal team show this: a lawyer compares each contract with a 14-point
checklist, taking 50 minutes. There are 35 a week. The common failure is missing an unusual liability
clause around page 30.

- **Right tool?** The checklist is fixed, so this is a workflow: one pass per checklist point, each
  returning a finding and an exact quote. No agent.
- **Requirement:** find at least 95% of the clauses a senior lawyer would flag, measured on 60 past
  contracts. Extra flags are cheap (a minute each), missed ones are expensive, so the target is on
  misses. No contract is approved without a lawyer.
- **Capability test:** pasting 20 past contracts in by hand finds 57 of 61 known issues, 93%. Close
  enough to continue. The four misses were all in scanned annexes, so the problem is document
  parsing, not reasoning.
- **Money:** 35 a week × 50 minutes is about 29 hours. If review drops to 20 minutes, that saves 17
  hours a week. The model cost for a 60-page document is well under a dollar, so it is irrelevant.
- **Decision:** go, with document parsing as the first piece of work.

One page, and nobody has mentioned a framework.

## What goes wrong

- **Requirements copied from a vendor's page.** "Human-like conversations" is not something your users
  asked for.
- **A target with no measurement behind it.** Any accuracy requirement needs a named test set and a
  judging method, or it will be argued about at launch.
- **Testing feasibility on easy cases.** Take them in arrival order, including the messy ones.
- **Counting time saved that nobody will use.** Saving 40 people six minutes a day each does not
  remove a salary. Say honestly whether the gain is cost, capacity or quality.

## Check yourself

1. In the saving formula, the agent now completes 60% alone, but its error rate on completed cases
   rises to 8%. Is that better than 40% at 3%?
2. A requirement reads "the agent must never reveal another customer's data". What is missing?
3. Your capability test, with hand-picked context, scores 60%. The team suggests a better vector
   database. What do you say?
4. Two expert reviewers agree on 80% of cases. The sponsor wants 95% accuracy. What do you do?

<details><summary>Answers</summary>

1. 0.6 × 5 − 0.6 × 0.08 × 40 − 0.08 = 3.00 − 1.92 − 0.08 = $1.00. Worse than $1.44, although it
   "automates" half as many cases again.
2. What enforces it. For example: the data tool takes the customer ID from the signed-in session, not
   from the model, so the model has no way to ask for anyone else's record.
3. Retrieval was already perfect, because you did it by hand. The database cannot fix this. Look at
   the failures: is the task specified well enough, is knowledge missing, or does it need splitting?
4. There is no agreed right answer for a fifth of the cases, so 95% cannot be measured. First get the
   experts to resolve the disagreements and write down the rule. The target then applies to a labelled
   set that both would sign.

</details>

**Next:** [03. Reference architectures](03-reference-architectures.md)

## Further reading

- [GDPR Article 22](https://gdpr-info.eu/art-22-gdpr/). Short, and worth reading in the original.
- [What changed in the AI Act timeline](https://fpf.org/blog/the-ai-act-implementation-timeline-what-changes-under-the-ai-omnibus),
  Future of Privacy Forum. Checked December 2026; confirm dates before relying on them.
- [Embracing risk](https://sre.google/sre-book/embracing-risk/), Google SRE book. Why 100% is the wrong
  reliability target, and how an error budget works.
