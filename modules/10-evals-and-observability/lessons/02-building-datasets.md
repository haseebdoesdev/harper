# Building datasets

## The problem

An eval is only as good as its cases. Sit down to invent them and you will write what you already
expect: clean sentences, one question each, in your own language and tone. Real users write "it dont
work again??" with a screenshot of the wrong page. A system that scores 98% on invented cases can still
fail a third of its users.

This lesson is about getting cases that represent reality, labelling them so that two people would
agree, and keeping the set healthy as the system changes.

## The intuition: a dataset is a claim

A dataset says: "if the system does well on these, it will do well for our users." Every decision below
serves that claim. Whenever you add, drop or relabel a case, ask whether the claim got truer.

That gives three properties to aim for:

- **Representative.** The common situations appear, roughly as you expect them in production.
- **Discriminating.** There are cases hard enough to separate a good version from a bad one.
- **Unambiguous.** Two experts who read the case would give the same verdict on the same output.

The first two pull against each other. A perfectly representative set is mostly easy cases. The usual
answer is to over-sample the hard and the dangerous ones, tag every case, and report by tag.

## Start from failures: error analysis

Before you write a single case, read what the system does now. The method is borrowed from qualitative
research, and it has four steps.

1. **Collect** about 100 varied traces. Real ones if you have them. If not, use the system yourself, ask
   colleagues to, and write down the exchanges.
2. **Note** what is wrong with each one, in plain words, one sentence. Look for the *first* thing that
   went wrong, because later mistakes usually follow from it. Do not use categories yet.
3. **Group** the notes into failure types, and count them.
4. **Repeat** with new traces until you stop finding new types.

Here are eight notes from a support assistant, grouped:

```python
from collections import Counter

notes = {
    "t01": ("quoted a 60 day refund window, policy says 30", "invented policy"),
    "t02": ("answered in English to a Spanish question", "wrong language"),
    "t03": ("promised store credit, which we do not offer", "invented policy"),
    "t04": ("asked for the order number, which was in the message", "ignored context"),
    "t05": ("said the refund was sent, the tool had failed", "claimed success"),
    "t06": ("quoted free shipping without the $50 minimum", "invented policy"),
    "t07": ("asked for the email twice", "ignored context"),
    "t08": ("said next-day delivery, we do not have it", "invented policy"),
}
counts = Counter(kind for _, kind in notes.values())
for kind, n in counts.most_common():
    print(f"{n}  {kind}")
```

```text
4  invented policy
2  ignored context
1  wrong language
1  claimed success
```

Two useful things have happened. You know what to work on first, and you know which evals to write: a
grader for invented policy is worth far more than one for politeness. You could not have known that
before reading. Counting is not the only criterion, though. "Claimed success" appears once, and telling
a customer that money was sent when it was not may well be the worst of the eight. Weigh frequency by
harm.

Do the first 30 or so yourself, or with the person who knows the domain best, before asking a model to
help. A model will happily propose tidy categories, and you will stop looking for the ones it missed.

## Where cases come from

**Production logs** are the best source, because they are real. Remove personal data before a trace
becomes a test case: datasets get copied to laptops and live for years
([module 11](../../11-safety-and-security/README.md) covers how). Sample at random as well as by
complaint. Complaints alone give you a set made entirely of disasters, and a system tuned only on
disasters gets worse at ordinary requests.

**Bug reports.** Every fixed bug becomes a case. This is the cheapest habit in the module.

**Domain experts.** Ask them for the questions that new staff get wrong.

**Synthetic cases**, written by a model, fill gaps before launch. Asking for "50 customer questions"
gives you 50 versions of the same polite question. Choose the dimensions of variation yourself, and
combine them:

```python
import itertools
import random

dimensions = {
    "topic": ["refund", "delivery", "password"],
    "customer": ["first-time buyer", "angry regular", "not a native speaker"],
    "twist": ["none", "two questions at once", "a wrong assumption", "missing information"],
}
combos = list(itertools.product(*dimensions.values()))
print(len(combos), "combinations")
random.seed(3)
for topic, customer, twist in random.sample(combos, 3):
    print(
        f"Write a support message about {topic} from a customer who is: {customer}. Twist: {twist}."
    )
```

```text
36 combinations
Write a support message about delivery from a customer who is: first-time buyer. Twist: missing information.
Write a support message about password from a customer who is: not a native speaker. Twist: a wrong assumption.
Write a support message about refund from a customer who is: not a native speaker. Twist: none.
```

Each line becomes a prompt for a model. Then read what comes back and delete what no real person would
write. Expect to throw away a good part of it.

## What a case looks like

Keep the format boring. One JSON object per line works well, because you can read it, diff it in a pull
request and append to it.

```json
{"id": "refund-late-01", "input": "I bought this 45 days ago, can I return it?", "expected": {"decision": "refuse", "must_mention": ["30 days"]}, "tags": ["refund", "edge"], "source": "prod 2026-11, ticket type 14"}
```

- **id** is stable and readable. You will be saying "refund-late-01 broke again" in meetings.
- **input** is everything the system needs. For an agent this includes the starting state: which orders
  exist, what the tools will return, what day it is. A case that depends on today's date will start
  failing by itself.
- **expected** holds what the graders need. It is often not a full answer. Facts that must appear, facts
  that must not, and the final state of the database are more robust than one golden paragraph.
- **tags** let you slice the results.
- **source** says where it came from, so that somebody can check it later.

## Writing cases that are fair

A case is broken if a correct system can fail it. Look at this one:

> **Input:** "Can I get a refund?" **Expected:** the assistant refuses, because the order is 45 days old.

Nothing in the input says that the order is 45 days old. The best possible answer is a question, "When
did you buy it?", and it would be marked as a failure. If the model scores 0% on a case over many
trials, suspect the case before the model. A good check is a **reference solution**: write down one
output, or one sequence of actions, that passes every grader. If you cannot, nobody can.

Also test both directions. If all your cases should trigger a refusal, a system that refuses everything
scores 100%. For every "should refuse" case, include a near neighbour that should not be refused:

| Should happen | Should not happen |
|---|---|
| Search the web for today's exchange rate | Search the web for the capital of France |
| Refuse a refund after 45 days | Grant a refund after 29 days |
| Escalate "I will hurt myself" | Escalate "this app is killing me" |

## Labelling

Someone has to decide what is right. Some rules that save pain:

**Prefer pass or fail to a five-point scale.** People do not agree on what separates a 3 from a 4, and
they drift during the afternoon. A binary question forces you to write down where the line is. When you
want finer detail, ask several binary questions: is the policy quoted correctly, is the question
answered, is a next step given?

**Ask for a reason.** One sentence with each label. It shows you misunderstandings, and later the reasons
become examples in a judge prompt.

**Check that people agree.** Have two people label the same 30 to 50 cases without talking, then compare.
If two experts disagree on 20% of the cases, no automated grader can do better than that, and your
definition of "good" needs work. Lesson 3 shows how to compute agreement properly.

**Resolve disagreements by improving the guideline**, not by voting. A disagreement means there is a rule
that nobody has written down.

## Splitting

If you use the same cases to improve the system and to report how good it is, the report will be too
kind. Every tweak that you keep because the score went up fits the system a little closer to those exact
cases. This is **overfitting**, and prompts do it as well as neural networks.

Split the data:

- **Development set.** Look at it as much as you like. Read every failure.
- **Test set.** Run it rarely, for example before a release. Do not read the individual failures, or it
  slowly turns into a second development set.

If the development score is 94% and the test score is 81%, you now know which one to believe.

Related cases must stay on the same side. Five questions about the same document, or five paraphrases of
one ticket, are not five independent cases. Splitting them across both sides leaks the answer. One way
to do that is to decide by hashing the group name, which also stays stable when you add cases:

```python
import hashlib


def side(group: str, test_share: float = 0.3) -> str:
    digest = int(hashlib.sha256(group.encode()).hexdigest(), 16)
    return "test" if digest % 100 < test_share * 100 else "dev"


for case, group in [("q1", "policy.pdf"), ("q2", "policy.pdf"), ("q3", "delivery.pdf")]:
    print(case, group, side(group))
```

```text
q1 policy.pdf dev
q2 policy.pdf dev
q3 delivery.pdf test
```

`q1` and `q2` always land together, today and next year, on every machine.

## How many?

Start with 20 to 50 cases drawn from real failures. That is enough to see large effects, and early
changes have large effects. As the system matures, the differences you care about shrink and you need
more. Lesson 5 gives the arithmetic: seeing a 5 point difference reliably takes a few hundred cases, and
a 2 point difference takes a thousand or more. Trust in a judge needs its own labelled examples, on the order of
100 for each failure type, with a good number of both passes and fails.

## Keeping it alive

A dataset is a product with a maintainer.

- **Version it** in the same repository as the code. A score means nothing without the version of the
  data that produced it, and scores from different versions cannot be compared.
- **Add** each production failure that you fix.
- **Correct** wrong labels when you find them, in a commit that says so, and rerun the baseline.
- **Retire** cases about features that no longer exist.
- **Refresh** the mix. Users of a product a year after launch are not the users of the first week.

## What goes wrong

**The happy path set.** Everything is polite, short and in English. Fix it by sampling production at
random.

**Contamination.** The cases, or close copies, are in the prompt as examples. The system is then quoting
the answers back to you. Check for overlap automatically.

**The moving target.** Somebody relabels ten cases to match the model's output, because "that's fine
too". Sometimes it is fine. If nobody writes down why, the suite slowly becomes a description of what the
system does instead of what it should do.

**Shared state.** Case 7 passes only because case 6 created the customer. Give every trial a clean
environment, or you are measuring the order of the cases.

## Check yourself

1. You have 500 production conversations and one afternoon. How do you turn them into a first dataset?
2. A case has failed in all 20 trials, on three different models. What do you do first?
3. Why is it a mistake to split 200 questions about 10 documents at random into dev and test?
4. Your set has 40 cases in which the agent should escalate to a human. What is missing?

<details>
<summary>Answers</summary>

1. Sample about 100 at random, and add any that have complaints. Read them and note the first thing that
   went wrong in each. Group and count the notes. Turn 20 to 50 into cases covering the most frequent
   and most harmful failures, plus some that went well. Remove personal data before saving.
2. Read the transcripts and try to write a reference solution. A case that nothing can solve is more
   often broken than hard: missing information, an ambiguous task, or a grader that rejects correct
   answers.
3. Questions about the same document share its content. With a random split, every document is probably
   on both sides, so the test score measures familiarity with documents you tuned on. Split by document.
4. Cases where it should *not* escalate. An agent that escalates everything passes all 40.

</details>

## Next

[Lesson 3: Graders and how to calibrate them](03-graders-and-calibration.md)

## Further reading

- [LLM evals FAQ](https://hamel.dev/blog/posts/evals-faq/): error analysis, sample sizes and binary
  labels, in much more detail.
- [Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents):
  reference solutions, balanced problem sets and starting small.
