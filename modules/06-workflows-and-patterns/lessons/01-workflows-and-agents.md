# Lesson 1: Workflows and agents

## The problem

A company wants to process supplier invoices: read the PDF, check it against the purchase order, and
file it or flag it. One engineer builds an agent with five tools and a prompt that explains the
process. It works in the demo. In production it sometimes files before checking, occasionally checks
twice, costs a different amount each time, and nobody can say in advance what it will do.

The process has the same three steps every time. There was never a decision for the agent to make about
*what to do next*, so giving it that decision added only risk.

Another engineer builds a coding assistant as a fixed pipeline: read the issue, edit one file, run the
tests. It fails on most real issues, because the number of files, the order, and what to do when a test
fails cannot be known in advance.

Both chose a tool that did not match the shape of the work. This lesson is about seeing that shape.

## The distinction: who decides the next step?

Anthropic's *Building effective agents* draws a line that has become standard vocabulary:

- In a **workflow**, code decides what happens next. Models do the work inside steps, but the path is
  written in advance.
- In an **agent**, the model decides what happens next, by choosing tools in a loop until it judges
  the task done.

It is a spectrum. As you move down this table, the model controls more and you can predict less:

| | Shape | The model decides | You can bound in advance |
|---|---|---|---|
| 1 | Single call | The text | Everything |
| 2 | Chain | Content of each step | Number of calls, order |
| 3 | Router | Which of N known paths | The set of paths |
| 4 | Parallel | Content, several at a time | Number of calls |
| 5 | Orchestrator-workers | *What the tasks are* | Maximum tasks |
| 6 | Evaluator loop | When the work is good enough | Maximum rounds |
| 7 | Agent | Every step | Maximum steps, allowed tools |

The building block for all of them is the *augmented LLM*: a call with whatever retrieval, tools and
memory it needs. You built those in modules 03 to 05. This module arranges them.

## The same task, three ways

Take "summarise this week's customer complaints and propose a fix for the most common one".

**One call.** Paste the complaints and ask for both. If they fit in the prompt and the answer is good
enough, you are finished. Many projects skip this attempt, and it should be the baseline that everything
else has to beat.

**A workflow.** Code loads the complaints, labels each with a small model in parallel, *counts* the
labels in Python, and passes the top group to a larger model for a proposal. Every run has the same shape.
Counting is done by something that can count.

```python
labels = await asyncio.gather(*(classify(c) for c in complaints))  # fragment
top, n = Counter(labels).most_common(1)[0]
proposal = propose_fix([c for c, label in zip(complaints, labels) if label == top])
```

**An agent.** Give it tools to query the complaints database, read the product docs and search past
incidents. It might notice that complaints began on Tuesday, look up Tuesday's release, and find the
cause. No fixed pipeline would have done that. It might also spend forty calls on a coincidence.

The workflow answers the question you asked, reliably. The agent can answer one you had not thought of,
sometimes. Which is worth more depends on the job.

## Why control matters: errors compound

Suppose each step in a process succeeds with probability *p*, a failure is never noticed, and one bad step
spoils the result. Then *n* steps succeed with probability pⁿ:

```python
for p in (0.90, 0.95, 0.99):
    print(p, [round(p**n, 2) for n in (1, 5, 10, 20)])
```

```text
0.9 [0.9, 0.59, 0.35, 0.12]
0.95 [0.95, 0.77, 0.6, 0.36]
0.99 [0.99, 0.95, 0.9, 0.82]
```

At 95% per step, a ten-step process works 60% of the time. The model is crude, since real errors are not
independent and agents do notice and fix some of their own. But it shows the three levers you have:

1. **Fewer steps.** Remove any that code can do. Ten steps at 95% beat twenty.
2. **Better steps.** Going from 95% to 99% lifts ten steps from 60% to 90%. Narrow prompts are easier to
   get right than broad ones, which is the argument for chains and routers.
3. **Notice failures.** The formula assumes a bad step goes unseen. A check between steps (a schema, a
   test, a rule) that catches an error and retries changes *p* for that step. If a 95% step is checked
   perfectly and retried once, it fails only when both tries fail: 0.05 × 0.05, so it succeeds 99.75% of
   the time, and ten such steps succeed 97.5% of the time.

The third lever is the most powerful, and both workflows and agents can use it. An agent that can run
the tests has a check. An agent that writes a report and judges it "looks good" does not.

## How to choose

Ask these questions in order and stop at the first that settles it.

```mermaid
flowchart TD
    A{Does one good prompt solve it?} -- yes --> S[Single call]
    A -- no --> B{Can you write down the steps?}
    B -- yes --> W[Workflow: chain, route, parallel]
    B -- "the steps, but not how many or which" --> O[Orchestrator-workers]
    B -- no --> C{Can mistakes be detected and undone?}
    C -- yes --> G[Agent]
    C -- no --> H[Agent proposes, a person approves]
```

**Can you write down the steps?** Try it. Take ten real examples and write what you would do for each. If
the ten lists are the same, that is a workflow. If they share an outline but differ in number, that is an
orchestrator. If each depends on what the previous step revealed, that is an agent.

**Can mistakes be detected?** Coding agents work well largely because compilers and tests say no. Where
nothing pushes back, autonomy produces confident errors.

**Is it worth the cost?** Anthropic reported in 2025 that its agents used about four times the tokens of a
chat, and its multi-agent systems about fifteen times. The value of the outcome has to cover that.

## Mixing them is normal

Production systems are rarely one pure shape. Common combinations:

- **A workflow with one agentic step.** Code receives the ticket, looks up the customer and applies policy.
  Only "investigate the technical problem" is an agent, with read-only tools and a step limit.
- **An agent whose tools are workflows.** The model decides *whether* to issue a refund. The
  `issue_refund` tool is a fixed sequence of checks it cannot reorder.
- **A router in front of everything.** Eighty percent of requests take cheap, predictable paths, and the
  rest go to an agent.

The principle in all three: **give the model the decisions that need judgment, and keep the rest in code.**
Policy, arithmetic, permissions, ordering that must never vary, and anything an auditor will ask about
belong in code.

## What goes wrong

**Starting with the agent.** It demonstrates well and hides its costs until it has users. Start at the top
of the table and move down when you have evidence, such as a set of failing examples that the simpler
version cannot handle.

**A workflow that pretends to be flexible.** Signs: a chain with eleven `if` branches, or a new branch for
every bug report. The task has outgrown its fixed path. Let a model choose.

**An agent that pretends to be a workflow.** Signs: a prompt saying "ALWAYS do step 1, then ALWAYS step 2,
NEVER skip step 3". You are writing a program in English and hoping. Write it in Python.

**Frameworks before understanding.** Every pattern in this module is a few dozen lines of plain code. Build
them once by hand, and you can judge what a framework adds
([module 08](../../08-agent-frameworks/README.md)).

**No baseline.** "The multi-step version feels better" is not evidence. Score the single call and the
workflow on the same examples ([module 10](../../10-evals-and-observability/README.md)). Models improve
quickly, and a pipeline built around last year's weaknesses may now be worse than one prompt.

## Check yourself

1. "Translate the document, then check that no paragraph is missing, then format it as HTML." Which shape,
   and which step should not use a model?
2. Your ten-step pipeline has 97% steps. About how often does it succeed, and what would you change first?
3. A prompt contains "always call `check_policy` before `send_reply`". What is the more reliable design?
4. Why are coding tasks friendlier to agents than, say, writing legal advice?

<details>
<summary>Answers</summary>

1. A chain. Counting paragraphs is code. Formatting may be too, if the structure is regular.
2. 0.97¹⁰ ≈ 74%. Add a check with a retry to the weakest step, or remove steps that code can do.
3. Make it impossible to skip: call `check_policy` inside the `send_reply` tool, or have code run both in
   order. A rule in a prompt is a request, not a guarantee.
4. They have fast, objective feedback (compilers, tests) and mistakes can be reverted. With legal advice,
   errors are hard to detect automatically and may do harm before anyone notices.

</details>

Next: [Lesson 2: Chaining and routing](02-chaining-and-routing.md)

## Further reading

- [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents), the source
  of the vocabulary used in this module
- [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system),
  the source of the token figures
