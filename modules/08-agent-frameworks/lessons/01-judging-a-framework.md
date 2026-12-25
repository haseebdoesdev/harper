# 1. How to judge a framework

By now you have written an agent loop (module 03), given it memory and checkpoints (module 05),
and wired it to tools over MCP (module 07). You know what an agent is made of. This lesson is about
deciding when to let someone else's code hold those parts together, and how to tell a framework that
helps from one that only looks like it does.

## The problem

Every framework's home page shows an agent in ten lines. Yours took a hundred. The ten-line version
looks like an obvious win until something goes wrong in production and you find yourself asking:

- What exactly was sent to the model on step 4?
- Why did the tool run twice?
- Where do I put the check that a supervisor approved this?
- The process restarted. Where is the conversation?

A framework is a good choice when it makes these questions easier to answer than your own code would.
It is a poor choice when it hides them. The ten lines tell you nothing about either.

## The refund desk

To compare frameworks fairly you need one problem, small enough to hold in your head and awkward
enough to be realistic. This module uses the same one throughout:

> A customer writes in asking for their money back. The agent looks up the order, applies the policy,
> and refunds it or refuses. Refunds above $100 need a person's approval.

| Order | Item | Total | Delivered | Correct outcome |
|---|---|---|---|---|
| A-100 | headphones | $59 | 5 days ago | refunded without asking anyone |
| A-200 | laptop | $1,200 | 5 days ago | paused; refunded only if a person says yes |
| A-300 | kettle | $35 | 60 days ago | denied: outside the 30-day window |

It contains the things that separate frameworks in practice: a read-only tool, a tool that moves money,
a rule that must hold whatever the model says, a pause for a human, and a typed result for the rest of
your system.

The rules live in [`refund_desk.py`](../labs/lab01_openai_agents/refund_desk.py), which has no AI in
it. `RefundDesk.issue_refund` refuses a late order, a duplicate or an excessive amount by raising
`ValueError`. Keep that shape in mind. **The money is protected by ordinary code, so no choice of
framework can make it unsafe.** Everything else in this module is about convenience and visibility.

### The baseline: no framework

Here is the desk on the loop you already understand:

```python
from refund_desk import APPROVAL_LIMIT, POLICY, RefundDesk

from aiprep import Agent, FakeLLM, ToolCall, call, tool

desk = RefundDesk()


@tool
def get_order(order_id: str) -> str:
    """Look up an order's item, total and days since delivery."""
    return desk.get_order(order_id).model_dump_json()


@tool
def issue_refund(order_id: str, amount: float) -> str:
    """Send money back to the customer. This cannot be undone."""
    return desk.issue_refund(order_id, amount)


def approve(c: ToolCall) -> str | None:
    if c.name == "issue_refund" and c.args["amount"] > APPROVAL_LIMIT:
        return "a supervisor must approve this"
    return None


llm = FakeLLM(
    [
        call("get_order", order_id="A-200"),
        call("issue_refund", order_id="A-200", amount=1200),
        "I have asked a supervisor to approve your $1,200 refund.",
    ]
)
agent = Agent(llm, system=POLICY, tools=[get_order, issue_refund], approve=approve)
result = agent.run("My laptop, order A-200, arrived cracked. I want my money back.")
for m in result.messages[1:]:
    print(f"{m.role:9} {m.content or m.tool_calls}")
print("ledger:", desk.refunds)
```

```
assistant [ToolCall(name='get_order', args={'order_id': 'A-200'}, id='call_1')]
tool      {"id":"A-200","item":"laptop","total":1200.0,"days_since_delivery":5}
assistant [ToolCall(name='issue_refund', args={'order_id': 'A-200', 'amount': 1200}, id='call_2')]
tool      Denied: a supervisor must approve this
assistant I have asked a supervisor to approve your $1,200 refund.
ledger: {}
```

Short, and every step is visible. Now look at what it does *not* do. `approve` must answer
immediately. If the supervisor is at lunch, the only options are to block the process or deny the
call. To do this properly you need to stop the loop, save the transcript and the pending call, give the
thread back, and continue from that exact point when the answer arrives, perhaps in another process.

You could write that; [module 05](../../05-memory-and-state/README.md) did. Then you would want
streaming, then tracing that your operations team can read, then a second model provider. **A framework
is worth having when it already does the next three things on that list, in a way you can accept.**

## What frameworks actually give you

Marketing pages list dozens of features. They fall into six groups:

| Layer | What it does | Hard to write yourself? |
|---|---|---|
| Model access | One interface over several providers | Easy to start, tedious to keep current |
| Tool plumbing | Functions to schemas, argument validation, error handling | No, you built it in module 03 |
| The loop | Call, run tools, repeat, stop | No |
| Structured results | Typed output, validation, retry with feedback | Moderate |
| State and durability | Save, resume, pause for a person, replay | **Yes.** Most of the subtle bugs live here |
| Observability | Traces, token accounting, integrations | Moderate |

The top rows are what demos show. The bottom rows are why teams adopt frameworks and stay with them. If
you are choosing one for the first three rows, you are taking on a dependency to save about a hundred
lines.

## Three shapes

The frameworks in this module differ less in features than in *what they think an agent is*.

```mermaid
flowchart LR
    A["Agent as a loop<br/>OpenAI Agents SDK, Pydantic AI,<br/>Claude Agent SDK"]
    B["Agent as a graph<br/>LangGraph, ADK Workflow,<br/>CrewAI Flows"]
    C["Agent as a team<br/>CrewAI Crews"]
    A --- B --- C
```

- **Loop.** You supply instructions and tools; the model decides the path. Least code, least control
  over order.
- **Graph.** You draw the steps and the branches; models do the work inside some of them. More code, and
  the order is guaranteed. This is the workflow side of
  [module 06](../../06-workflows-and-patterns/README.md).
- **Team.** You describe roles and tasks in prose; the framework turns them into prompts. Quick to
  sketch, and the furthest from the wire.

Pick the shape first. Fighting a loop into a fixed sequence, or a graph into open-ended exploration, is
the most common way to have a miserable time with a perfectly good framework.

## Six tests to run before adopting one

Spend half a day with the framework and your own problem, and answer these with evidence.

### 1. Can I see exactly what is sent to the model?

Your agent's behaviour is determined by the request. Print it. All the frameworks here let you plug in a
fake model that records what it receives, and doing so is illuminating. For the same refund task, with the
same 218-character policy, one of them (CrewAI, lesson 4) built a first request of 2,981 characters,
including sentences no one on your team wrote: *"This is VERY important to you, use the tools available and
give your best Final Answer, your job depends on it!"*

That is not necessarily wrong. But you own the result, so you have to know the text is there.

### 2. Can I test it offline?

If the only way to test is to call a real model, you will not test. Look for a supported way to replace the
model: Pydantic AI ships `TestModel` and `FunctionModel`; the OpenAI Agents SDK has a small `Model` base
class; in LangGraph a node is a plain function, so you can call it directly.

### 3. What happens when a person must decide?

Ask it to pause before a refund, kill the process, and resume. This single test exercises state,
serialization, identity of tool calls and API design all at once. A framework whose answer is "ask on the
command line" was not built for servers.

### 4. What happens when a tool fails?

Raise an exception and read what the model sees. Too little and the model cannot recover; too much and you
leak a stack trace with a connection string in it. Defaults vary and they change between releases, as you
will see in lesson 2.

### 5. What do I bring in with it?

Count what is installed. These are full dependency trees resolved for Python 3.12 in December 2026:

| Package | Version | Packages installed |
|---|---|---|
| `anthropic` (for reference) | 2.25.0 | 16 |
| `pydantic-ai-slim` | 2.84.0 | 17 |
| `claude-agent-sdk` | 0.2.205 | 30, plus a bundled Claude Code binary |
| `openai-agents` | 0.30.0 | 38 |
| `langgraph` | 1.3.6 | 38 |
| `google-adk` | 2.17.1 | 51 |
| `crewai` | 1.15.54 | 89 |

More packages means more security advisories to read and more chances of a conflict. This is not
hypothetical. At these versions `crewai` needs version 1 of the `mcp` package while `openai-agents` works
with version 2, so **the two cannot be installed at their latest versions in one environment**. That is why
this course runs CrewAI in its own. You can reproduce the counts with
`echo crewai | uv pip compile - | grep -c ==`.

### 6. How do I leave?

Imagine deleting the framework. What has to be rewritten? If your policies, tools and tests are plain Python
and only a thin layer imports the framework, leaving costs days. If your business rules live in its
decorators, prompts and configuration files, leaving means a rewrite. Lesson 6 shows how to keep it thin.

## What goes wrong

**Choosing by demo.** The demo is the happy path of the easiest layer. Judge by the bottom two rows of the
table above.

**Choosing by popularity.** Popularity predicts tutorials and answers online, which matters. It does not
predict fit, and it lags: AutoGen appears on many 2025 roadmaps, but Microsoft now describes its
[Agent Framework](https://learn.microsoft.com/en-us/agent-framework/overview/) as the direct successor to
both AutoGen and Semantic Kernel.

**Trusting old tutorials.** These libraries move monthly. While writing this module we found that
LangGraph's `create_react_agent` is deprecated in favour of `langchain.agents.create_agent`, that ADK's
`SequentialAgent` is deprecated in favour of `Workflow`, and that the OpenAI SDK's default tool error message
no longer includes the error. When a snippet does not work, check the installed version before you doubt
yourself:

```bash
uv pip show openai-agents
uv run python -c "import inspect, agents; print(inspect.signature(agents.function_tool))"
```

**Adopting two.** Using one framework inside another gives you two loops, two state models and two tracing
formats. Sometimes it is right (a LangGraph node that calls a Pydantic AI agent is reasonable). It should be
a decision, not something that crept in.

## When not to use one

- One prompt, or a fixed chain of three. Use the provider's SDK and some functions.
- Your control flow is unusual enough that you would override the loop anyway.
- You cannot yet explain what the framework does for you. Build the small version first. You will either
  find it is enough, or know precisely what you are shopping for.

Anthropic's guide on building agents gives the same advice: start with direct API calls, and if you do use a
framework, make sure you understand the code underneath, because wrong assumptions about it are a common
source of errors.

## Check yourself

1. The refund limit is enforced in two places: an approval rule in the framework, and `issue_refund` itself
   (window, duplicates, maximum). Why not put everything in the framework's approval hook?

<details><summary>Answer</summary>

The hook only guards the path through that agent. A second agent, a batch script or a bug in the hook would
bypass it. Invariants (never refund twice, never more than the total) belong with the data they protect.
The hook handles *process*: who has to be asked, and when.
</details>

2. A colleague says framework X is better because its hello-world is 8 lines and Y's is 30. What two
   questions would you ask?

<details><summary>Answer</summary>

Good ones include: how does each pause for approval and resume in another process; and how do I see and
test what is sent to the model? Line counts for the easy path mostly measure how much is decided for you.
</details>

3. Your process has five fixed steps, two of which need a model. Which of the three shapes fits, and why
   not the other two?

<details><summary>Answer</summary>

A graph, or plain functions. The order is known, so guaranteeing it in code is cheaper and more reliable
than asking a model to follow it. A loop would let the model skip or repeat steps, and a team adds role
prompts and messages to solve a coordination problem you do not have.
</details>

4. Why does a dependency count matter if installation is automatic?

<details><summary>Answer</summary>

Each package can have vulnerabilities you must patch, release breaking changes, or demand a version that
conflicts with something you already use. The `mcp` v1/v2 split above is a real example that forces
separate environments.
</details>

**Next:** [The OpenAI Agents SDK](02-openai-agents-sdk.md)

## Further reading

- [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents), Anthropic
- [Microsoft Agent Framework overview](https://learn.microsoft.com/en-us/agent-framework/overview/)
