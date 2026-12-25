# 1. When many agents beat one

Multi-agent systems are the most over-prescribed idea in AI engineering. They are also, for some problems, clearly
better than anything a single agent can do. This lesson is about telling the two situations apart before you build,
using arithmetic and published evidence instead of taste.

## What we are comparing

A **multi-agent system** is one where several model-driven loops, each with its own context, work on one task. The word
that matters is *context*. Two agents with the same model and the same tools differ only in what they have read and what
they were told.

That gives a useful definition of what you are buying. **Splitting an agent is a way to split a context window.** You are
not adding intelligence. There is no "expert in finance" to hire: the model knows the same things whether you call it an analyst or
a poet. If you keep that in mind, most of the decisions below follow.

Some things that look like multi-agent systems are not, and are usually better:

| It looks like | It is | Where you met it |
|---|---|---|
| A chain of three prompts | A workflow | [Module 06](../../06-workflows-and-patterns/README.md) |
| A router choosing one of five prompts | A workflow | Module 06 |
| One agent with 12 tools | A single agent | [Module 03](../../03-tools-and-agent-loop/README.md) |
| A model call that grades another's answer | Evaluator-optimizer | Module 06 |

## Four good reasons

### 1. The material does not fit, or crowds out the task

A model reading 40 documents carries all of them in every later call. An agent loop resends its history, so tokens grow with the
*square* of the number of steps. Give four workers ten documents each, have them return summaries, and no context ever holds more than a
quarter. We can calculate it:

```python
def loop_tokens(start: int, steps: int, per_step: int) -> int:
    """Input tokens for a loop that resends its growing history on every call."""
    return sum(start + i * per_step for i in range(steps + 1))


def team_tokens(workers: int, steps: int, per_step: int, start=1_500, report=500) -> int:
    lead = start + (start + workers * report)  # one call to delegate, one to write up
    return lead + workers * loop_tokens(start, steps, per_step)


print(f"{'sources':>8}{'one agent':>12}{'team of 4':>12}{'largest context, one / team':>32}")
for sources in (4, 12, 40):
    one = loop_tokens(1_500, sources, 3_000)
    team = team_tokens(4, sources // 4, 3_000)
    big = 1_500 + sources * 3_000, 1_500 + sources // 4 * 3_000
    print(f"{sources:>8}{one:>12,}{team:>12,}{big[0]:>20,} / {big[1]:,}")
```

```
 sources   one agent   team of 4     largest context, one / team
       4      37,500      29,000              13,500 / 4,500
      12     253,500     101,000              37,500 / 10,500
      40   2,521,500     731,000             121,500 / 31,500
```

This may surprise you, since multi-agent systems have a reputation for being expensive. The table assumes both designs read *the same 40
documents*. In practice they do not. A team given freedom explores more, overlaps, and asks follow-up questions, which is where the reputation comes from. The
arithmetic also ignores prompt caching, which makes the single agent's repeated history much cheaper. So read it narrowly: **splitting can save tokens when the
work is fixed. It costs more when the work expands to fill the team.**

The second column is the more reliable benefit. Models use information less well as the context fills with material that does not matter to the
current step. A worker that sees 31,500 relevant tokens has an easier job than one digging through 121,500.

### 2. The parts are independent, and time matters

Five searches that do not depend on each other can run at the same time. Tokens are the same; the wait is that of the slowest one. This is the most
solid reason of all, because it needs no assumptions about quality.

It has a cheaper version. A single agent can request several *tool calls* in one turn, and your loop can run those in parallel. If each subtask is one
call, you do not need agents.

### 3. The parts need different permissions

An agent that reads untrusted web pages should not also hold the key to your payment system. If a page contains hidden instructions, the damage is limited to
what that agent can do. Splitting by *privilege* gives you a real security boundary, provided the results that cross it are treated as data.
[Module 11](../../11-safety-and-security/README.md) develops this.

### 4. Different people own the parts

If another company, or another department, runs an agent for its own system, you will talk to it as a separate agent whether or not that is optimal. That is an
organisational boundary, and [lesson 4](04-a2a.md) covers the protocol for it.

## Bad reasons

- **"It mirrors our team."** Companies have a planner, a writer and a reviewer because a person can do only so much. A model has no such limit within one
  context. Every handover you add loses information.
- **"Specialists are better."** Different *instructions, tools or knowledge* make a specialist. A different job title does not.
- **"One agent got confused."** Look at why. Forty overlapping tools or a rambling prompt will confuse several agents as well. Fixing the tools is usually a day's work.
- **"It demos well."** Agents chatting to each other look alive. The user sees the answer, the wait and the bill.

## What the evidence says

Three sources, which only seem to contradict each other.

**Anthropic's research system** (June 2025). A lead agent with parallel subagents outperformed a single agent by 90.2% on their internal research evaluation. It also used about
**15 times** the tokens of a chat, where a single agent uses about 4 times. In their analysis of one browsing benchmark, token usage by itself explained 80% of the difference in performance.
Much of the benefit, in other words, came from *spending more tokens, spread over more context windows*. They name poor fits too: tasks where every agent needs the same context, tasks with many dependencies, and most coding.

**Cognition's "Don't Build Multi-Agents"** (June 2025). The makers of a coding agent argue the opposite for their domain. Their example: ask two subagents to build parts of a Flappy Bird clone. One makes a
background that looks like Super Mario, and the other makes a bird that does not fit. Each did a reasonable job. Neither knew what the other assumed. Their principle is worth memorising: *actions
carry implicit decisions, and conflicting decisions carry bad results.*

**"Towards a Science of Scaling Agent Systems"** (arXiv 2512.08296, December 2025). A controlled comparison of 260 configurations, one single-agent and four multi-agent designs, with the same tools and prompts. Relative to a single
agent, results ranged from **+80.8%** on financial reasoning that splits into parts to **−70.0%** on sequential planning. Coordination gave diminishing returns once the single agent was already good.

Put together, they say one thing. *Reading in parallel works; writing in parallel is dangerous.* Research subagents each gather facts, and facts add up. Coding subagents each make decisions, and
decisions clash.

## A decision procedure

```mermaid
flowchart TD
    A[Measure one good agent] --> B{Good enough?}
    B -- yes --> Z[Stop]
    B -- no --> C{Why does it fail?}
    C -- bad tools or prompt --> D[Fix those] --> A
    C -- too much material,<br/>or too slow --> E{Do the parts need<br/>each other's results?}
    C -- needs separate permissions --> G[Split by privilege]
    E -- rarely --> F[Split: supervisor and workers]
    E -- constantly --> H[Keep one agent,<br/>improve memory and compaction]
```

The first box is the one people skip. Without a measured baseline you cannot know whether the team is better. And the baseline must be a *good* single agent: the same model, all the tools, and a
comparable token budget. Comparing a tuned team with a neglected single agent is the most common flaw in published claims, and in internal ones.

### A worked example

*"Compare three CRM vendors on price, security and integrations, and recommend one."*

- Baseline: one agent with search. Suppose it reads 30 pages, takes nine minutes, and by the third vendor forgets details of the first.
- Independent parts? Yes. Vendors do not depend on each other. So split **by vendor**, or **by question**?
- By vendor, each worker returns the same fields for one vendor, which is easy to merge into a table. By question, each worker compares all three on one topic, which is better for judging trade-offs but reads each vendor's site three times.
- Choose by vendor, with a fixed result format, and let the lead ask one follow-up if a field is missing.

*"Refactor our payment module and update the tests."* The parts are not independent: tests depend on the new interfaces, which depend on decisions made while refactoring. One agent. It may use a subagent to *search* the codebase
and report where a function is used, since that is reading.

## What goes wrong

**Splitting too finely.** Every boundary has a cost: a brief to write, a report to read, facts lost in between. A subtask worth delegating takes many steps and returns a small result. Anthropic reported early versions that
spawned 50 subagents for simple queries. If the brief is longer than the work, do it yourself.

**No accounting.** The lead agent's token count looks modest because the workers' usage is recorded elsewhere. Count the whole team, always. In [Lab 01](../labs/lab01_supervisor/README.md) the supervisor uses 522 tokens and the team 1,039.

## Check yourself

1. A colleague proposes "a researcher agent, a writer agent and an editor agent" for weekly blog posts. What would you suggest first?

<details><summary>Answer</summary>

One agent, or a three-step workflow, measured on real posts. The steps are sequential and each needs the full context of the previous one, so nothing runs in parallel and information is lost at each boundary. A separate *research* step may be worth it if it reads a lot
and returns a short summary.
</details>

2. The table shows a team of four using 71% fewer tokens on 40 sources, yet Anthropic reports multi-agent systems use far more. How can both be right?

<details><summary>Answer</summary>

The table fixes the work and ignores caching. Real teams do more work: more searches, overlap, longer explorations. And the 15× figure compares with ordinary *chat*, not with a single agent reading the same sources.
</details>

3. Which of these splits is safest, and why: (a) three agents each editing a section of one contract; (b) three agents each summarising a different precedent for one author?

<details><summary>Answer</summary>

(b). They read, and their outputs add up. In (a) each makes choices of wording and definitions that the others do not see, and the sections may contradict each other.
</details>

4. Your single agent scores 94% on your evals. Someone wants to try five agents. What does the research suggest?

<details><summary>Answer</summary>

Expect little. Coordination has diminishing returns when the single agent is already strong. Study the failing 6% first. If they share a cause, fix that.
</details>

**Next:** [Topologies](02-topologies.md)

## Further reading

- [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system), Anthropic
- [Don't build multi-agents](https://cognition.com/blog/dont-build-multi-agents), Cognition
- [Towards a science of scaling agent systems](https://arxiv.org/abs/2512.08296)
