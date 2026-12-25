# Statistics for evals

## The problem

The old prompt passes 160 of 200 cases, 80%. The new one passes 168, 84%. Ship it?

You cannot tell from those two numbers. If you ran the *old* prompt a second time you might get 163, or
156. Teams that skip this question spend months shipping noise: each change looks like a small win, and
the product at the end is no better than at the start.

You need very little statistics to avoid that, and this lesson covers all of it. The only tools are a
mean, a square root and counting.

## The intuition: your score is one draw

Imagine all the questions that users could ever ask. Your system would pass some fraction of them, say
80%. You cannot measure that fraction. You take a sample of questions, and measure those. A different
sample would give a different score.

You can watch this happen. Here is a system whose true pass rate is exactly 80%, tested on eight different
random sets of 50 questions:

```python
import random

random.seed(1)
print([sum(random.random() < 0.8 for _ in range(50)) / 50 for _ in range(8)])
```

```text
[0.8, 0.8, 0.88, 0.8, 0.72, 0.74, 0.78, 0.84]
```

Nothing changed between those runs, and the scores range from 72% to 88%. If someone had been editing the
prompt in the meantime, they would have had a very exciting day.

The spread of scores that you would see over many samples is measured by the **standard error**. For a
pass rate `p` over `n` independent cases it is

```
SE = sqrt(p * (1 - p) / n)
```

With `p = 0.8` and `n = 50` that is 0.057, or 5.7 points. Most samples (about 95%) fall within two
standard errors of the truth, here between 69% and 91%. Note the square root: to halve the error you need
**four times** as many cases.

## Confidence intervals

Turn that around and you get a **confidence interval**: a range computed from your sample that, if you
repeated the whole procedure many times, would contain the true value 95% of the time.

The textbook version is `p ± 1.96 * SE`. It misbehaves for small samples and for rates close to 0% or
100%, which is where evals live. Pass 20 out of 20 and it says 100% ± 0, as if you had proved
perfection. The **Wilson interval** fixes that with a slightly longer formula:

```python
import math


def wilson(passed: int, total: int, z: float = 1.96) -> tuple[float, float]:
    p = passed / total
    denominator = 1 + z**2 / total
    centre = (p + z**2 / (2 * total)) / denominator
    margin = z * math.sqrt(p * (1 - p) / total + z**2 / (4 * total**2)) / denominator
    return max(0.0, centre - margin), min(1.0, centre + margin)


for passed, total in [(20, 20), (17, 20), (85, 100), (850, 1000)]:
    low, high = wilson(passed, total)
    print(f"{passed}/{total}: {passed / total:.0%}, 95% CI {low:.0%} to {high:.0%}")
```

```text
20/20: 100%, 95% CI 84% to 100%
17/20: 85%, 95% CI 64% to 95%
85/100: 85%, 95% CI 77% to 91%
850/1000: 85%, 95% CI 83% to 87%
```

Read the first line twice. A perfect score on 20 cases is compatible with a system that fails one time in
six. And 85% can mean "somewhere between 64% and 95%" or "83% to 87%", depending on `n`. A score without
its `n` is not information.

## Comparing two versions

Back to 160 against 168 out of 200. Do not compare the two intervals and look for overlap: that wastes the
best thing you have, which is that both versions answered **the same questions**.

Some questions are easy and both versions pass. Some are hard and both fail. Those tell you nothing about
the difference. Only the cases where the versions **disagree** do. A gain of 8 could come about in very
different ways:

- 12 fixed and 4 broken: 16 disagreements, 12 in favour of the new version
- 30 fixed and 22 broken: 52 disagreements, 30 in favour

For each case, take the difference: +1 if only the new version passes, -1 if only the old one does, 0
otherwise. Then compute the mean and the standard error of those differences. This is a **paired**
comparison:

```python
def paired(fixed: int, broken: int, total: int) -> tuple[float, float, float]:
    delta = (fixed - broken) / total
    variance = (fixed + broken - total * delta**2) / (total - 1)
    margin = 1.96 * math.sqrt(variance / total)
    return delta, delta - margin, delta + margin


for fixed, broken in [(12, 4), (30, 22)]:
    d, low, high = paired(fixed, broken, 200)
    print(f"fixed {fixed}, broke {broken}: {d:+.1%}, 95% CI {low:+.1%} to {high:+.1%}")
```

```text
fixed 12, broke 4: +4.0%, 95% CI +0.1% to +7.9%
fixed 30, broke 22: +4.0%, 95% CI -3.1% to +11.1%
```

The same 4 point gain. In the first situation the interval barely excludes zero: there is some evidence
of an improvement. In the second it runs from -3 to +11, and you know next to nothing.

There is an exact version of this idea that needs no approximation, and suits small numbers. If the two
versions were equally good, each disagreement would be a coin flip. How surprising is 12 heads out of 16?

```python
def sign_test(fixed: int, broken: int) -> float:
    n, k = fixed + broken, min(fixed, broken)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2**n)


for fixed, broken in [(12, 4), (30, 22), (5, 0), (6, 0)]:
    print(f"{fixed} against {broken}: p = {sign_test(fixed, broken):.3f}")
```

```text
12 against 4: p = 0.077
30 against 22: p = 0.332
5 against 0: p = 0.062
6 against 0: p = 0.031
```

The result is a **p-value**: the chance of a split at least this lopsided if nothing had really changed.
By convention, below 0.05 counts as significant. Two lessons here. The case of 12 against 4 is borderline:
the interval said yes, the exact test says not quite. When methods disagree like that, the honest summary is
"probably better, get more data". And a new version that fixes 5 cases and breaks none has *not* cleared the
bar. You need 6 to 0.

This test is known as McNemar's exact test, or the sign test.

## How many cases do you need?

Before you build a suite, ask what difference you need to detect. A **power calculation** estimates how
many cases you need to have a good chance (conventionally 80%) of seeing it:

```python
def cases_needed(delta: float, disagree: float) -> int:
    """delta: the gain to detect. disagree: the share of cases on which the versions differ."""
    return math.ceil((1.96 + 0.84) ** 2 * (disagree - delta**2) / delta**2)


for delta, disagree in [(0.10, 0.20), (0.05, 0.10), (0.02, 0.10), (0.02, 0.05)]:
    print(
        f"to see {delta:.0%} when {disagree:.0%} of cases differ: {cases_needed(delta, disagree)}"
    )
```

```text
to see 10% when 20% of cases differ: 149
to see 5% when 10% of cases differ: 306
to see 2% when 10% of cases differ: 1953
to see 2% when 5% of cases differ: 973
```

About 50 cases can show you a jump of 20 points, not a nudge. That is fine at the start, when changes are large. If you
have 200 cases and argue about 1 point differences, stop arguing.

What you can do when more cases are not available:

- **Run each case several times** and use the average. This removes the noise that comes from the model's
  randomness, though not the noise that comes from having few questions. After 3 to 5 trials the gain
  flattens out.
- **Make the cases harder.** Cases that every version passes carry no information.
- **Use a finer score**, for example 4 of 5 facts present, if the parts are meaningful.
- **Accept the uncertainty**, and use other reasons to decide. If the new version is also cheaper, "no
  evidence that it is worse" can be enough.

## Cases that belong together

The formulas assume that cases are independent. If you have 200 questions about 10 documents, they are not:
when the system misreads a document, twenty questions fail together. You have closer to 10 pieces of
evidence than 200.

The remedy is to compute the error over **groups**. The simplest way is to average within each document
first, and then treat the 10 averages as your data:

```python
import statistics

per_document = [1.0, 0.95, 1.0, 0.9, 1.0, 0.35, 0.95, 1.0, 0.4, 0.95]  # 20 questions each
mean = statistics.mean(per_document)
naive = math.sqrt(mean * (1 - mean) / 200)
grouped = statistics.stdev(per_document) / math.sqrt(len(per_document))
print(f"mean {mean:.1%}, naive SE {naive:.1%}, grouped SE {grouped:.1%}")
```

```text
mean 85.0%, naive SE 2.5%, grouped SE 8.0%
```

The honest error is more than three times as large as the naive one. The same applies to repeated trials:
100 cases with 5 trials are 100 pieces of evidence, not 500. Average the trials of a case first.

## Asking many questions

Try 20 prompt variants that are all exactly as good as the current one, and test each at the 0.05 level.
The chance that at least one looks significantly better is

```python
print(f"{1 - 0.95**20:.0%}")
```

```text
64%
```

You would then ship that one, with a chart. The same thing happens when you slice one result by 20 tags
and report the most interesting slice. Protection is simple. Decide in advance what you will look at.
Treat a surprise in a slice as an idea to test, not as a finding. And confirm a winner on cases that played
no part in choosing it, which is what the test set is for.

## Zero failures is not zero risk

You run 50 attacks against your agent, and none gets through. What is the real success rate of attacks? The
**rule of three** gives a quick upper bound: with 0 failures in `n` trials, the 95% upper limit is about
`3 / n`. Here that is 6%. To claim "below 0.1%" you need about 3,000 clean trials, and even then the claim
covers only attacks like the ones you tried. A person who adapts to your defence is not a random sample.

## A working procedure

1. Write down the decision, and the smallest difference that would change it.
2. Check that you have enough cases to see that difference. If you do not, change the plan now.
3. Run the baseline and the candidate on the same cases, in the same week, with the same graders.
4. Report the difference, its interval, and the lists of fixed and broken cases.
5. Read the broken ones. Twelve fixed and four broken is a good trade, unless one of the four sends money
   to the wrong person. No statistic knows that.

## When not to use any of this

If a change fixes 40 of 50 failing cases, you do not need a p-value. If one failure is unacceptable, you do
not need one either. Statistics help in the wide middle, where the effect is about as big as the noise.

## Check yourself

1. A vendor reports 92% against 90% for a competitor, on 100 questions. What do you say?
2. Why is comparing the same questions pair by pair better than comparing two independent samples?
3. You ran 40 cases with 25 trials each. A colleague writes "n = 1000". What is wrong?
4. How many cases would you need to halve the width of your confidence interval?

<details>
<summary>Answers</summary>

1. The standard error of each score is about 3 points, so a gap of 2 is well inside the noise. Ask for the
   per-question results and run a paired comparison, or ask for a larger test.
2. Question difficulty affects both versions in the same way and cancels out. What remains is the
   difference you care about. With independent samples, one version may simply have had easier questions.
3. The trials of one case are not independent evidence about new cases. There are 40 cases. The trials make
   each case's score more precise, and that is all they do.
4. Four times as many, because the width shrinks with the square root of `n`.

</details>

## Next

Finish [Lab 01](../labs/lab01_eval_harness/README.md), steps 5 to 7, then
[Lesson 6: Tracing and OpenTelemetry](06-tracing-and-opentelemetry.md)

## Further reading

- [Adding Error Bars to Evals](https://arxiv.org/abs/2411.00640), Evan Miller: standard errors, clustering,
  paired comparisons and power for language model evals, with the derivations.
