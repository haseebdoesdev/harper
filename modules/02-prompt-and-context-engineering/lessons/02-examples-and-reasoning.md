# Lesson 02: Examples and reasoning

Instructions describe what you want. Examples show it, and reasoning gives the model room to work it
out. These are the two strongest levers after a clear prompt. Both cost tokens on every call, and
both can quietly make results worse.

## The problem

Try to describe your company's tone of voice in rules. "Friendly but not chatty. Professional but
not stiff." Two people will read that differently. Now show three replies that a senior colleague
wrote. Most readers will get it at once.

Some things are easier to show than to say: tone, level of detail, where exactly the line runs
between two categories. For these, examples beat instructions.

## Few-shot prompting

A prompt with no examples is **zero-shot**. A prompt with a few is **few-shot**. The name comes from
the 2020 GPT-3 paper, which showed that a large model could pick up a task from a handful of worked
examples in its prompt, with no training. This is called **in-context learning**. The model's
weights do not change, and the "learning" is gone when the request ends.

### What the model takes from an example

Less than you might think, and also more. In 2022, Min and colleagues replaced the correct labels in
few-shot examples with random ones. On a range of classification and multiple-choice tasks, and
across 12 models, performance barely dropped. What mattered more was that the examples showed the
set of possible labels, the kind of input to expect, and the format of the answer.

Those were older models on fairly standard tasks, so do not conclude that wrong labels are
harmless. The useful lesson is that **the model copies everything about your examples, not just the
part you had in mind.** If all your examples are two lines long, you have taught it a length. If all
the refund examples are angry, you have taught it that calm customers don't want refunds.

### Building a good set

Anthropic's guide suggests three to five examples. Choose them so that they are:

- **Real.** Take them from your data, typos included. Invented examples are cleaner than life.
- **At the boundary.** Easy cases teach nothing, because the model already gets them right. Spend
  examples on the cases people argue about.
- **Varied** in everything that should *not* matter: length, mood, language, topic.
- **Complete.** Show the full output exactly as you want it, including the exit case ("unreadable",
  `null`).
- **Marked off** from the instructions with tags, so that nobody mistakes an example for the input.

```
<examples>
<example>
<ticket>The app crashed all week, so I want a refund.</ticket>
<label>billing</label>
<why>The crash is background. The customer is asking for money.</why>
</example>
<example>
<ticket>I get an error when I try to log in.</ticket>
<label>account</label>
<why>Whatever the error is, the account team restores access.</why>
</example>
</examples>
```

The `<why>` lines are worth their tokens in hard cases. The pair above teaches a principle (sort by
what the customer needs, not by what went wrong) that would otherwise have to be guessed from two
data points.

### Order and balance

In 2021, Zhao and colleagues found that with GPT-3 the choice of examples, and even their order,
could move accuracy from near chance to near the state of the art. Two biases were behind much of
it. The model favoured the **most common** label among the examples, and the label of the **last**
example.

Today's models are far steadier, but the check takes one line, so run it. Here is a small helper
that reports both problems:

```python
from collections import Counter


def check_examples(labels: list[str], all_labels: set[str]) -> list[str]:
    counts = Counter(labels)
    problems = [f"no example of {label!r}" for label in sorted(all_labels - counts.keys())]
    label, most = counts.most_common(1)[0]
    if most > 2 * len(labels) / len(all_labels):
        problems.append(f"{label!r} is {most} of {len(labels)} examples")
    if len(labels) > 2 and labels[-1] == labels[-2]:
        problems.append(f"the last examples are all {labels[-1]!r}")
    return problems


print(check_examples(["bug", "billing", "bug", "bug"], {"bug", "billing", "account"}))
print(check_examples(["bug", "account", "billing", "bug"], {"bug", "billing", "account"}))
```

```text
["no example of 'account'", "'bug' is 3 of 4 examples", "the last examples are all 'bug'"]
[]
```

### Choosing examples per request

With 200 labelled tickets, you cannot include them all, but you can include the few most like the
one at hand. This is **dynamic few-shot**: search your labelled examples for the nearest ones and put
those in the prompt.

```python
from aiprep import VectorStore

labelled = [
    ("The app crashed, I want my money back.", "billing"),
    ("I was charged twice this month.", "billing"),
    ("Login is broken since I changed my phone.", "account"),
    ("The dashboard is blank in Safari.", "bug"),
    ("There is no way to export to PDF.", "feature"),
]
store = VectorStore()
store.add([text for text, _ in labelled], [{"label": label} for _, label in labelled])

for hit in store.search("Everything crashed again. Money back please.", k=2):
    print(f"{hit.score:.2f}  {hit.metadata['label']:8} {hit.text}")
```

```text
0.42  billing  The app crashed, I want my money back.
0.03  billing  I was charged twice this month.
```

The first hit is exactly the tricky case we would want to show. The second is noise, with a score to
match, so in practice you would also set a minimum score. `VectorStore` here uses a simple embedder that matches spelling, not meaning; module
[04](../../04-rag-and-vector-search/README.md) covers how it works and what real embeddings add.

Dynamic selection has costs. The examples now differ per request, so they must go *after* the stable
part of the prompt, and they cannot be cached. And if one of your labels is wrong, similar tickets
will find it every time. Start with a fixed set. Switch when you have measured that it isn't enough.

### When not to use examples

- The model already does the task well zero-shot. Examples would only add cost.
- You want variety. Show three taglines and you will get a fourth in the same mould.
- The rule is simple. "Dates as YYYY-MM-DD" needs no demonstration.

## Reasoning

### The intuition

Work out 17 × 24 without writing anything down or pausing. Now do it with a pencil. You didn't get
cleverer. You got somewhere to keep intermediate results.

A model produces one token at a time, and does a fixed amount of computation for each. If the first
token of its reply has to be the answer, all the work must happen in that one step. If it can write
out intermediate steps first, each becomes part of the input for the next, and a hard problem turns
into several easier ones.

### Chain of thought

In 2022, Wei and colleagues showed that including worked reasoning in the examples greatly improved
large models on arithmetic, commonsense and symbolic problems. They called it **chain-of-thought
prompting**. The same year, Kojima and colleagues found you didn't even need examples. Adding "Let's
think step by step" raised accuracy on the MultiArith benchmark from 17.7% to 78.7% with the
InstructGPT model `text-davinci-002`.

### Reasoning models

You will still see that sentence recommended everywhere. For current models it is mostly out of
date. **Reasoning models** are trained to think before they answer, in a separate section of the
output that comes ahead of the reply. You control this with an API setting, not a phrase. On Claude
it is called *thinking*, and its depth is set by an `effort` level. OpenAI's reasoning models have a
similar effort setting.

| | Prompted chain of thought | Built-in reasoning |
|---|---|---|
| How to turn it on | Ask for steps in the prompt | Model choice and an effort setting |
| Where it appears | In the reply; you have to separate it | In its own section, often summarised or hidden |
| Good for | Models without built-in reasoning, or steps you need to *see* | Most hard problems |
| Cost | Output tokens | Also output tokens, even when you can't see them |

With a reasoning model, change how you write:

- **State the goal and the criteria, not the steps.** Anthropic's guide says that general
  instructions often produce better reasoning than a hand-written plan. OpenAI compares a reasoning
  model to a senior colleague you can trust with a goal.
- **Give it something to check against.** "The three amounts must add up to the total" helps more
  than "be careful".
- **Raise effort only when a test shows a gain.** Sorting tickets rarely needs it. Finding the flaw
  in a contract might.

### Asking for reasoning in the output

Sometimes you want the reasoning as part of the product, for a reviewer to read. Then order
matters:

```python
from pydantic import BaseModel


class Backwards(BaseModel):
    approved: bool
    reason: str


class Forwards(BaseModel):
    policy_quote: str
    reason: str
    approved: bool
```

A model writes fields in order. In `Backwards` the decision is made on the first token, and `reason`
is written afterwards to justify it. In `Forwards` the evidence and the argument are already on the
page when the decision is made. Reasoning models have usually thought before either one begins, which
narrows the gap, but putting evidence first costs nothing and gives your reviewer something to
verify.

### Do not mistake reasoning for an explanation

A chain of thought reads like a record of how the model decided. It may not be. Turpin and
colleagues biased models by arranging the few-shot examples so that the answer was always "(A)". The
models then often gave the biased answer, wrote a plausible argument for it, and did not mention the
pattern. Accuracy fell by as much as 36% on a set of 13 reasoning tasks.

So use written reasoning to improve answers and to give people something to check. Don't use it as
evidence of why the system did what it did, in an audit for example. For that, log the inputs and
test how the output changes with them.

### Voting

If one attempt is right 70% of the time, ask several times and take the majority. Wang and
colleagues called this **self-consistency** and reported large gains on arithmetic benchmarks, for
example 17.9 points on GSM8K. The arithmetic shows why it works, and what it assumes:

```python
from math import comb


def majority(p: float, n: int) -> float:
    """Chance that more than half of n independent attempts are right."""
    return sum(comb(n, k) * p**k * (1 - p) ** (n - k) for k in range(n // 2 + 1, n + 1))


for p in (0.7, 0.5, 0.4):
    print(p, [round(majority(p, n), 2) for n in (1, 3, 5, 11)])
```

```text
0.7 [0.7, 0.78, 0.84, 0.92]
0.5 [0.5, 0.5, 0.5, 0.5]
0.4 [0.4, 0.35, 0.32, 0.25]
```

At 70%, five votes reach 84%, for five times the price. At 40%, voting makes things *worse*: it
amplifies whatever the model tends to say. And the formula assumes independent mistakes with two
possible answers. A model that misreads your policy will misread it the same way five times. Voting
fixes slips, not misunderstandings. (With many possible wrong answers the picture is kinder, since
the mistakes scatter and the right answer can win without an outright majority.)

Module [06](../../06-workflows-and-patterns/README.md) builds this as a workflow.

## Choosing a lever

```mermaid
flowchart TD
    A[Outputs are wrong] --> B{Would a new colleague<br/>understand the prompt?}
    B -- no --> C[Fix the instructions]
    B -- yes --> D{What kind of wrong?}
    D -- style, format, borderline cases --> E[Add examples]
    D -- slips in multi-step work --> F[More reasoning effort<br/>or split the task]
    D -- missing facts --> G[Add context or a tool]
```

Work from the cheap end. Instructions cost a few tokens. Five examples might add 1,000 input tokens
to every call, though they can be cached. Reasoning adds output tokens, which are the expensive kind
and can't be.

## What goes wrong

- **The example leaks.** The output mentions "ORD-1234" because an example did. Use varied values,
  and check outputs for the ones you used.
- **Examples contradict the rules.** You say "at most 20 words" and show one with 26. The model
  tends to believe the example. Run your own validators over your examples in a unit test.
- **Examples go stale.** The policy changes, the instruction is updated, and example 3 still shows
  the old policy.
- **Testing on your examples.** Any ticket that appears in the prompt has to stay out of your test
  set. Otherwise you are measuring copying.

## Check yourself

1. Your classifier has four labels. You show it six examples, and every "bug" one is written in
   capitals, because angry customers report bugs. What might go wrong, and how would you test for
   it?

   <details><summary>Answer</summary>

   The model may learn that capitals mean "bug", so a shouted refund request gets mislabelled, or a
   calm bug report is missed. To test it, take tickets that are classified correctly, change only
   the case, and see whether the label changes.
   </details>

2. A colleague adds "Let's think step by step" to a prompt for a reasoning model that returns JSON.
   What do you expect?

   <details><summary>Answer</summary>

   Little or no gain, as the model already reasons before replying. It may do harm: the instruction
   can push steps into the visible reply, where only JSON belongs. If the task needs more thought,
   raise the effort setting and measure.
   </details>

3. Voting raises accuracy from 80% to 81% with five attempts. What does that tell you about the
   errors?

   <details><summary>Answer</summary>

   Independent errors at 80% would give about 94% with five votes. Getting only 81% means the model
   makes the same mistakes every time. More votes won't help. Look at the failures: the cause is
   probably a missing fact or a misleading instruction.
   </details>

4. When should dynamic examples go in the system prompt?

   <details><summary>Answer</summary>

   Practically never. They change on each request, and the system prompt comes first, so they would
   break caching for everything after them. Put them in the user message, after the stable part.
   </details>

## Further reading

- [Language Models are Few-Shot Learners](https://arxiv.org/abs/2005.14165) (Brown et al., 2020)
- [Calibrate Before Use](https://arxiv.org/abs/2102.09690) (Zhao et al., 2021), on example order and balance
- [Rethinking the Role of Demonstrations](https://arxiv.org/abs/2202.12837) (Min et al., 2022)
- [Chain-of-Thought Prompting](https://arxiv.org/abs/2201.11903) (Wei et al., 2022)
- [Large Language Models are Zero-Shot Reasoners](https://arxiv.org/abs/2205.11916) (Kojima et al., 2022)
- [Self-Consistency](https://arxiv.org/abs/2203.11171) (Wang et al., 2022)
- [Language Models Don't Always Say What They Think](https://arxiv.org/abs/2305.04388) (Turpin et al., 2023)

**Next:** [Lesson 03: Structured outputs](03-structured-outputs.md)
