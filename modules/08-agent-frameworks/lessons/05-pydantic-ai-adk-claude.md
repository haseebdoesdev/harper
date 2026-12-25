# 5. Pydantic AI, Google ADK and the Claude Agent SDK

Three more frameworks, chosen because each makes a different bet. Pydantic AI bets on types and testing. Google ADK bets on sessions,
events and a path to Google Cloud. The Claude Agent SDK gives you a complete, already capable agent and asks you to restrict it. You will
build with the first in the lab. For the other two, read for the shape and note what is different.

Versions, December 2026: `pydantic-ai-slim` 2.84.0, `google-adk` 2.17.1, `claude-agent-sdk` 0.2.205.

## Pydantic AI

You have used pydantic to validate model output since [module 02](../../02-prompt-and-context-engineering/README.md). Pydantic AI, from
the same team, extends that idea to the entire agent: inputs, dependencies and outputs are typed, so your editor and type checker catch
mistakes that otherwise appear at run time.

An agent is a module-level object with two types: what it needs and what it returns.

```python
from dataclasses import dataclass

from pydantic_ai import Agent, RunContext
from pydantic_ai.models.test import TestModel


@dataclass
class Deps:
    customer: str
    orders: dict[str, str]


agent = Agent(deps_type=Deps)


@agent.instructions
def who(ctx: RunContext[Deps]) -> str:
    return f"You are helping {ctx.deps.customer}."


@agent.tool
def status(ctx: RunContext[Deps], order_id: str) -> str:
    """Current status of an order."""
    return ctx.deps.orders.get(order_id, "unknown order")


result = agent.run_sync("Where is it?", model=TestModel(), deps=Deps("Sam", {"a": "shipped"}))
print(result.output)
```

```
{"status":"shipped"}
```

`deps` plays the same role as `context` in the OpenAI SDK. Instructions can be a function of it, evaluated for each run.

`TestModel` needs no script. It calls every tool with arguments generated from the schema (hence order `"a"`), then returns the results as
text. As a smoke test it is excellent: one line exercises every tool's wiring. For tests about behaviour, `FunctionModel` lets you write the
model as a Python function from messages to a response.

### Validation that talks back

Set `output_type` and the result is an instance of it. The interesting part is what happens when the model gets it wrong:

```python
from pydantic import BaseModel, Field
from pydantic_ai import Agent
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel


class Eta(BaseModel):
    order_id: str
    days: int = Field(ge=0)


agent = Agent(output_type=Eta, instructions="Estimate delivery.")
replies = iter([{"order_id": "A-1", "days": -2}, {"order_id": "A-1", "days": 2}])


def model(messages, info):
    for part in messages[-1].parts:
        if part.part_kind != "user-prompt":
            print("model is told:", part.outcome, part.content)
    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, next(replies))])


result = agent.run_sync("When will A-1 arrive?", model=FunctionModel(model))
print(repr(result.output), "|", result.usage.requests, "requests")
```

```
model is told: retried [{'type': 'greater_than_equal', 'loc': ['days'], 'msg': 'Input should be greater than or equal to 0', 'input': -2}]
Eta(order_id='A-1', days=2) | 2 requests
```

The bad answer went back to the model with the exact reason, and the second attempt passed. The typed output is carried by a tool the
framework adds, called `final_result`.

You can use the same mechanism yourself. Raise `ModelRetry("...")` in a tool, or in an `@agent.output_validator`, when *trying again could
help*. The lab uses a validator to compare what the model claims with what the ledger shows, which catches an agent that says "refunded" when
nothing was paid.

Be careful to distinguish two failures:

- **Fixable by the model**: a mistyped order number. Raise `ModelRetry`.
- **A real answer the model does not like**: outside the return window. *Return* the refusal. Asking for a retry invites the model to look for a
  way around your rule, and burns the retry budget.

### Limits and approvals

`UsageLimits(request_limit=..., tool_calls_limit=...)` caps a run. The default request limit is 50, so set your own. Going over raises
`UsageLimitExceeded`.

A tool pauses by raising `ApprovalRequired`. The run then *ends* with a `DeferredToolRequests` output listing the pending calls. You answer with
`DeferredToolResults` and run again with the message history. It is the same shape as the OpenAI SDK's interruptions, except that the pause is a
return type: if you forget to handle it, the type checker tells you.

**Choose it when** you want provider independence, strong typing and easy tests in a small dependency (17 packages for the slim install).
**Its limits:** it is a loop, so for guaranteed ordering you write ordinary Python around it, or add a graph.

## Google ADK

The Agent Development Kit organises everything around *sessions* and *events*. A runner takes a message for a session and yields events as things
happen; each is stored in the session. Tools are plain functions.

```python
def large(order_id: str, amount: float) -> bool:
    return amount > APPROVAL_LIMIT


agent = LlmAgent(
    name="refunds",
    model="gemini-flash-latest",
    instruction=POLICY,
    tools=[get_order, FunctionTool(issue_refund, require_confirmation=large)],
    output_schema=Decision,
    output_key="decision",
)

runner = InMemoryRunner(agent=agent, app_name="desk")
session = await runner.session_service.create_session(app_name="desk", user_id="sam")
async for event in runner.run_async(
    user_id="sam", session_id=session.id, new_message=types.UserContent("Refund A-200")
):
    ...
```

We ran this with a scripted model in place of Gemini. For the $1,200 refund, the events were (shortened):

```
refunds  call      issue_refund({'order_id': 'A-200', 'amount': 1200})
refunds  call      adk_request_confirmation({'originalFunctionCall': {...}, 'toolConfirmation': {...}})
refunds  response  issue_refund -> {'error': 'This tool call requires confirmation, please approve or reject.'}
```

The run ends there. **The approval request is itself a function call**, named `adk_request_confirmation`, and you approve by sending a new message
that contains its response:

```python
answer = types.FunctionResponse(id=call.id, name=call.name, response={"confirmed": True})
message = types.Content(role="user", parts=[types.Part(function_response=answer)])
```

```
refunds  response  issue_refund -> {'status': 'ok', 'detail': 'refunded 1200.00 for A-200'}
refunds  text      {"order_id":"A-200","action":"refunded","amount":1200,"message":"On its way."}
```

The appeal is uniformity: messages, tool calls, approvals and state changes are all events in one log, which you can store and replay. `output_key`
writes the final answer into `session.state["decision"]`, where another agent can read it.

**Choose it when** you build on Gemini and Google Cloud, want several languages under one design, or like the event-log model. **Watch for** API
movement: many tutorials use `SequentialAgent` and its siblings, which version 2 deprecates in favour of `Workflow`. At this version `Workflow` cannot
be used as a sub-agent of an `LlmAgent`, so check before you restructure.

## Claude Agent SDK

The others hand you an empty loop and you add tools. This one hands you Claude Code as a library: the same agent, with file editing, shell commands,
web search, context compaction, subagents and permissions already in place. The Python package bundles the Claude Code program and talks to it as a
subprocess.

So the work is inverted. You *remove* capability until the agent fits the job:

```python
@tool("issue_refund", "Send money back to the customer.", {"order_id": str, "amount": float})
async def issue_refund(args):
    try:
        text, failed = desk.issue_refund(args["order_id"], args["amount"]), False
    except ValueError as e:
        text, failed = f"Refused: {e}", True
    return {"content": [{"type": "text", "text": text}], "is_error": failed}


async def approve(name, args, context):
    if args.get("amount", 0) <= APPROVAL_LIMIT:
        return PermissionResultAllow()
    return PermissionResultDeny(message="A supervisor declined this refund.")


options = ClaudeAgentOptions(
    system_prompt=POLICY,
    tools=[],  # no file, shell or web tools
    mcp_servers={"desk": create_sdk_mcp_server("desk", tools=[get_order, issue_refund])},
    allowed_tools=["mcp__desk__get_order"],  # runs without asking; refunds go to `approve`
    can_use_tool=approve,
    setting_sources=[],  # ignore settings files on this machine
    output_format={"type": "json_schema", "schema": Decision.model_json_schema()},
    max_turns=8,
    max_budget_usd=0.50,
)
```

We ran the tool handlers and the approval callback, and built these options against the installed package. We did *not* run a full conversation, which
needs credentials. Treat the behaviour below as documented, not measured here.

Details worth knowing:

- Your tools are exposed as an in-process **MCP server**, so they are named `mcp__<server>__<tool>`. Everything from
  [module 07](../../07-mcp/README.md) applies, including the result format you see in `issue_refund`.
- `allowed_tools` means "do not ask", **not** "only these". A tool listed there never reaches `can_use_tool`. Restrict what exists with `tools`, and use a
  `PreToolUse` hook if you must inspect every call.
- By default the SDK loads settings found on the machine, as Claude Code would. On a server, pass `setting_sources=[]` so behaviour does not depend on
  stray files.
- `max_budget_usd` is a cost cap built into the options. The final message also reports `total_cost_usd`.

**Choose it when** the job resembles what Claude Code does: working in a repository, running commands, processing files, long tasks on a machine. **Skip it
when** you need other providers, or a small in-process agent with two business tools. A refund desk is a poor fit: we spent most of the configuration
turning things off. The [coding agent capstone](../../../capstones/03-coding-agent/README.md) is where this design makes sense.

## The six, side by side

| | Shape | Your objects reach tools by | Pausing for a person | Test without a model |
|---|---|---|---|---|
| OpenAI Agents SDK | loop | `ctx.context` | run returns `interruptions`; state serializes to JSON | subclass `Model` |
| LangGraph | graph | closures or runtime context | `interrupt()`; checkpointer saves | nodes are functions |
| CrewAI | team, or flow | closures | task, flow and tool options | subclass `BaseLLM` |
| Pydantic AI | loop | `ctx.deps` | run returns `DeferredToolRequests` | `TestModel`, `FunctionModel` |
| Google ADK | loop, or workflow | closures or tool context | an event you answer | subclass `BaseLlm` |
| Claude Agent SDK | complete agent | closures | `can_use_tool` callback, hooks | test the handlers only |

Read the third column again. In the callback style your function must answer while the agent waits. In the return style the process is free. If approvals take
hours, that difference decides the matter.

## What goes wrong

**Retrying a refusal**, as described above. It is easy to do in any framework whose tool errors are sent back automatically.

**Testing only with the automatic fake.** `TestModel` proves the wiring, not the logic. Its order id was `"a"`; a tool that rejects unknown ids will fail for
reasons unrelated to your code. Use `FunctionModel` for scenarios.

**Assuming an allow-list is a fence.** Read the permission semantics of anything that can run commands, then write a test that tries to do the forbidden thing.

## Check yourself

1. `issue_refund` fails because the order was already refunded. Should the tool raise `ModelRetry`?

<details><summary>Answer</summary>

No. No change to the arguments would make it right. Return "Refund refused: already refunded" as a result, so the model can explain it to the customer.
</details>

2. You want every tool call by a Claude Agent SDK agent to pass through your audit function. You put the function in `can_use_tool` and list the read-only tools in
   `allowed_tools`. What is missed?

<details><summary>Answer</summary>

Every call to the listed tools, because they are already allowed and the callback is not invoked. Use a `PreToolUse` hook, or do the auditing inside the tools.
</details>

3. What does a typed pause (`Decision | DeferredToolRequests`) give you that a flag on the result does not?

<details><summary>Answer</summary>

The type checker forces you to handle both cases before using the decision. With a flag, forgetting to look at it compiles and works until the first large refund.
</details>

4. Which would you start with for an agent that upgrades dependencies across 40 repositories and opens pull requests? Why?

<details><summary>Answer</summary>

The Claude Agent SDK is a natural candidate: the job is editing files and running commands, which it already does with permissions and context management. With the
others you would first build those tools yourself. You would still run it in a sandbox.
</details>

**Next:** [Lab 03: Pydantic AI](../labs/lab03_pydantic_ai/README.md), then [Choosing and migrating](06-choosing-and-migrating.md)

## Further reading

- [Pydantic AI documentation](https://pydantic.dev/docs/ai/overview/) and its [testing guide](https://pydantic.dev/docs/ai/guides/testing/)
- [Agent Development Kit](https://adk.dev/)
- [Claude Agent SDK overview](https://code.claude.com/docs/en/agent-sdk/overview) and [permissions](https://code.claude.com/docs/en/agent-sdk/permissions)
