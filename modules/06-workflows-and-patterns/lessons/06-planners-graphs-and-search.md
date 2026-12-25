# Lesson 6: Planners, graphs and tree search

## The problem

The agent loop from [module 03](../../03-tools-and-agent-loop/README.md) thinks one step ahead: look at the situation, choose an action, look again. For many tasks this is
exactly right. It has three weaknesses:

- **It can lose the thread.** After 25 steps of detail, nothing in the loop asks whether the whole is still on course.
- **It is sequential.** Unless the model requests several tools at once, independent steps wait for each other, with a model call in between.
- **It commits.** Having gone down one path, it rarely returns to a fork and tries the other.

Three patterns address these, one each: **planning ahead**, **plans as graphs**, and **search**. Each costs more than the last, and you will need them in that order of frequency.

## Plan-and-execute

Split the thinking in two. A *planner* writes the steps. An *executor* carries them out one by one. After each step, or when something surprising happens, a *replanner* looks at the
results and adjusts the remaining steps.

```mermaid
flowchart LR
    G[Goal] --> P[Plan] --> X[Execute next step] --> R{Replan?}
    R -- continue --> X
    R -- change remaining steps --> P
    R -- goal reached --> D[Answer]
```

The idea appears in prompting research as *Plan-and-Solve*, which asked models to devise a plan before carrying it out, and reported consistent gains over plain "think step by step" on
ten datasets, largely by reducing skipped steps. In an agent, a plan brings more practical benefits:

- **People can read it.** Show the plan before anything happens, and a user can correct a misunderstanding for the price of one call.
- **It anchors a long run.** After a compaction ([module 05](../../05-memory-and-state/README.md)), the plan with its ticked-off items is the best summary there is.
- **The steps can use cheaper models**, since the hard decisions were made during planning.

### When to replan

A plan is a guess made with the least information you will ever have. Following it blindly is the classic failure: step 1 finds that the customer does not exist, and step 4 emails them
anyway. Replanning after *every* step costs a call each time and tends to rewrite plans that were fine.

A practical middle way is to have each step report a status, and to replan when it is not "done as expected":

```python
from typing import Literal

from pydantic import BaseModel, Field


class StepReport(BaseModel):
    result: str
    status: Literal["done", "failed", "surprise"] = Field(
        description="surprise: it worked, but the result makes a later step wrong or unnecessary"
    )
```

Limit the number of replans in code, just as you limit steps. Give the replanner the goal, the completed steps *with results*, and the remaining ones, and ask it to change only what
is left. Finished work is history.

### The lightweight version

Many current agents do not have a separate planner at all. They get a to-do list tool: the model writes its plan as a list, and ticks items off or edits it as it works. The plan stays
visible near the end of the context, where the model pays attention to it. For a single agent on one task this gives most of the benefit with almost no machinery. Try it first.

## Plans as graphs

A list says "first A, then B, then C". Often the truth is "C needs A and B, which do not need each other". A **directed acyclic graph** (DAG) says exactly that: tasks are nodes, arrows are
dependencies, and *acyclic* means that nothing ends up waiting for itself.

```mermaid
flowchart LR
    F[flights 8s] --> B[budget 3s]
    H[hotels 5s] --> B
    B --> I[itinerary 6s]
    W[weather 1s] --> I
```

Python's standard library can order one for you:

```python
from graphlib import TopologicalSorter


def waves(graph):
    """Group tasks into rounds that could run at the same time."""
    sorter = TopologicalSorter(graph)
    sorter.prepare()
    while sorter.is_active():
        ready = sorter.get_ready()
        yield sorted(ready)
        sorter.done(*ready)


graph = {
    "flights": [],
    "hotels": [],
    "weather": [],
    "budget": ["flights", "hotels"],
    "itinerary": ["budget", "weather"],
}
print(list(waves(graph)))

seconds = {"flights": 8, "hotels": 5, "weather": 1, "budget": 3, "itinerary": 6}


def finish(task):
    return seconds[task] + max((finish(d) for d in graph[task]), default=0)


print("one at a time:", sum(seconds.values()), "s; as a DAG:", max(map(finish, graph)), "s")
```

```text
[['flights', 'hotels', 'weather'], ['budget'], ['itinerary']]
one at a time: 23 s; as a DAG: 17 s
```

The 17 seconds come from the longest path, flights → budget → itinerary (8 + 3 + 6), called the **critical path**. Only shortening *that* path helps. Making the hotel search twice as fast
changes nothing.

`prepare()` raises `CycleError` if there is a cycle, so `graphlib` can also validate a plan. Rounds are the simplest way to run one, but they make each task wait for its whole round. Lab 2
starts every task as soon as its own dependencies finish, which is never slower.

*LLMCompiler* applies this to tool calls: a planner writes a graph of calls in which later ones refer to earlier results, and an executor runs whatever is ready. Its authors reported up to 3.7 times
lower latency and up to 6.7 times lower cost than ReAct. The cost falls because the model is not called between tools to say "and now the next one". The limitation is the same as for every plan made
in advance: it works when the calls can be foreseen. If the second call depends on *understanding* the first result, you need the loop.

A graph can also be written by *you* and not by a model. That is what frameworks such as LangGraph offer: nodes, edges and conditional edges, including loops, so these are not strictly DAGs
([module 08](../../08-agent-frameworks/README.md)).

## Tree search

Now the third weakness: commitment. In some problems an early choice looks fine and turns out to be a dead end much later. People handle this by considering several options, dropping the poor ones and
going back when stuck. *Tree of Thoughts* does the same with a model:

1. **Expand:** propose several next steps from the current state.
2. **Evaluate:** judge how promising each resulting state is.
3. **Select:** keep the best few, and repeat from there.

Keeping the best *k* at each level is called **beam search**, and *k* is the width. A width of 1 is greedy: always take what looks best now.

The paper's best-known example is the Game of 24: combine four numbers with + − × ÷ to make 24. GPT-4 with chain-of-thought prompting solved 4% of the puzzles, and Tree of Thoughts 74%. Here is the
algorithm on the numbers 4, 9, 10, 13. To keep it runnable offline, ordinary code proposes the steps, and a rough heuristic stands in for asking the model "can these numbers still reach 24?".

```python
from fractions import Fraction
from itertools import permutations


def expand(state):
    """Every state one step away. A state is (numbers left, steps so far)."""
    numbers, steps = state
    for i, j in permutations(range(len(numbers)), 2):
        a, b = numbers[i], numbers[j]
        rest = [n for k, n in enumerate(numbers) if k not in (i, j)]
        options = [("+", a + b), ("*", a * b)] if i < j else []
        options.append(("-", a - b))
        if b:
            options.append(("/", a / b))
        for op, value in options:
            yield (tuple(sorted([*rest, value])), [*steps, f"{a} {op} {b} = {value}"])


def promise(state):
    """Stands in for asking a model 'can these still reach 24?'. Lower is better."""
    numbers, _ = state
    if len(numbers) == 1:
        return abs(numbers[0] - 24)
    return min(promise(s) for s in expand(state)) if len(numbers) == 2 else abs(sum(numbers) - 24)


def beam_search(numbers, width):
    beam, looked_at = [(tuple(map(Fraction, numbers)), [])], 0
    while len(beam[0][0]) > 1:
        children = {s[0]: s for state in beam for s in expand(state)}.values()
        looked_at += len(children)
        beam = sorted(children, key=promise)[:width]
    solved = beam[0][0][0] == 24
    return solved, looked_at, beam[0][1]


for width in (1, 5, 20):
    solved, looked_at, steps = beam_search([4, 9, 10, 13], width)
    print(f"width {width:>2}: solved={solved} after judging {looked_at} states  {steps}")
```

```text
width  1: solved=False after judging 60 states  ['10 / 4 = 5/2', '5/2 + 9 = 23/2', '23/2 + 13 = 49/2']
width  5: solved=False after judging 142 states  ['10 / 4 = 5/2', '9 + 13 = 22', '5/2 + 22 = 49/2']
width 20: solved=True after judging 364 states  ['4 - 10 = -6', '9 - 13 = -4', '-6 * -4 = 24']
```

Greedy search picks 10 / 4 because 2.5 + 9 + 13 = 24.5 looks tantalisingly close. It ends at 24.5. The solution starts with 4 − 10 = −6, which looks terrible at that point. Only the wide beam keeps it alive
long enough to pay off.

Look at the price too: 364 states judged. If each judgment were a model call, one small puzzle would take hundreds of calls. (Judging several states per call reduces that.) And everything depends on the evaluator.
If it cannot tell good states from bad, a wider beam only delays the failure.

### Where search earns its place

You need all of these: early choices matter and are hard to undo, partial results can be judged fairly reliably, states can be copied, and the answer is worth many calls. Mathematical proofs, difficult algorithms and some
scheduling problems qualify. Actions in the real world usually do not, because you cannot un-send an email in order to explore the other branch.

Reasoning models change the balance. They explore and backtrack inside a single call, which covers much of what tree search was invented for. Before you build a search, try a reasoning model at high effort on your hard cases. What
often remains useful is the simplest form: generate *n* complete solutions in parallel, run a real check such as tests on each, and keep one that passes.

## Choosing among the patterns in this module

| If... | Use | Main cost |
|---|---|---|
| The steps are always the same | Chain (Lesson 2) | Latency of each step |
| Inputs fall into clear kinds | Router (2) | Misrouting |
| Parts are independent and known | Sectioning (3) | Combining the results |
| One answer is too unreliable, and answers can be compared | Voting (3) | N times the tokens |
| Parts depend on the input | Orchestrator-workers (4) | Bad plans, lost context |
| Quality can be judged and improved | Evaluator loop (5) | 2 calls per round |
| The run is long, or people must approve it first | Plan-and-execute | Stale plans |
| Many foreseeable tool calls with dependencies | DAG | Inflexible |
| Early mistakes are fatal and states can be judged | Tree search | Very many calls |
| The next step depends on what was just found | Agent loop | Hard to predict |

They combine. A coding agent (loop) may keep a to-do list (plan), run tests after each change (evaluator) and send file searches to helpers (workers). Add each piece because an evaluation showed that you need it, and
remove it when a newer model no longer does.

## Check yourself

1. Your plan-and-execute agent emails customers who turned out not to exist. What is missing?
2. In the travel graph, you can halve the time of one task. Which one do you choose, and what is the new total?
3. Why is running tests a better evaluator for best-of-n than asking a model which solution looks best?
4. A colleague proposes tree search for a customer support bot. Give two objections.

<details>
<summary>Answers</summary>

1. Replanning after a surprise. Each step should report whether the remaining plan still makes sense, and the `send_email` tool should check its own precondition as well.
2. Flights (8 to 4). The critical path becomes hotels → budget → itinerary: 5 + 3 + 6 = 14 seconds. Halving the itinerary (6 to 3) also gives 14. Gains stop where another path becomes the longest.
3. Tests check behaviour and give the same answer every time. A model judges appearance, and has biases about length and style.
4. Support actions cannot be undone, so branches cannot be explored for real, and the customer is waiting while hundreds of calls run. There is also no dependable way to score a half-finished conversation.

</details>

Next: the [quiz](../quiz.md), then [Module 07: MCP](../../07-mcp/README.md)

## Further reading

- [Plan-and-Solve Prompting](https://arxiv.org/abs/2305.04091) (Wang et al.)
- [An LLM Compiler for Parallel Function Calling](https://arxiv.org/abs/2312.04511) (Kim et al.)
- [Tree of Thoughts](https://arxiv.org/abs/2305.10601) (Yao et al.)
