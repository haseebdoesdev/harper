# Cheat sheet

The parts you will look up most often. Links lead to the full explanation.

## Which design?

```mermaid
flowchart TD
    A{Would one good<br/>prompt do it?} -->|yes| P[Single call]
    A -->|no| B{Does it need facts<br/>the model lacks?}
    B -->|yes| R[Add retrieval or a tool,<br/>then ask again]
    B -->|no| C{Can you write down<br/>the steps?}
    C -->|yes| W[Workflow: chain, route,<br/>parallel, evaluate]
    C -->|no| D{Can mistakes be<br/>caught or undone?}
    D -->|yes| G[Agent with limits]
    D -->|no| H[Agent that proposes,<br/>person who approves]
```

Move right only when an eval shows that the simpler design falls short.

| Pattern | Use when | Watch for |
|---|---|---|
| Chain | fixed steps, each easier than the whole | early errors carry through: check between steps |
| Route | distinct kinds of input | misrouting: measure the router separately |
| Parallel | independent parts, or votes | rate limits; combining the results |
| Orchestrator-workers | parts not known in advance | vague instructions to workers |
| Evaluator-optimizer | clear criteria, and feedback helps | endless polishing: cap the rounds |
| Agent | the path depends on what it finds | cost, loops, side effects |

More: [module 06](../modules/06-workflows-and-patterns/README.md).

## The agent loop

```python
from aiprep import FakeLLM, Message, ToolRegistry, call, tool


@tool
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b


llm = FakeLLM([call("add", a=2, b=3), "The answer is 5."])
tools = ToolRegistry([add])
messages = [Message.user("What is 2 + 3?")]

for _ in range(10):  # always have a limit
    response = llm.complete(messages, tools=list(tools))
    messages.append(response.to_message())  # the assistant turn goes back unchanged
    if response.stop_reason != "tool_use":
        break  # check for end_turn: refusal and max_tokens also land here
    messages += [tools.execute(c) for c in response.tool_calls]  # one result for every call

print(response.text)
```

- Every tool call needs a result with its id, errors included.
- Errors are messages to the model: say what to do next.
- Check the stop reason before you use the text.

More: [module 03](../modules/03-tools-and-agent-loop/README.md).

## Course toolkit

| Task | Code |
|---|---|
| Configured model, with offline fallback | `llm = get_llm(fallback=["Hi!"])` |
| Text | `llm.complete("Hello", system="Be brief.").text` |
| Validated object | `llm.parse("Extract: Oslo, Norway", City)` |
| Stream | `for text in llm.stream("Hello"): print(text, end="")` |
| Agent | `Agent(llm, tools=[add], max_steps=5).run("2 + 3?").text` |
| Approve or deny a call | `Agent(llm, tools=[add], approve=lambda c: None)` (None allows, a string denies) |
| Search | `store = VectorStore(); store.add(["refund policy"]); store.search("refunds", k=3)` |
| Trace | `print(agent.tracer.tree())` |
| Cost | `cost_usd("claude-opus-5-6", result.usage)` from `aiprep.cost` |

## Prompts

Order: role and goal, rules with reasons, context, examples, the task, the output format.

- Put stable text first and changing text last, so that prompt caching works.
- Mark off untrusted content with tags, and say that it is data. This helps, but it is not a defence.
- Ask for structured output through the API's schema option, not by asking for "JSON only".
- Say what to do when the answer is unknown.

More: [module 02](../modules/02-prompt-and-context-engineering/README.md).

## Arithmetic

| Quantity | Rule |
|---|---|
| Tokens in English text | about 4 characters or 0.75 words each; use the provider's counter for billing |
| Call cost | (input × input price + output × output price) ÷ 1,000,000 |
| Agent cost | input is sent again each step, so without caching it grows roughly with steps² |
| Weights in memory | parameters × bits ÷ 8: 7B at 4-bit is about 3.5 GB, plus cache and overhead |
| Calls in flight | requests per second × seconds per request |
| Success of a chain | per-step success to the power of steps: 0.95¹⁰ ≈ 0.60 |
| 95% interval for a pass rate | roughly ± 2 × √(p(1 − p) ÷ n): 80% of 100 cases is 80 ± 8 points |

## RAG problems

| Symptom | Look at | Try |
|---|---|---|
| Right document never retrieved | recall@k | chunk size, hybrid search, query rewriting |
| Retrieved but ranked low | MRR or nDCG | a reranker |
| Retrieved but ignored | the prompt as sent | fewer, better chunks |
| Answer not in the sources | faithfulness | require quotes, and check them in code |
| Answers questions it should decline | unanswerable cases | a minimum score, permission to say "not found" |
| Out-of-date answers | index age | re-index on change, filter by date |

More: [module 04](../modules/04-rag-and-vector-search/README.md).

## Before you ship

**Limits.** Steps, tokens, time and money per request. Rate limits per user.

**Reliability.** Timeouts on every call. Retries with backoff and jitter, only for errors that can
go away. Idempotency keys on anything that writes. A decent answer when the provider is down.

**Security.** Identity from a verified token, never from the model. Least privilege for each tool.
Approval for actions that cannot be undone. Model output treated as untrusted input.

**The dangerous combination.** Private data, untrusted content and a way to send data out. Any
two can be managed. With all three, a prompt injection can steal data, so remove one.

**Quality.** An eval gate in CI. Safety cases must all pass. Real failures become new cases.

**Operations.** Traces with tokens, cost, latency and versions, and without personal data. Prompts
under version control. Gradual rollout and a rehearsed way back.

More: modules [10](../modules/10-evals-and-observability/README.md),
[11](../modules/11-safety-and-security/README.md) and [12](../modules/12-production/README.md).
