# 4. CrewAI

CrewAI describes agents the way you would describe a team: each has a role, a goal and a backstory, and they work
through a list of tasks. It is the quickest of these frameworks to sketch an idea in. It is also the one that writes the
most prompt text on your behalf, so this lesson spends as much time on what it sends as on what you type.

This lesson has no lab, because CrewAI's dependencies conflict with the rest of the course (it pins version 1 of the `mcp`
package). It runs well in its own environment. From the lab folder, which has `refund_desk.py`:

```bash
cd modules/08-agent-frameworks/labs/lab01_openai_agents
uv run --no-project --python 3.12 --with crewai python crew.py
```

`--no-project` tells `uv` to ignore the course's environment. Everything below was run against `crewai` 1.15.54 (December
2026). CrewAI collects anonymous telemetry unless you set `CREWAI_DISABLE_TELEMETRY=true`.

## The pieces

| Piece | What it is |
|---|---|
| `Agent` | `role`, `goal`, `backstory`, plus `tools`, an `llm` and limits such as `max_iter` (default 25) |
| `Task` | A `description` and an `expected_output`, given to an agent; optionally a typed result, a guardrail, or human input |
| `Crew` | Agents plus tasks plus a `process` |
| `Process.sequential` | Tasks run in order, each seeing earlier outputs |
| `Process.hierarchical` | A manager model assigns the work |
| `Flow` | Event-driven Python: you control the order, and crews can be steps |

The central split is between Crews and Flows. **Crews let models decide; Flows let you decide.** They are the "team" and
"graph" shapes from lesson 1 in one package.

## The refund desk as a crew

Save this as `crew.py`. The scripted model replaces a real one so that it runs offline.

```python
import os

os.environ["CREWAI_DISABLE_TELEMETRY"] = "true"

from crewai import Agent, BaseLLM, Crew, Process, Task
from crewai.tools import tool
from refund_desk import POLICY, Decision, RefundDesk

desk = RefundDesk()


@tool
def get_order(order_id: str) -> str:
    """Look up an order's item, total and days since delivery."""
    return desk.get_order(order_id).model_dump_json()


@tool
def issue_refund(order_id: str, amount: float) -> str:
    """Send money back to the customer. This cannot be undone."""
    return desk.issue_refund(order_id, amount)


class ScriptedLLM(BaseLLM):
    """Replies from a list and records what it was sent."""

    script: list = []
    seen: list = []

    def call(self, messages, *args, **kwargs):
        self.seen.append(messages)
        return self.script.pop(0)

    def supports_function_calling(self):
        return False


llm = ScriptedLLM(
    model="scripted",
    script=[
        'Thought: look it up\nAction: get_order\nAction Input: {"order_id": "A-100"}',
        "Thought: within the window\nAction: issue_refund\n"
        'Action Input: {"order_id": "A-100", "amount": 59}',
        'Thought: done\nFinal Answer: {"order_id": "A-100", "action": "refunded", '
        '"amount": 59, "message": "On its way."}',
    ],
)
clerk = Agent(
    role="Refund clerk",
    goal="Resolve refund requests within policy",
    backstory=POLICY,
    tools=[get_order, issue_refund],
    llm=llm,
    max_iter=8,
    allow_delegation=False,
)
decide = Task(
    description="Resolve this request: {message}",
    expected_output="The decision",
    agent=clerk,
    output_pydantic=Decision,
)
crew = Crew(agents=[clerk], tasks=[decide], process=Process.sequential)
result = crew.kickoff(inputs={"message": "Refund A-100, the headphones crackle."})

print(repr(result.pydantic))
print("ledger:", desk.refunds)
print(llm.seen[0][0]["content"])
```

The first two lines of output are what you would hope for:

```
Decision(order_id='A-100', action='refunded', amount=59.0, message='On its way.')
ledger: {'A-100': 59.0}
```

`{message}` in the description is filled from `inputs`. `output_pydantic` gives you a typed result, as in the other
frameworks. With a real model, pass `llm="provider/model"` instead of the scripted one.

## What it actually sent

The third print shows the system prompt. Condensed:

```
You are Refund clerk. <your backstory>
Your personal goal is: Resolve refund requests within policy
You ONLY have access to the following tools, and should NEVER make up tools that are not listed here:
...
IMPORTANT: Use the following format in your response:
Thought: you should always think about what to do
Action: the action to take, only one name of [get_order, issue_refund] ...
Action Input: the input to the action, just a simple JSON object ...
Observation: the result of the action
```

and the user message ends with:

```
Begin! This is VERY important to you, use the tools available and give your best Final Answer, your job depends on it!
```

Three things to take from this.

**It is ReAct.** Our scripted model said it has no native function calling, so CrewAI fell back to the text protocol you
built in [module 03](../../03-tools-and-agent-loop/README.md): the model writes `Action:` and the framework parses it. With a
model that supports tool calling it uses that instead. The same crew therefore sends *different prompts to different models*,
which matters when you compare models or upgrade.

**Your prompt is a small part of the whole.** Our policy is 218 characters. The first request totalled 2,981.

**It keeps talking.** After each tool result, the framework added a user message beginning "Analyze the tool result. If
requirements are met, provide the Final Answer". Your trace will contain instructions you did not write, and sometimes they
explain behaviour that puzzled you, such as an agent that stops one step early.

None of this is a reason to avoid CrewAI. It *is* a reason to print the messages before you tune anything. Otherwise you may
spend an afternoon rewording a backstory to counteract a sentence you have never seen.

### Do roles and backstories work?

Telling a model it is "a senior refund specialist with twenty years of experience" mostly affects tone. What helps is the
content: the policy, the steps, the format, an example. Put facts in the backstory, not a biography. The test is simple.
Delete a sentence, run your evals, and if nothing changes leave it out.

## Several agents

Add agents and tasks and connect them with `context`, which passes one task's output into another:

```python
research = Task(
    description="List the facts in: {message}", expected_output="Bullets", agent=analyst
)
decide = Task(
    description="Decide the case", expected_output="A decision", agent=clerk, context=[research]
)
crew = Crew(agents=[analyst, clerk], tasks=[research, decide], process=Process.sequential)
```

With `Process.hierarchical` you also give a `manager_llm`, and a manager agent decides who does what. Each step up in autonomy
adds model calls, and a request that one agent answers in three calls can take a crew ten or more. Whether that buys
anything is a question for measurement, and [module 09](../../09-multi-agent-systems/README.md) shows how to ask it. Our refund
desk needs one agent. Splitting it into an "intake specialist", a "policy analyst" and a "refund executor" would triple the
cost to do the same job.

## Flows: when you know the order

The refund process *is* known. So the honest CrewAI design is a Flow, with a model only where language is involved:

```python
import os

os.environ["CREWAI_DISABLE_TELEMETRY"] = "true"

from crewai.flow.flow import Flow, listen, or_, router, start
from pydantic import BaseModel
from refund_desk import APPROVAL_LIMIT, RefundDesk

desk = RefundDesk()


class Case(BaseModel):
    order_id: str = ""
    status: str = ""


class RefundFlow(Flow[Case]):
    @start()
    def look_up(self):
        return desk.get_order(self.state.order_id)

    @router(look_up)
    def check_policy(self, order):
        if order.days_since_delivery > 30:
            return "too_old"
        return "over_limit" if order.total > APPROVAL_LIMIT else "within_limit"

    @listen("within_limit")
    def pay(self):
        order = desk.get_order(self.state.order_id)
        self.state.status = desk.issue_refund(order.id, order.total)

    @listen("too_old")
    def deny(self):
        self.state.status = "denied: outside the return window"

    @listen("over_limit")
    def escalate(self):
        self.state.status = "waiting for a supervisor"

    @listen(or_(pay, deny, escalate))
    def finish(self):
        return self.state.status


for order_id in ("A-100", "A-200", "A-300"):
    flow = RefundFlow(suppress_flow_events=True)
    print(order_id, "->", flow.kickoff(inputs={"order_id": order_id}))
```

```
A-100 -> refunded 59.00 for A-100
A-200 -> waiting for a supervisor
A-300 -> denied: outside the return window
```

Compare it with the LangGraph version. The state is a typed object, a router chooses the branch, and each step is a function.
The difference is how steps are joined. LangGraph has explicit edges declared in one place. Here, each method declares what it
*listens to*, and the graph emerges. That is pleasant for small flows; in large ones you have to read every decorator to know
what follows what.

In a real system, one of those methods would call a crew or a single model, for example to extract the order number or write the
reply. That is the recommended shape: **a deterministic flow with small pockets of autonomy**.

For a person's decision, CrewAI offers `human_input=True` on a task, a `human_feedback` decorator for flows, and tools marked as
requiring approval. Check how each behaves in a server before relying on it: `human_input` was designed around a prompt in a
terminal. We did not test pausing a CrewAI flow and resuming it in another process.

## What goes wrong

**Naming a handler after its event.** We first wrote `def too_old(self)` under `@listen("too_old")`. CrewAI refused to build the
flow, because finishing a method emits an event with the method's name, so it would have triggered itself forever. Name events
after situations (`too_old`) and methods after actions (`deny`).

**Runaway loops.** `max_iter` is 25 by default. An agent stuck on a failing tool makes 25 paid calls before it gives up. Set it to
something close to what the task needs.

**Overwritten output.** Passing work between agents as prose loses facts at each step. Use `output_pydantic` for anything a later
step depends on.

**Dependencies.** 89 packages, and strict version pins on common ones such as `openai` and `mcp`. Give CrewAI its own service or
virtual environment instead of adding it to an existing application.

**Blaming the model.** When a crew behaves strangely, look at the messages first. The cause is often in text the framework added.

## When to use it

Good fits: prototypes, internal tools, content pipelines (research, draft, edit) where the roles are natural and a mistake is cheap,
and teams that benefit from describing work in prose.

Poor fits: high-volume request paths where every token counts, processes with strict ordering (unless you use only Flows), and
applications with tight dependency constraints.

## Check yourself

1. The same crew behaves well on one model and badly on another. Apart from model quality, what difference in the request could
   explain it?

<details><summary>Answer</summary>

One may support native tool calling and the other may be driven by the ReAct text format, so the prompts differ, as do the parsing
failures. Log the messages for both and compare them before drawing conclusions.
</details>

2. Why does the module implement the refund desk as a Flow when the Crew version also worked?

<details><summary>Answer</summary>

The order of steps and the limits are business rules known in advance. The Flow guarantees them, costs no tokens and is testable without a
model. The crew follows them only as long as the model does.
</details>

3. You have three agents in sequence: extract, decide, write. The final letter states the wrong amount. How would you find out which agent
   introduced it, and how would you prevent it?

<details><summary>Answer</summary>

Inspect each task's output in order and find the first wrong one. To prevent it, give the first two typed outputs, so the amount travels as a
number and not as prose, and have code insert the amount in the letter or check it afterwards.
</details>

4. A teammate wants a "quality assurance manager" agent that reviews the clerk's decisions. What would you ask?

<details><summary>Answer</summary>

Which errors does it catch that code could not? Policy checks belong in code. If the review is about tone or judgment, measure how often it changes
an outcome for the better, and what it costs per case.
</details>

**Next:** [Pydantic AI, Google ADK and the Claude Agent SDK](05-pydantic-ai-adk-claude.md)

## Further reading

- [CrewAI introduction](https://docs.crewai.com/en/introduction)
- [CrewAI Flows](https://docs.crewai.com/en/concepts/flows)
