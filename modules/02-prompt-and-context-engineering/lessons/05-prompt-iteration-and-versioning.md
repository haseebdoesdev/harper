# Lesson 05: Prompt iteration and versioning

A prompt is part of your program. It decides behaviour, it has bugs, and it breaks when its
surroundings change. Yet many teams edit prompts the way nobody has edited code for decades:
directly in production, by feel, with no record. This lesson applies ordinary engineering to them.

## The problem

You change a sentence so that the bot is friendlier. You try it on three messages, and it is. A week
later someone notices that it has stopped mentioning the return deadline.

Three things made that possible. Nobody had written down what the bot must do. Three messages can't
show a problem that affects one in twenty. And when the complaint arrived, no one could say what had
changed, or put the old version back.

## The intuition: prompts have no local changes

In ordinary code, a change to one function usually stays there. In a prompt, every sentence affects
the reading of every other. "Be friendly" can alter length, honesty and which facts get mentioned.
You can't work out the effect by reading. You have to run it.

So the unit of progress isn't a better sentence. It is a loop:

```mermaid
flowchart LR
    A[Collect cases] --> B[Score]
    B --> C[Read failures]
    C --> D[Form a hypothesis]
    D --> E[Change one thing]
    E --> B
    B -- good enough --> F[Release, watch]
    F -- new failures --> A
```

## Step 1: Cases before prompts

Write down 20 to 50 inputs, each with what a good output looks like, *before* tuning anything. Take
them from real traffic if you have it. Include:

- ordinary cases, in the proportion they really occur;
- hard ones that people disagree about. Settle the disagreement first: if two colleagues can't agree
  on the answer, the prompt can't be right;
- empty, huge, foreign-language and hostile inputs;
- every failure you have ever fixed, so that it can't return unnoticed.

If you can't say what a good output is, stop here. That is a product question, and no prompt will
answer it.

## Step 2: Score

Use the cheapest check that works:

| Output | Check |
|---|---|
| A label, number or field | Compare with the expected value |
| Text with firm rules | Code: length, required phrases, valid links |
| Text judged on quality | A second model with a rubric, compared with human ratings |

Module [10](../../10-evals-and-observability/README.md) goes into all three. Do not wait for it: a
loop over 30 cases with `==` is a real evaluation, and puts you ahead of most teams.

## Step 3: Read the failures

This is where the insight is. Read every failure and sort them by cause, in your own words. You will
typically find that 20 failures have three causes:

```
11  refund requests that mention a crash are labelled "bug"
 6  ticket is in German; the summary is too
 3  label in the test data is wrong
```

Now you know what to work on, and that three "failures" were yours. Work on the largest group first.
Ask *why* the output is a reasonable reading of your prompt, because it usually is.

## Step 4: One change at a time

State a hypothesis: "It sorts by the most striking word. If I say that a refund request is billing
whatever caused it, those 11 will be fixed and nothing else will change." Then change that one thing
and run all the cases.

The second half matters as much as the first. Compare case by case, not just the totals:

```python
def compare(old: dict[str, bool], new: dict[str, bool]) -> None:
    fixed = [case for case in old if new[case] and not old[case]]
    broken = [case for case in old if old[case] and not new[case]]
    print(f"{sum(old.values())}/{len(old)} -> {sum(new.values())}/{len(new)}")
    print(f"fixed {fixed}, broke {broken}")


old = {"t1": True, "t2": False, "t3": False, "t4": True, "t5": True, "t6": False}
new = {"t1": True, "t2": True, "t3": True, "t4": False, "t5": True, "t6": False}
compare(old, new)
```

```text
3/6 -> 4/6
fixed ['t2', 't3'], broke ['t4']
```

"Up from 3 to 4" sounds like progress. "Fixed two, broke one that used to work" makes you go and
look at `t4`.

### Is it a real improvement?

Models vary from run to run, and small test sets exaggerate it. Suppose version B fixes 6 cases and
breaks 2. Cases that didn't change tell you nothing about which is better, so look only at the 8 that
did. If the two prompts were equally good, each would be a coin flip. How often would a coin give a
split at least that uneven?

```python
from math import comb


def sign_test(fixed: int, broken: int) -> float:
    """Chance of a split at least this uneven if neither version is better."""
    n, extreme = fixed + broken, max(fixed, broken)
    tail = sum(comb(n, k) for k in range(extreme, n + 1)) / 2**n
    return min(1.0, 2 * tail)


for fixed, broken in [(6, 2), (10, 2), (24, 8)]:
    print(f"fixed {fixed}, broke {broken}: {sign_test(fixed, broken):.3f}")
```

```text
fixed 6, broke 2: 0.289
fixed 10, broke 2: 0.039
fixed 24, broke 8: 0.007
```

Fixing 6 and breaking 2 would happen by luck 29% of the time. That is weak evidence. The same ratio
with four times the data is strong. Before you trust a small gain, add cases.

And remember that you are choosing. If you try 20 variants and keep the best, some of its lead is
luck. The remedy is the same as in machine learning: **keep a test set that you never look at while
tuning**, and use it once at the end.

## Letting a model do it

The loop above can be automated. Give a strong model the prompt and its failures, ask for a better
prompt, score that, and keep it if it wins. The idea has a solid record:

- **OPRO** (2023) showed a model its earlier prompts with their scores and asked for a new one. The
  authors report beating human-written prompts by up to 8% on GSM8K and up to 50% on Big-Bench Hard
  tasks.
- **DSPy** (2023) treats the prompt as something to compile. You declare inputs, outputs and a
  metric, and it searches for instructions and examples.
- **GEPA** (2025) has a model reflect in words on full traces of what went wrong, not just on scores,
  and combines the lessons from several candidates.

In lab 02 you build a small optimizer of this kind. All of them depend on the metric. An optimizer
will find any gap between what you measure and what you want, and it doesn't get tired. If your
metric rewards short answers, you will get short answers that leave out the deadline.

Use it when you have a trustworthy metric and at least a few dozen labelled cases. Before that, the
labels are a better use of your time.

## Versioning

When a customer complains on Friday about Tuesday's answer, you need to know exactly what produced
it. That is more than the prompt text:

- the prompt template
- the model name and settings, such as effort
- the tool definitions and output schema
- the version of any retrieved data

Changing any one of them changes behaviour, so record all of them with each request.

### Where prompts live

Start with files in your repository, next to the code that uses them. You get review, history,
blame, and one deployment for a prompt and the code that parses its output. OpenAI's guide gives the
same advice.

Move to a **prompt registry**, a service that hands out prompts at run time, only when there is a
need: people who don't deploy code have to edit prompts, or you must be able to change one in minutes.
You then have to rebuild what the repository gave you: review, tests before release, and a safe
default for when the registry is down. And a prompt can now be out of step with the code around it.

### Versions from content

Names like `v2_final` depend on people remembering to change them. Compute the version from the
content, as git does:

```python
import hashlib
import json


def version(prompt: str, model: str, **settings) -> str:
    """Changes if, and only if, something that affects the output does."""
    config = json.dumps({"prompt": prompt, "model": model, **settings}, sort_keys=True)
    return hashlib.sha256(config.encode()).hexdigest()[:8]


print(version("Summarise: {{ticket}}", "claude-opus-5-6", effort="low"))
print(version("Summarise: {{ticket}}", "claude-opus-5-6", effort="low"))
print(version("Summarise: {{ticket}}", "claude-opus-5-6", effort="high"))
```

```text
e5f13d6f
e5f13d6f
138f89d7
```

Put this in every log line and trace. Then "which version was that?" takes one query.

## Releasing

Treat a prompt change like a risky deployment, even when it is one word.

1. **Gate.** The cases run in CI. A pull request that lowers the score, or breaks a case marked
   critical, can't be merged.
2. **Shadow** (optional). Run the new version on live inputs without showing the results, and compare.
3. **Canary.** Send 5% of users to the new version, watch your numbers, then increase.
4. **Roll back** by switching a pointer, not by editing. Practise once before you need it.

For the canary, assign users with a hash so that each person always sees the same version:

```python
def in_canary(user_id: str, release: str, percent: int) -> bool:
    digest = hashlib.sha256(f"{release}:{user_id}".encode()).digest()
    return int.from_bytes(digest[:4], "big") % 100 < percent


users = [f"user-{i}" for i in range(10_000)]
five = {u for u in users if in_canary(u, "summary-7f3a", 5)}
twenty = {u for u in users if in_canary(u, "summary-7f3a", 20)}
print(f"{len(five) / len(users):.1%} {len(twenty) / len(users):.1%}", five <= twenty)
```

```text
5.1% 19.6% True
```

Raising the percentage only adds users; nobody flips back. Including the release name means that the
same unlucky people aren't first every time.

### When the model changes

A new model is the largest change you can make to a prompt without touching it. Pin exact model
versions, so that it happens when *you* decide. When you upgrade, run all your cases on the new model
with the old prompt, then try *removing* instructions. Many were there to work around the old model's
habits, and some now do harm.

## What goes wrong

- **Overfitting.** The prompt names every tricky case from the test set, scores 100%, and is no
  better in production. Watch for prompts that grow with each round.
- **Judging by one example.** The demo that went wrong in front of the director isn't automatically
  your most important failure. Add it to the cases and look at the totals.
- **Tests that never fail.** At 100%, a test set has stopped teaching you. Add harder cases from
  production.
- **Changing two things.** A new model and a new prompt together, and the score drops. Which was it?
- **Prompts scattered through code**, built from fragments in five functions. Nobody can read them as
  the model does. Keep each in one place, and print the assembled result.

## When to do less

A prompt used once needs none of this. An internal tool for five people needs twenty cases and a file
in git. Add gates, canaries and optimizers as the cost of being wrong goes up.

## Check yourself

1. A prompt scores 92% and a new one scores 94% on the same 50 cases. Do you ship it?

   <details><summary>Answer</summary>

   You can't tell yet. The gap is one case. Look at which cases were fixed and broken: it could be
   one fixed and none broken, or five fixed and four broken, and the second should worry you. Either
   way it is weak evidence. Add cases, or ship only if the change is an improvement for other
   reasons, such as a shorter prompt.
   </details>

2. Why must the optimizer never see the validation examples?

   <details><summary>Answer</summary>

   It would write rules for those exact cases, and the validation score would then measure how well
   it memorised them. The score is only useful as an estimate for unseen inputs as long as the
   examples stay unseen.
   </details>

3. Your logs contain the prompt's version, but not the model's. Your provider alias points to "the
   latest" model. Quality drops on Wednesday with no deployment. What now?

   <details><summary>Answer</summary>

   The alias may have moved to a new model, and you can't confirm it from your logs. Check whether
   API responses reported a model name anywhere. Then pin an exact version, log it, and rerun your
   cases on both models.
   </details>

4. Twelve of twenty failures have the same cause, and one of the other eight upset a large customer.
   Which do you fix first?

   <details><summary>Answer</summary>

   It depends on what a failure costs, which the count ignores. If the single case is severe and
   could recur, fix it, but look for the general cause instead of adding that customer to the prompt.
   Weighting cases by severity makes this decision explicit.
   </details>

## Further reading

- [Large Language Models as Optimizers](https://arxiv.org/abs/2309.03409) (Yang et al., 2023), OPRO
- [DSPy](https://arxiv.org/abs/2310.03714) (Khattab et al., 2023)
- [GEPA](https://arxiv.org/abs/2507.19457) (Agrawal et al., 2025)
- [Prompt engineering guide](https://developers.openai.com/api/docs/guides/prompt-engineering), OpenAI, on versioning and pinning

**Next:** build it in [Lab 02: Prompt optimizer](../labs/lab02_prompt_optimizer/README.md), then take
the [quiz](../quiz.md)
