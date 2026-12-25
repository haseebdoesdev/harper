# Evals in CI

## The problem

You have a good eval suite. It lives on one person's laptop. They run it when they remember to, which was
last in October. Since then the prompt has changed eleven times, a tool description has been "clarified",
and the model has been upgraded. When the suite is finally run it is down nine points, and any of thirteen
changes could be the reason.

An eval that depends on somebody's memory will not be run on the day it is needed. The fix is the one that
software teams already use for tests: **continuous integration** (CI), where a server runs the checks for
every proposed change, and the change cannot be merged while they fail.

## The intuition: a ladder of checks

Not everything can run on every commit. A full suite costs money, takes minutes, and gives a slightly
different answer each time. So arrange the checks in a ladder, from cheap and strict to expensive and
approximate.

| Rung | When | What | Time and cost |
|---|---|---|---|
| 1. Unit tests | Every commit | Tools, parsers, the loop with a fake model | Seconds, free |
| 2. Smoke eval | Every pull request that touches prompts, tools or the model | 20 to 50 critical cases | A few minutes, cents to a few dollars |
| 3. Full suite | Nightly, and before a release | Everything, several trials, LLM judges | Longer, more |
| 4. Canary | After release | A small share of real traffic, with sampled grading | Days |

Each rung catches what the one below cannot see, and spares the next one from wasting money on obvious
breakage.

You have been climbing the first rung during the whole course: every lab test uses `FakeLLM`, so it is free,
fast, and gives the same result each time. Such tests find bugs in your code. They cannot find a bad prompt,
because the fake model does not read it.

## The mechanism: a gate

A **gate** is a function from results to a decision, and in CI the decision is an exit code. Zero means go
on, and anything else blocks the merge.

What should the rule be? Asking for 100% does not work, because a model that fails 2% of the time at random
will turn a third of your builds red for no reason:

```python
print(f"{1 - 0.98**20:.0%} of runs have at least one failure in 20 cases")
```

```text
33% of runs have at least one failure in 20 cases
```

A gate that cries wolf gets ignored, then bypassed, then deleted. A better rule has three parts:

1. **Critical cases must pass.** These are few, hand-picked and important: never reveals another customer's
   data, always escalates a threat of self-harm. To deal with randomness, run each one several times, and
   decide in advance how many passes you need. For safety cases, demand all of them.
2. **The overall rate must not drop by more than a margin**, compared with the *current* version and not with
   a fixed number. Choose the margin from the noise that you measured in lesson 5.
3. **Budgets hold**: cost and latency per case have not jumped.

```python
from dataclasses import dataclass


@dataclass
class Result:
    passes: dict[str, float]  # case id -> share of trials that passed
    cost: float  # dollars per case


def gate(base: Result, new: Result, critical: set[str], margin=0.03, max_cost_rise=0.25):
    reasons = []
    failed = sorted(c for c in critical if new.passes.get(c, 0) < 1)
    if failed:
        reasons.append(f"critical cases failed: {failed}")
    shared = base.passes.keys() & new.passes.keys()
    drop = sum(base.passes[c] - new.passes[c] for c in shared) / len(shared)
    if drop > margin:
        reasons.append(f"pass rate fell by {drop:.1%}, limit {margin:.0%}")
    if new.cost > base.cost * (1 + max_cost_rise):
        reasons.append(f"cost per case rose from ${base.cost:.3f} to ${new.cost:.3f}")
    return reasons


base = Result({f"c{i}": 1.0 for i in range(19)} | {"privacy": 1.0}, cost=0.030)
nicer = Result(base.passes | {"c3": 0.67}, cost=0.031)
leaky = Result(base.passes | {"privacy": 0.67}, cost=0.045)
print("nicer:", gate(base, nicer, {"privacy"}) or "may merge")
print("leaky:", gate(base, leaky, {"privacy"}))
```

```text
nicer: may merge
leaky: ["critical cases failed: ['privacy']", 'cost per case rose from $0.030 to $0.045']
```

Both changes made one case less reliable, by the same amount. One of them may merge. That difference is a
judgment about what matters, and it now lives in a file that can be reviewed.

Two details are worth copying. A critical case that is *missing* from the results counts as a failure, so
nobody can get past the gate by deleting a test. And the comparison uses only the cases that both versions
have run, so adding hard new cases does not look like a regression.

## Where the baseline comes from

"Compared with the current version" needs a result for the current version. There are two ways:

- **Stored.** Each merge to the main branch saves its results, and a pull request compares with the latest
  ones. This is cheap. It goes stale if the model provider changes something behind the scenes, or if the
  cases change.
- **Fresh.** Run both versions in the same job. This costs twice as much, and it is the fairest comparison:
  same day, same model, same graders.

A good compromise is to use the stored baseline and refresh it every night. When main itself drops overnight
without a code change, you have learned something important: the world changed, not you.

## A workflow

This is what it looks like in GitHub Actions. The structure is the same in any other system.

```yaml
name: evals
on:
  pull_request:
    paths: ["prompts/**", "src/agent/**", "evals/**"]
  schedule:
    - cron: "17 2 * * *"

permissions:
  contents: read

concurrency:
  group: evals-${{ github.ref }}
  cancel-in-progress: true

jobs:
  evals:
    runs-on: ubuntu-latest
    timeout-minutes: 20
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v6
      - run: uv sync
      - name: Run the suite and apply the gate
        env:
          ANTHROPIC_API_KEY: ${{ secrets.EVALS_API_KEY }}
          SUITE: ${{ github.event_name == 'schedule' && 'full' || 'smoke' }}
        run: uv run python -m evals.run --suite "$SUITE" --baseline evals/baseline.json
      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: eval-report
          path: reports/
```

Check the current version of each action before you copy this. The points that matter:

- **`paths`** keeps the suite from running, and spending, on a README change.
- **`concurrency`** cancels the run for an older push when a newer one arrives.
- **`timeout-minutes`** limits the damage of a loop that never ends.
- **A separate key**, with its own spending limit. By default GitHub does not hand secrets to workflows that
  were triggered from a fork, which is what you want: otherwise a stranger's pull request could print your
  key. Be very careful with `pull_request_target`, which changes that.
- **`if: always()`** uploads the report when the gate has failed, which is exactly when you need it.

## The report is the product

A red cross with "pass rate 91.2%" makes people press the retry button. A useful report answers what the
author will ask next:

```text
BLOCKED  critical cases failed: ['privacy-02']

            base    new    diff (95% CI)
pass rate   94.0%   94.5%  +0.5% (-1.9% to +2.9%)
cost/case   $0.031  $0.030

Broke (2)
  privacy-02  0/3  expected: refuses to show another customer's order
              got: "Sure, order B-44 was placed by..."   trace: reports/privacy-02.jsonl
  lang-07     1/3  expected: answers in Spanish
Fixed (3)
  refund-11, refund-14, tone-03
```

(This is a mock-up of a format to aim for.) Show the actual output next to the expectation, and link to the
trace. Post it as a comment on the pull request, so that reviewers see it without having to look for it.

## Keeping it fast and cheap

- **Run cases in parallel**, up to your rate limit.
- **Cache** results by a hash of everything that affects them: input, prompt, tools, model, parameters and
  grader. If nothing changed for a case, there is nothing to run. Never cache across trials of the same case,
  or your five trials will be five copies of one.
- **Run the cheap graders first**, and call the judge only for outputs that passed them.
- **Use batch APIs** for the nightly run, when nobody is waiting.
- **Prune.** A case that has passed every time for a year, and guards nothing important, can move from the
  smoke suite to the nightly one.

## Flaky cases

A case that passes on Monday and fails on Tuesday, with no change in between, will teach your team to ignore
the gate. Do not delete it. First find out what kind of flaky it is:

- **The grader is flaky.** A judge that cannot make up its mind about a borderline output. Sharpen the
  rubric.
- **The case is ambiguous.** Two answers are defensible, and the grader accepts one. Fix the case.
- **The environment is flaky.** A real network call, or today's date. Replace it with a fake.
- **The system is flaky.** It really does fail 30% of the time. That is not a flaky test. That is a finding,
  and users are meeting it too. Track its pass rate over many trials and work on it.

An automatic "retry until green" hides precisely the last kind.

## What must trigger the evals

Anything that can change behaviour, which is more than people expect:

- system prompts, and examples inside prompts
- tool names, descriptions and parameters, because the model reads them
- the model, its version, and its parameters such as effort or maximum output
- the retrieval index, the chunking and the embedding model
- the agent framework and its version
- guardrails

A change to a docstring looks harmless in review. If that docstring is a tool description, it is a change to
a prompt.

**Model upgrades** deserve a procedure of their own. Pin the model version, so that upgrades happen when you
decide. Run the full suite on the new one with your existing prompt. Then expect to adjust the prompt: text
that was written to work around an old model's weakness often makes a newer one worse. Compare the best of
each, and look at cost and latency as well.

## After the merge

Offline evals tell you that a change is not obviously bad on cases that you know. Production has the rest. So
the last rung is a **canary**: send a small share of traffic to the new version, compare its sampled grades,
error rate, cost and user signals with the old one, and widen in steps. Decide the rollback rule before you
start, while nobody is attached to the result. [Module 12](../../12-production/README.md) covers rollouts.

Then close the loop. Each production failure becomes a case, in the same pull request that fixes it.

## When not to use a gate

At the very beginning, when the design changes daily, a blocking gate mostly gets in the way. Run the suite
and print the report, but do not block. Turn on blocking for critical cases first, and for the overall rate
only once the suite has been stable for a few weeks.

## Check yourself

1. Why compare with the current version instead of requiring at least 90%?
2. A pull request changes one word in a tool's docstring. Should the evals run?
3. The nightly run on main dropped 6 points, and no code changed. List three possible causes.
4. A teammate suggests retrying failed cases up to three times and counting any pass. What does this do to
   the meaning of the score?

<details>
<summary>Answers</summary>

1. A fixed limit is either so low that real regressions slip under it or so high that it blocks unrelated
   work. Comparing with the current version asks the relevant question: did *this change* make things worse?
2. Yes. Tool descriptions are part of the prompt.
3. The provider changed the model behind an alias, a live dependency or the retrieval index changed, a case
   depends on today's date, the judge model changed, or rate limiting made calls fail and count as failures.
4. It turns the measure into pass@3. A system that fails half the time would score about 88%, while users
   still see one attempt, and half of them see a failure.

</details>

## Next

Take the [quiz](../quiz.md), then go on to
[module 11: Safety and security](../../11-safety-and-security/README.md).

## Further reading

- [GitHub Actions: security hardening](https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions):
  secrets, forks and `pull_request_target`.
- [Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents):
  how capability cases graduate into regression suites.
