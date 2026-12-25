# 5. Failure modes and cost

A multi-agent system fails in all the ways a single agent does, plus several new ones, and it charges you for each attempt. This lesson gives you a vocabulary for the failures, the arithmetic behind them, and a method for deciding whether the team earns its keep.

## How often do they fail?

In 2025 a group at Berkeley and elsewhere asked *Why Do Multi-Agent LLM Systems Fail?* They collected more than 1,600 traces from seven frameworks and built a taxonomy called **MAST**: 14 failure modes in three groups. On the open-source systems they tested, failure rates ran from 41% to 86.7%. The systems and models are from
that time and the benchmarks differ, so do not quote the rates as today's. The *kinds* of failure have aged well.

| Group | Examples | Usual cause |
|---|---|---|
| **System design** | ignores the task's requirements; repeats steps (15.7% of failures); does not recognise that it is finished (12.4%) | vague briefs, no stop condition, no limits |
| **Misalignment between agents** | does not ask when something is unclear; withholds information; ignores another's input; drifts from the task | free-form messages, missing context |
| **Task verification** | stops too early; does not check, or checks badly | nobody is responsible for "is this right?" |

Their most useful conclusion is that these are mostly *organisational* failures. A stronger model does not fix a missing stop condition.

### Reading a trace for these

When a run goes wrong, go through it in this order:

1. **The brief.** Could a stranger have done this job? If not, stop here. This is the most common cause.
2. **The report.** Did the worker know something it did not say, or say something it did not know?
3. **The lead.** Did the final answer use the reports? Check each claim against one.
4. **The end.** Why did it stop? "Finished", "ran out of budget" and "gave up" look alike in the final text.

This only works if the traces of all agents are joined. Give each run an id, pass it to every worker, and record who started whom. [Module 10](../../10-evals-and-observability/README.md) shows how.

## Errors multiply

If each of ten handovers is right 95% of the time, and one wrong step spoils the result, the chain succeeds 60% of the time.

```python
print(f"{'steps':>6}{'no checks':>11}{'with checks':>13}")
for steps in (1, 3, 5, 10, 20):
    p = 0.95  # chance that one handover is right
    caught = 0.8  # chance that a check notices a wrong one, which is then redone once
    checked = p + (1 - p) * caught * p
    print(f"{steps:>6}{p**steps:>11.0%}{checked**steps:>13.0%}")
```

```
 steps  no checks  with checks
     1        95%          99%
     3        86%          96%
     5        77%          94%
    10        60%          89%
    20        36%          79%
```

The model is crude. It assumes that errors are independent and that checks never reject good work. But it shows where to spend effort. Going from 5 steps to 3 costs nothing and gains nine points. Adding a check at each step gains more than any plausible improvement in the model.

What counts as a check? In order of preference: code that verifies (does the total match the ledger? do the tests pass?), a schema, a second model with a *specific* question and access to evidence, and last, "please review this". The final one is nearly worthless.

## Do more opinions help?

A popular idea is to ask several agents the same question and combine the answers. There are two versions:

- **Voting**: each answers alone, and the majority wins. Known as self-consistency when it is one model sampled several times.
- **Debate**: each answers, reads the others' answers, revises, and repeats until they agree.

Debate feels more intelligent. In [Lab 03](../labs/lab03_agent_debate/README.md) you build both and measure. The lab uses **simulated** solvers, each right 60% of the time alone, because then we control *why* they are wrong. The numbers show how the methods behave under stated assumptions. They are not a benchmark of real models.

```
setting               method     accuracy  calls  tokens  per correct
independent errors    single          62%    1.0      49           80
independent errors    vote x5         92%    5.0     245          268
independent errors    debate x5       84%   12.8    1413         1692
shared errors         single          62%    1.0      49           80
shared errors         vote x5         70%    5.0     245          347
shared errors         debate x5       66%   12.4    1361         2046
peers who can verify  single          62%    1.0      49           80
peers who can verify  vote x5         70%    5.0     245          347
peers who can verify  debate x5       99%   10.9    1125         1136
```

Three lessons:

**Independent errors: voting is great.** Wrong answers scatter and right ones coincide. Debate does *worse* than voting and costs over five times as much. Solvers tend to follow the crowd, so after one round they are no longer independent.

**Shared errors: nothing helps much.** If all solvers fall into the same trap, the majority is wrong too. Five copies of one model with one prompt share many of their errors. That is the realistic case, and it is why voting disappoints in practice.

**Verifiable answers: debate wins.** If a solver can recognise a mistake when it is pointed out, reading the others' reasoning is valuable. One correct argument can turn the group. This applies to arithmetic, code and proofs, and hardly to matters of taste or unknown facts.

Published results agree in outline. The [original debate paper](https://arxiv.org/abs/2305.14325) reported better reasoning and factuality. A [later comparison](https://arxiv.org/abs/2311.17371) found that debate does not reliably beat self-consistency and similar methods, and is sensitive to its settings. A [2025 evaluation](https://arxiv.org/abs/2502.08788) of five debate methods on nine benchmarks found that they often lose to simple baselines
while using more computation, and that mixing *different* models helped consistently. That last point is what the simulation predicts: different models share fewer errors.

So before using either, ask **why would the extra opinions be independent, or able to check each other?** If you have no answer, spend the tokens on better context or a real verification tool.

## What it costs

Three costs, and only the first is on the invoice.

### Tokens

Published figures from Anthropic's system: agents use around 4 times the tokens of a chat, multi-agent systems around 15 times. The number to track is not cost per run but **cost per correct result**, the last column above. A single solver costs 80 tokens per correct answer and a debate 1,692. Whether 84% instead of 62% is worth twenty times as much per correct answer depends on what a wrong answer costs you, and that is a business question
you can now ask with numbers.

Three measures that help:

- **Smaller models for workers.** Extraction and search often do not need the best model. The lead, who plans and judges, does. Test it; do not assume it.
- **Shared prompt prefixes.** Workers with the same system prompt and tools can share a [prompt cache](../../12-production/README.md).
- **Effort rules and hard caps.** Tell the lead how many workers suit which question, then enforce a ceiling in code. If workers can fail and be retried, count failed attempts against it. They cost tokens too.

### Latency

Parallel work takes as long as its slowest member. With five workers, one slow one delays everyone, and the more workers you have, the likelier it is that one is slow. Set a deadline per worker, and let the lead write the answer with what has arrived, saying what is missing.

Parallelism has another limit: your provider's rate limit. Ten workers starting together may hit it at once, retry together and hit it again. Cap concurrency (`max_parallel` in Lab 01) and add random delay to retries.

### People

More prompts to maintain, more evals to write, longer traces to read at 3 a.m. No table shows this, and it is often the largest of the three.

## Containing failures

What a system needs before it meets real users, most of which you build in Lab 01:

| Mechanism | Stops |
|---|---|
| Maximum steps per agent | a worker stuck in a loop |
| Maximum delegations per run, enforced in code | fifty subagents for a simple question |
| Maximum handoffs per message | ping-pong |
| Token or money budget for the *whole team* | many small agents, each within its own limit |
| Deadline per worker | one slow worker holding up all |
| Failures returned as reports | one crash ending the run |
| Distinct "incomplete" outcome | an unfinished answer that looks finished |
| Only one agent, or none, that can act on the world | duplicate or contradictory actions |

Look at the fourth line. Limits per agent do not add up to a limit for the system. Six workers with 20 steps each are 120 model calls.

### Degrade, do not collapse

Decide in advance what happens when part of the team fails. For research: answer with a clear gap ("I could not verify delivery records"). For anything that changes the world: stop, keep what was done, and tell a person. The worst option is the default one, where the lead does not mention the failure and writes a confident answer from two of three reports.

## Did the team earn its place?

Run this experiment before you launch, and again when a new model arrives:

1. Take 30 or more real tasks with outcomes you can judge.
2. Baseline: one agent, all the tools, a good prompt, and **the same token budget** as the team.
3. Team: as designed.
4. Record accuracy, tokens, latency, and cost per correct result.
5. **Ablate.** Remove one agent at a time. If the score does not change, neither should your payroll.

Step 2 is where wishful thinking hides. If a single agent with 15 times the budget, or five samples and a vote, matches the team, you did not need a team. You needed more tokens.

Better models move this line. A split you needed because of last year's context limits may now be pure overhead, so keep the single-agent baseline alive in your evals.

## When not to use many agents: a summary

- One agent already does the job.
- The parts depend on each other, or all need the same context.
- You cannot say how a wrong result would be noticed.
- The value of a task does not cover several times its present cost.
- Nobody has time to read the traces.

## Check yourself

1. Your pipeline has six stages at 97% each. What is the overall success rate if any error is fatal, and what two changes would you consider first?

<details><summary>Answer</summary>

0.97^6 is about 83%. First remove or merge stages, which costs nothing. Then add checks with a retry after the stages that fail most, preferably checks in code.
</details>

2. Five copies of the same model with the same prompt vote 5 to 0 for an answer. How confident should you be?

<details><summary>Answer</summary>

Less than it looks. If the errors are shared, unanimity shows that the model is *consistent*, not that it is right. It means more if the solvers differ in model, prompt or evidence, or if something checks the answer.
</details>

3. In the "peers who can verify" setting, why does voting not improve while debate does?

<details><summary>Answer</summary>

Voters never see each other's reasoning, so their ability to verify is unused. Only debate puts a correct argument in front of a solver who can recognise it.
</details>

4. Each of your eight workers has a limit of $0.25. Finance asks for the maximum cost of a run. What do you say?

<details><summary>Answer</summary>

Not $2.00 yet. Add the lead, and multiply by how often the lead may start each worker, retries included. If there is no cap on delegations there is no maximum. Enforce a budget for the run and give them that number.
</details>

**Next:** [Lab 03: does debate beat voting?](../labs/lab03_agent_debate/README.md), then the [quiz](../quiz.md)

## Further reading

- [Why do multi-agent LLM systems fail?](https://arxiv.org/abs/2503.13657) (MAST)
- [Improving factuality and reasoning through multiagent debate](https://arxiv.org/abs/2305.14325)
- [Should we be going MAD?](https://arxiv.org/abs/2311.17371)
- [Stop overvaluing multi-agent debate](https://arxiv.org/abs/2502.08788)
- [Self-consistency improves chain of thought reasoning](https://arxiv.org/abs/2203.11171)
