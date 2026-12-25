# 3. The agent loop from scratch

You know the message format. Now we build the loop that uses it, starting from the version everyone
writes first and fixing one real problem at a time. In [lab 02](../labs/lab02_agent_loop/README.md) you
write the finished version yourself.

## The problem

One round of tool calling answers questions that need one round. *"Is the item Ana ordered back in
stock?"* needs two: find the order to learn the product, then look up the stock. The second call's
arguments come from the first call's result, so the model cannot ask for both at once. You need to keep
going until the model has what it needs, and you do not know in advance how long that takes.

## Version 1: just loop

```python
from aiprep import FakeLLM, LLMResponse, Message, ToolRegistry, call, tool


@tool
def find_order(customer: str) -> dict:
    """Find a customer's latest order."""
    return {"ana": {"order": "A17", "sku": "LAMP-2"}}[customer.lower()]


@tool
def check_stock(sku: str) -> dict:
    """Get units in stock for a SKU."""
    return {"sku": sku, "units": {"LAMP-2": 14}[sku]}


TOOLS = [find_order, check_stock]


def run_v1(llm, task):
    registry, messages = ToolRegistry(TOOLS), [Message.user(task)]
    while True:
        response = llm.complete(messages, tools=TOOLS)
        messages.append(response.to_message())
        if not response.tool_calls:
            return response.text, messages
        messages += [registry.execute(c) for c in response.tool_calls]


llm = FakeLLM(
    [call("find_order", customer="Ana"), call("check_stock", sku="LAMP-2"), "Yes, 14 in stock."]
)
answer, messages = run_v1(llm, "Is the item Ana ordered back in stock?")
for i, m in enumerate(messages):
    calls = " ".join(f"{c.name}({c.args})" for c in m.tool_calls)
    print(f"{i} {m.role:9} {m.content or calls}")
```

```text
0 user      Is the item Ana ordered back in stock?
1 assistant find_order({'customer': 'Ana'})
2 tool      {"order": "A17", "sku": "LAMP-2"}
3 assistant check_stock({'sku': 'LAMP-2'})
4 tool      {"sku": "LAMP-2", "units": 14}
5 assistant Yes, 14 in stock.
```

That list of messages is the agent. There is no other memory and no hidden state. If you saved those
six messages to a file, you could load them tomorrow on another machine and carry on
([module 05](../../05-memory-and-state/README.md) does this). Each request the model received was simply
a longer prefix of the list:

```python
for i, r in enumerate(llm.requests, 1):
    print(f"call {i} saw:", " > ".join(m.role for m in r["messages"]))
```

```text
call 1 saw: user
call 2 saw: user > assistant > tool
call 3 saw: user > assistant > tool > assistant > tool
```

Version 1 handles this conversation perfectly. Now let us break it.

## Problem 1: it can run forever

A model that keeps getting unhelpful results may keep trying. Each attempt costs money, and nothing
in version 1 says stop. So count the steps:

```python
class StepLimit(RuntimeError):
    """The agent ran out of steps."""


def run_v2(llm, task, max_steps=5):
    registry, messages = ToolRegistry(TOOLS), [Message.user(task)]
    for _ in range(max_steps):
        response = llm.complete(messages, tools=TOOLS)
        messages.append(response.to_message())
        if not response.tool_calls:
            return response.text
        messages += [registry.execute(c) for c in response.tool_calls]
    raise StepLimit(f"not finished after {max_steps} steps")


stubborn = lambda messages: call("check_stock", sku="LAMP-9")  # noqa: E731
try:
    run_v2(FakeLLM(stubborn), "Is LAMP-9 in stock?")
except StepLimit as e:
    print(e)
```

```text
not finished after 5 steps
```

A bounded `for` instead of `while True` is the single most important line in any agent. Set the limit
from evidence: look at how many steps successful runs take, and allow perhaps twice the usual maximum.
Ten is a reasonable first guess for question answering, while coding agents routinely need far more.

## Problem 2: "no tool calls" does not mean "finished"

Version 2 treats any response without tool calls as the answer. But a response cut off by the output
limit also has no usable tool calls:

```python
cut_off = LLMResponse("The item is", stop_reason="max_tokens")
print(repr(run_v2(FakeLLM([cut_off]), "Is LAMP-2 in stock?")))
```

```text
'The item is'
```

Your program would show half a sentence to a customer and record a success. Decide from the stop
reason, and only accept the one value that means finished:

```python
# fragment
if response.stop_reason == "end_turn":
    return response.text
if response.stop_reason != "tool_use":
    raise RuntimeError(f"stopped early: {response.stop_reason}")
```

## Problem 3: a crash in a tool kills the agent

What if the function raises? The tempting choice is to let the exception out, because that is good
practice in ordinary code. In an agent, the reader of the error is the model, and it can often fix the
problem. So the error goes into the conversation:

```python
llm = FakeLLM(
    [
        call("check_stock", sku="lamp"),
        call("find_order", customer="Ana"),
        call("check_stock", sku="LAMP-2"),
        "Yes, 14 in stock.",
    ]
)
_, messages = run_v1(llm, "Is the lamp Ana ordered in stock?")
for m in messages:
    if m.role == "tool":
        print("ERROR" if m.is_error else "ok   ", m.content)
```

```text
ERROR KeyError: 'lamp'
ok    {"order": "A17", "sku": "LAMP-2"}
ok    {"sku": "LAMP-2", "units": 14}
```

The first guess was wrong, the model saw that, and it took another route. `ToolRegistry.execute` never
raises: unknown tools, invalid arguments and exceptions all come back as results with `is_error` set.

Not every error belongs in the conversation. The dividing line is *who can act on it*:

| Error | Who can fix it | What to do |
|---|---|---|
| Bad arguments, not found, business rule | The model | Return it as a result |
| Timeout, rate limit in a tool | Nobody: wait | Retry inside the tool, then return a result |
| Rate limit on the model API | Nobody: wait | Let the SDK retry with backoff |
| Wrong API key, bug in your loop | You | Raise it, loudly |

A model told "401 Unauthorized" will waste ten steps trying to talk its way past it.

## Problem 4: independent calls run one after another

If the model asks for five lookups at once and each takes a second, version 1 needs five seconds.
They are independent (the model could not have used one result to form another), so run them together:

```python
import time
from concurrent.futures import ThreadPoolExecutor


@tool
def slow_lookup(sku: str) -> str:
    """Look up a SKU in a slow system."""
    time.sleep(0.2)
    return f"{sku}: ok"


registry = ToolRegistry([slow_lookup])
calls = [call("slow_lookup", sku=f"S{i}") for i in range(5)]

start = time.perf_counter()
one_by_one = [registry.execute(c) for c in calls]
middle = time.perf_counter()
with ThreadPoolExecutor() as pool:
    together = list(pool.map(registry.execute, calls))
end = time.perf_counter()
print(
    f"one by one {middle - start:.1f}s, together {end - middle:.1f}s, same order: "
    f"{[r.content for r in one_by_one] == [r.content for r in together]}"
)
```

```text
one by one 1.0s, together 0.2s, same order: True
```

`pool.map` returns results in the order of the inputs, whichever finishes first. One caution: "the
model asked for both at once" does not prove they are safe to run at once. Two edits to the same file
will conflict. Run read-only tools in parallel and tools with side effects one at a time, unless you
know better.

## Problem 5: cost grows with the square of the length

Every step sends the whole conversation again. Let us put numbers on a 20-step run: 3,000 tokens of
system prompt and tools, and each step adds a 200-token request plus a 600-token result.

```python
from aiprep import Usage
from aiprep.cost import cost_usd


def run_cost(steps, base=3_000, output=200, result=600, cached=False):
    total = Usage()
    for k in range(steps):
        prompt = base + k * (output + result)
        reused = prompt - (output + result) if cached and k else 0
        total += Usage(prompt, output, reused)
    return total, cost_usd("claude-opus-5-6", total)


for steps in (5, 10, 20, 40):
    usage, plain = run_cost(steps)
    _, cached = run_cost(steps, cached=True)
    print(
        f"{steps:>2} steps: {usage.input_tokens:>7,} input tokens  ${plain:.2f}  "
        f"with caching ${cached:.2f}"
    )
```

```text
 5 steps:  23,000 input tokens  $0.11  with caching $0.05
10 steps:  66,000 input tokens  $0.30  with caching $0.09
20 steps: 212,000 input tokens  $0.93  with caching $0.19
40 steps: 744,000 input tokens  $3.14  with caching $0.44
```

Doubling the steps from 20 to 40 more than triples the input tokens, because later steps carry all
earlier ones. Three things keep this in check:

- **Prompt caching.** Providers charge far less for a prompt prefix they have seen recently. Agent
  loops are ideal for it, since each request starts with the previous one. (The figures use December
  2026 list prices and leave out the surcharge some providers add for writing to the cache.) It only
  works if you *append*. Put the current time at the top of the system prompt and every request is
  new.
- **Small tool results.** Any token a tool returns is paid for again on every later step.
- **Fewer steps**, through better tools.

Track usage on every run and enforce a token or money budget next to the step limit. Steps vary
enormously in price, so a step limit alone does not bound the bill.

## The reference version

With those fixes you have, in essence, [`aiprep/agent.py`](../../../aiprep/agent.py). It adds two
hooks: `approve`, which can veto a call before it runs, and a `tracer`, which records what happened:

```python
from aiprep import Agent

llm = FakeLLM(
    [call("find_order", customer="Ana"), call("check_stock", sku="LAMP-2"), "Yes, 14 in stock."]
)
agent = Agent(
    llm,
    system="You answer questions about orders and stock.",
    tools=TOOLS,
    max_steps=5,
    approve=lambda c: "stock data is confidential" if c.name == "check_stock" else None,
)
result = agent.run("Is the item Ana ordered back in stock?")
print(f"{result.steps} steps, {result.usage}")
for s in agent.tracer.spans:
    detail = s.attributes.get("result") or s.attributes.get("stop_reason") or ""
    print("  " * (s.parent_id or 0) + s.name, s.attributes.get("tool", ""), detail)
```

```text
3 steps, Usage(input_tokens=88, output_tokens=15, cached_tokens=0)
agent  
  llm  tool_use
  tool find_order {"order": "A17", "sku": "LAMP-2"}
  llm  tool_use
  tool check_stock Denied: stock data is confidential
  llm  end_turn
```

The script here says "Yes, 14 in stock" even though the lookup was denied. That is a scripted model
ignoring its input, but real models do the same thing on a bad day, and it is called hallucination. The
trace makes it obvious: the answer has no support in the results. Get used to reading traces before
theorising. [Module 10](../../10-evals-and-observability/README.md) automates this.

## Do you need to write the loop yourself?

Provider SDKs include one. Anthropic calls it the *tool runner*, and
[module 08](../../08-agent-frameworks/README.md) covers complete frameworks. They are good, and you
should use them where they fit. Write your own first for two reasons. You can then debug any of them,
because you know what must be happening inside. And the loop is short: when you need an unusual
approval step, budget or storage scheme, forty lines you own are often easier than a framework's
extension points.

## What a loop does not give you

The loop is necessary, not sufficient. It does not make the model choose good tools (lesson 4), know
when to stop or change approach (lesson 5), keep long conversations within the context window (module
05), or prove that the answer is right (module 10). If your agent disappoints, the loop is rarely the
part to change. Look at the tools and the context first.

## Check yourself

1. In version 1, what happens if the model asks for a tool that does not exist?

<details><summary>Answer</summary>

The registry returns an error result listing the tools that do exist, the loop appends it, and the
model gets another chance. Nothing crashes, and the call still receives the result it needs for the
next request to be valid.
</details>

2. An agent uses 6,000 tokens of tools and system prompt, and adds 1,000 tokens per step. How many input
   tokens does a 10-step run send in total?

<details><summary>Answer</summary>

10 × 6,000 for the fixed part, plus 1,000 × (0 + 1 + ... + 9) = 45,000. Total: 105,000 tokens, though
the final conversation is only about 16,000 tokens long.
</details>

3. You add `f"Current time: {datetime.now()}"` to the start of the system prompt, and your bill rises
   sharply. Why, and where should the time go?

<details><summary>Answer</summary>

Caching matches from the beginning of the prompt, so a changing first line makes every request a cache
miss. Put it late, for example in the user's message, or provide a tool that returns the time.
</details>

4. Why does the loop raise on an invalid API key but not on an invalid tool argument?

<details><summary>Answer</summary>

The model can correct an argument on the next turn. It cannot fix credentials, so putting that error in
the conversation (if a request could even be made) wastes steps and hides a problem that a person has to
solve.
</details>

**Next:** [lab 02: build the loop](../labs/lab02_agent_loop/README.md), then
[4. Designing tools](04-designing-tools.md)

## Further reading

- Anthropic, [Handle tool calls](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls):
  the exact rules your loop must follow.
- OpenAI, [Function calling](https://developers.openai.com/api/docs/guides/function-calling): the same
  loop for the Responses API, including advice to enforce your own deadline and call limit.
