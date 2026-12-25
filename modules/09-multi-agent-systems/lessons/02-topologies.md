# 2. Topologies: supervisor, handoff, pipeline, blackboard

Once you have decided to use more than one agent, you must decide who talks to whom. That is the **topology**. It settles who holds the full picture, who speaks to the user, where a failure stops, and what you can run in
parallel. Four shapes cover nearly everything in production, and they combine.

```mermaid
flowchart TB
    subgraph Supervisor
      S[lead] --> W1[worker] & W2[worker] & W3[worker]
      W1 & W2 & W3 --> S
    end
    subgraph Handoff
      T[triage] --> B[billing]
      B <--> K[technical]
    end
    subgraph Pipeline
      P1[extract] --> P2[decide] --> P3[write]
    end
    subgraph Blackboard
      X1[agent] <--> BB[(shared board)]
      X2[agent] <--> BB
      X3[agent] <--> BB
    end
```

Two questions separate them. **Who decides what happens next**, and **who has the whole context?**

| | Next step decided by | Whole context held by | Runs in parallel | Typical use |
|---|---|---|---|---|
| Supervisor | the lead agent | the lead (as reports) | yes | research, analysis |
| Handoff | the agent now in charge | travels with the conversation | no | customer support |
| Pipeline | your code | nobody; each stage sees its input | across items | document processing |
| Blackboard | the state of the board | the board | yes | diagnosis, open-ended problems |

## Supervisor

A lead agent breaks the task down, gives each part to a worker, and writes the final answer from their reports. Workers never talk to each other or to the user.

Mechanically it is nothing new. **The lead is an ordinary agent whose only tool is `delegate`, and running that tool runs another agent.** Here is the core of what you will build in Lab 01:

```python
def run_worker(self, brief: Brief) -> Report:
    worker = self.workers[brief.worker]
    agent = Agent(self.worker_llm, system=worker.system, tools=worker.tools)
    try:
        result = agent.run(brief.render())
    except Exception as e:
        return Report(worker.name, brief, "failed", f"{type(e).__name__}: {e}")
    return Report(worker.name, brief, "ok", result.text, result.usage)
```

When the lead asks for three delegations in one turn, you run three of these in threads.

**Strengths.** One place to look when something goes wrong, one voice to the user, natural parallelism, and the lead's context stays small because it gets reports instead of raw material.

**Weaknesses.** The lead is a bottleneck and a single point of misunderstanding. Everything passes through its summaries, so a detail a worker thought unimportant is gone. And the quality of the whole system is limited by the quality of the briefs, which is the
subject of [lesson 3](03-communication-and-shared-state.md).

**Design decisions you cannot avoid:**

- *How many workers for which question?* Models are poor at judging this unaided. Put rules in the prompt. Anthropic's lead was told roughly: one agent and 3 to 10 tool calls for a simple fact, 2 to 4 subagents for a comparison, more than 10 only for complex research.
- *What is the ceiling?* A prompt is a request. Enforce a maximum number of delegations in code.
- *May workers delegate?* Start with no. A tree of depth two is already hard to trace.

## Handoff

One agent at a time talks to the user. When the request belongs elsewhere, that agent transfers the *conversation* and is out of the picture. It works like being passed to another department on the phone.

A handoff is also just a tool call. `transfer_to_billing` does no work. Your loop sees it and swaps the system prompt and tools for the next model call. You will build it in [Lab 02](../labs/lab02_handoffs/README.md), where the demo gives:

```
customer: Account C-77. I was charged twice this month.
billing: You were charged $40 twice on 3 June. I have flagged one for refund.
  path: triage -> billing

customer: Thanks. Also, my internet is not working.
technical: Your line has been down since 09:10. We expect it back by 14:00.
  path: billing -> technical
```

The second message went directly to billing, because the active agent is *state* that persists between messages. Billing recognised that it was the wrong department and passed it on.

**Strengths.** Each specialist has a short prompt and few tools. There is no middleman to pay for on every message. The user speaks directly to whoever can help.

**Weaknesses.** Nobody oversees the whole. Two agents can pass a customer back and forth forever, each correctly believing that the other should handle it. Put a limit on transfers per message, and define in code who may transfer to whom.

**Supervisor or handoff?** Ask who should speak to the user next. If the specialist's answer is an ingredient, use a supervisor. If the specialist takes over the relationship, use a handoff.

## Pipeline

Fixed stages, each doing one job and passing a result on. Your code decides the order. Many would call this a workflow with agents in it, and that is a compliment: it is the most predictable of the four.

```python
from pydantic import BaseModel

from aiprep import LLM, FakeLLM


class Facts(BaseModel):
    order_id: str
    problem: str
    amount: float


class Verdict(BaseModel):
    approved: bool
    reason: str


def pipeline(llm: LLM, letter: str) -> str:
    facts = llm.parse(letter, Facts, system="Extract the facts. Do not judge.")
    if facts.amount > 100:  # a gate between stages is ordinary code
        return f"{facts.order_id}: sent to a person, ${facts.amount:.2f} is above the limit"
    verdict = llm.parse(facts.model_dump_json(), Verdict, system="Apply the refund policy.")
    note = f"{facts.model_dump_json()}\n{verdict.model_dump_json()}"
    return llm.complete(note, system="Write a two-sentence reply.").text


llm = FakeLLM(
    [
        Facts(order_id="A-100", problem="crackling sound", amount=59),
        Verdict(approved=True, reason="5 days since delivery"),
        "Sorry about the crackling headphones. Your $59 is on its way.",
        Facts(order_id="A-200", problem="cracked screen", amount=1200),
    ]
)
print(pipeline(llm, "The headphones (A-100, $59) crackle."))
print(pipeline(llm, "My laptop A-200, $1,200, has a cracked screen."))
print("what the last stage saw:", llm.requests[2]["messages"][0].content)
```

```
Sorry about the crackling headphones. Your $59 is on its way.
A-200: sent to a person, $1200.00 is above the limit
what the last stage saw: {"order_id":"A-100","problem":"crackling sound","amount":59.0}
{"approved":true,"reason":"5 days since delivery"}
```

**Strengths.** Easy to test, since each stage has a typed input and output. Cheap, because each stage can use the smallest model that does its job. You can put checks between stages. Many items can flow through at once.

**Weaknesses.** Look at the last line of output. The writer never saw the customer's letter. If the customer was furious, the writer cannot know, because `Facts` has no field for it. **A pipeline loses whatever its types do not mention.** And an early mistake passes through
all later stages, unless one of them can check it.

## Blackboard

Agents do not address each other at all. They read and write a shared structure, the board, and each contributes when it sees something it can use. The idea comes from speech-understanding research in the 1970s, for problems where nobody knows in advance which step comes next.

The control logic is small. This version uses plain functions where a real system would run agents:

```python
from collections.abc import Callable
from dataclasses import dataclass, field


@dataclass
class Board:
    facts: dict[str, str] = field(default_factory=dict)
    log: list[str] = field(default_factory=list)

    def post(self, author: str, key: str, value: str) -> None:
        self.facts[key] = value
        self.log.append(f"{author} posted {key}: {value}")


@dataclass
class Source:
    name: str
    needs: set[str]
    gives: str
    work: Callable[[dict[str, str]], str]  # in a real system, an agent run

    def ready(self, board: Board) -> bool:
        return self.needs <= board.facts.keys() and self.gives not in board.facts


def solve(board: Board, sources: list[Source], goal: str, max_turns: int = 10) -> str:
    for _ in range(max_turns):
        if goal in board.facts:
            return board.facts[goal]
        source = next((s for s in sources if s.ready(board)), None)
        if source is None:
            raise RuntimeError(f"stuck: nobody can add to {sorted(board.facts)}")
        board.post(source.name, source.gives, source.work(board.facts))
    raise RuntimeError("out of turns")


sources = [
    Source("planner", {"cause", "impact"}, "plan", lambda f: f"roll back, then tell {f['impact']}"),
    Source("log reader", {"alert"}, "error", lambda f: "timeouts since 14:02"),
    Source("historian", {"error"}, "cause", lambda f: "config change at 14:00"),
    Source("analyst", {"error"}, "impact", lambda f: "312 customers"),
]
board = Board({"alert": "checkout is slow"})
print("plan:", solve(board, sources, goal="plan"))
print("\n".join(board.log))
```

```
plan: roll back, then tell 312 customers
log reader posted error: timeouts since 14:02
historian posted cause: config change at 14:00
analyst posted impact: 312 customers
planner posted plan: roll back, then tell 312 customers
```

The planner is listed first but acted last, because it needed facts that did not exist yet. Nobody wrote down the order.

**Strengths.** New agents join without changing the others. The board is a complete record. Work happens when it becomes possible. Recent research has revived the idea for language models: one 2025 study reports results competitive with other multi-agent designs, with fewer tokens.

**Weaknesses.** Deciding "can I contribute?" with a model for each agent on each turn is expensive. The board grows until it is the context problem you were trying to avoid. Two agents may write contradictory facts. And "are we done?" needs a real answer: here, a goal key and a limit on turns.

If you can write down `needs` and `gives` for each agent, as we just did, you have a dependency graph, and a graph engine such as LangGraph will run it with less ceremony. Use a true blackboard when you cannot.

## Combining them

Real systems nest. A support desk uses handoffs between specialists. The billing specialist runs a pipeline for refunds. The technical specialist acts as a supervisor when it has to query three systems at once. That is sound as long as each level has *one* clear shape. Trouble starts when agents may both delegate and hand off freely to anyone: a mesh in which nobody can say who
is responsible.

## Choosing

1. Can you write the steps down? **Pipeline.**
2. Does the user need to talk to different specialists? **Handoff.**
3. Is it one question with independent parts? **Supervisor.**
4. Can the order only be discovered along the way, with many contributors? **Blackboard**, after checking that a supervisor does not do it more simply.
5. None of these clearly? You probably want one agent.

## What goes wrong

**A supervisor in front of a chat.** Each user message costs a lead call, a worker call and another lead call to rephrase the worker's answer. If the lead only repeats what the worker said, use a handoff.

**A handoff that loses the point.** The customer explains everything to triage, and billing opens with "How can I help?" Either pass the conversation or require a summary.

**Pipeline stages without checks.** Five stages at 95% each give 77% overall. Lesson 5 returns to this.

**Agents as organisation chart.** Seven roles, three of which only forward messages. Delete any agent whose removal does not change your eval score.

## Check yourself

1. An insurance company receives claims by post. Each one is scanned, classified, checked against the policy and answered. Which topology?

<details><summary>Answer</summary>

A pipeline. The stages and order are known, each has a typed result, and thousands of items can run in parallel. Add gates that send doubtful cases to a person.
</details>

2. In the supervisor design, a worker finds a surprising fact outside its brief. What happens to it, and how could you change that?

<details><summary>Answer</summary>

It is lost unless the worker mentions it. Ask for an "anything unexpected" field in the report format. The lead can then decide to follow it up.
</details>

3. Why does the handoff topology need a limit on transfers even if every agent is individually correct?

<details><summary>Answer</summary>

Billing may be right that a fault caused the wrong charge and technical may be right that a refund is billing's job. Each transfer is locally reasonable, and together they loop. Only something outside the agents can see the pattern.
</details>

4. In the blackboard example, remove the analyst. What happens, and is that good behaviour?

<details><summary>Answer</summary>

The log reader and historian post their facts; then nobody is ready, and `solve` raises "stuck", listing what is known. That is good: it fails quickly with a useful message instead of using up its turns or inventing an impact.
</details>

**Next:** [Communication and shared state](03-communication-and-shared-state.md), or start [Lab 01](../labs/lab01_supervisor/README.md)

## Further reading

- [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents), for the workflow versions of these patterns
- [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system), a supervisor in production
- [Exploring advanced LLM multi-agent systems based on blackboard architecture](https://arxiv.org/abs/2507.01701)
