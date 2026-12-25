# Tracing and OpenTelemetry

## The problem

A user reports that the assistant "took forever and then gave the wrong order". Your log for that minute
says:

```text
10:41:07 INFO request started
10:41:39 INFO request finished status=200
```

Thirty-two seconds, and no error. Was the model slow, or a tool? How many steps were there? What did the
model see just before it chose the wrong order? Which version of the prompt was running? Without answers,
you can only try to reproduce it, and with a system that gives different answers each time you may never
succeed.

**Observability** means being able to answer questions about what a system did from the data it gives off,
including questions that you did not anticipate. For agents the most important kind of data is the trace.

## The intuition: a trace is the story of one request

Three kinds of data are used side by side:

| | Answers | Example |
|---|---|---|
| Metrics | How is the system doing overall? | p95 latency, cost per hour, tool error rate |
| Logs | What happened at this moment? | "refund tool returned 503" |
| Traces | What happened in this request, and in what order? | The tree below |

A **trace** is a tree of **spans**. A span is one piece of work, with a name, a start, an end, a parent and
some attributes. The parent links turn a list of events into a story:

```mermaid
flowchart TD
    A["agent: 'Where is my order?'  4.1s"] --> B["llm  1.2s  310 in / 25 out"]
    A --> C["tool find_order  0.1s  ERROR"]
    A --> D["llm  1.4s  360 in / 28 out"]
    A --> E["tool find_order  0.1s"]
    A --> F["llm  1.3s  420 in / 40 out"]
```

You can read off the whole thing: the first lookup failed, the model corrected itself, and the time went to
three model calls and not to the tools.

## The mechanism: spans in your own code

`aiprep` has a tracer of about sixty lines ([`tracing.py`](../../../aiprep/tracing.py)), and every `Agent`
uses it. Here is the run from the picture:

```python
from aiprep import Agent, FakeLLM, Tracer, call, tool


@tool
def find_order(order_id: str) -> str:
    """Look up an order by its id, such as A-17."""
    if not order_id.startswith("A-"):
        raise KeyError(order_id)
    return "shipped yesterday"


tracer = Tracer()
script = [call("find_order", order_id="17"), call("find_order", order_id="A-17"), "It has shipped."]
Agent(FakeLLM(script), tools=[find_order], tracer=tracer).run("Where is order 17?")

for span in tracer.spans:
    keep = ("tool", "args", "is_error", "stop_reason")
    print(
        span.id, span.parent_id, span.name, {k: v for k, v in span.attributes.items() if k in keep}
    )
```

```text
1 None agent {}
2 1 llm {'stop_reason': 'tool_use'}
3 1 tool {'tool': 'find_order', 'args': {'order_id': '17'}, 'is_error': True}
4 1 llm {'stop_reason': 'tool_use'}
5 1 tool {'tool': 'find_order', 'args': {'order_id': 'A-17'}, 'is_error': False}
6 1 llm {'stop_reason': 'end_turn'}
```

`tracer.tree()` prints the same data with timings, and `tracer.save(path)` writes it as one JSON object
per line.

How does a span know its parent? The tracer keeps the current span in a `ContextVar`, a variable that has a
separate value in each thread and each asyncio task. When a span opens, it reads the current one as its
parent and then puts itself there. When it closes, it puts the old one back. That is the whole trick, and
it is the same one that real tracing libraries use.

It also explains the most common tracing bug. A new thread starts with an empty context, so spans opened
there have no parent, and your tree falls apart into pieces:

```python
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context


def work():
    with tracer.span("work"):
        pass


tracer = Tracer()
with tracer.span("request") as request, ThreadPoolExecutor() as pool:
    pool.submit(work).result()
    pool.submit(copy_context().run, work).result()
print("request is span", request.id)
print("parents of the two work spans:", [s.parent_id for s in tracer.spans[1:]])
```

```text
request is span 1
parents of the two work spans: [None, 1]
```

The first `work` span is an orphan. The second was run inside a copy of the context, and knows its parent.
(`asyncio.to_thread` copies the context for you. A plain thread pool does not.) Across *processes* the
context has to travel with the request, and there is a standard HTTP header for that, `traceparent`.

## What to record

On every model call:

- model name and version, and the version of your prompt
- tokens in, out and from the cache, and the stop reason
- duration, and time to first token if you stream

On every tool call: name, success or failure, duration.

On the root span: a conversation or session id, the version of your application, and something that lets you
find one customer's requests, preferably an internal id rather than an email address.

Then there is the question of **content**: the messages, tool arguments and results. Without them you
cannot see why the model did what it did. With them, your tracing system now holds everything your users
ever typed. This is a decision to make on purpose, not a default to accept. Common arrangements are to
redact before recording, to keep content for a short time only, to sample it, to store it separately with
tighter access, or to record it only for users who have agreed. See
[module 11](../../11-safety-and-security/README.md).

## OpenTelemetry

If every library invented its own format, you could never see one request across all of them.
[OpenTelemetry](https://opentelemetry.io/docs/) (OTel) is the open standard for traces, metrics and logs.
It has an API that libraries call, an SDK that processes and exports the data, a wire protocol named OTLP,
and **semantic conventions**, which are agreed names, so that a dashboard knows what an attribute means
whoever recorded it. Nearly every observability product accepts it. Instrument once, and you can change
vendors by changing an address.

The mapping from what you know is direct:

```python
# fragment: needs `opentelemetry-sdk`, which the course does not install
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

provider = TracerProvider()
provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
trace.set_tracer_provider(provider)
tracer = trace.get_tracer("my-agent")

with tracer.start_as_current_span("invoke_agent support") as agent_span:
    agent_span.set_attribute("gen_ai.operation.name", "invoke_agent")
    with tracer.start_as_current_span("chat claude-opus-5-6") as span:
        span.set_attribute("gen_ai.operation.name", "chat")
        span.set_attribute("gen_ai.request.model", "claude-opus-5-6")
        span.set_attribute("gen_ai.usage.input_tokens", 412)

provider.shutdown()  # flush before the process exits
```

You can run it without changing your environment: save it as `otel_demo.py`, then
`uv run --with opentelemetry-sdk python otel_demo.py`. It prints two JSON spans. Shortened, the first one
looks like this:

```json
{
  "name": "chat claude-opus-5-6",
  "context": {"trace_id": "0x2a1d5b23fb81dda3484651b6c17864bc", "span_id": "0x0752b0920af31af2"},
  "parent_id": "0xf5742bd930521817",
  "attributes": {
    "gen_ai.operation.name": "chat",
    "gen_ai.request.model": "claude-opus-5-6",
    "gen_ai.usage.input_tokens": 412
  }
}
```

The inner span is printed first, because it ends first. To send the data to a real backend, replace
`ConsoleSpanExporter` with an OTLP exporter and give it an address. The `BatchSpanProcessor` sends spans in
the background, so that tracing does not slow your requests down. The price is that spans still waiting in
memory are lost if the process dies, which is what the `shutdown()` call is for.

### The GenAI conventions

The names that begin with `gen_ai.` are the conventions for generative AI. The ones you will use most:

| Attribute | Meaning |
|---|---|
| `gen_ai.operation.name` | `chat`, `invoke_agent`, `execute_tool`, ... |
| `gen_ai.provider.name` | `anthropic`, `openai`, `aws.bedrock`, ... |
| `gen_ai.request.model`, `gen_ai.response.model` | What you asked for, and what answered |
| `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens` | Tokens; the input count includes cached ones |
| `gen_ai.response.finish_reasons` | Why it stopped |
| `gen_ai.tool.name`, `gen_ai.tool.call.id` | Which tool, and which call |
| `gen_ai.conversation.id` | Ties the turns of one conversation together |

Spans are named after the operation and its target: `chat {model}`, `execute_tool {tool}`. Attributes that
hold content, such as `gen_ai.input.messages` and `gen_ai.tool.call.arguments`, carry a warning in the
specification that they are likely to contain sensitive data.

These conventions are still moving. In 2026 they were taken out of the main specification and given
[their own repository](https://github.com/open-telemetry/semantic-conventions-genai), and names have
changed before: `gen_ai.usage.prompt_tokens` became `gen_ai.usage.input_tokens`, and `gen_ai.system` became
`gen_ai.provider.name`. Keep the names in one place in your code, so that a rename is a small edit. In
Lab 03 you write exactly such a function.

You will rarely write model spans by hand. Agent frameworks and instrumentation packages produce them, and
several products (LangSmith, Langfuse, Arize Phoenix and others) add a user interface made for reading
agent traces. The spans you must add yourself are the ones only you know about: "applied discount rules",
"checked fraud score".

## From traces to answers

**Where did the time go?** For each span, subtract the time covered by its children. What remains is its
**self time**. Added up by name, self time shows whether the model, a tool or your own code is slow. If
children overlap because they ran in parallel, count the covered period once.

**How slow is it for unlucky users?** Averages hide this. Use percentiles: p50 is the typical request, and
p95 is what one request in twenty exceeds.

```python
import math


def percentile(values, q):
    ordered = sorted(values)
    return ordered[max(0, math.ceil(q / 100 * len(ordered)) - 1)]


seconds = [2, 2, 3, 2, 3, 2, 2, 3, 2, 41]
print(
    "mean",
    sum(seconds) / len(seconds),
    "p50",
    percentile(seconds, 50),
    "p95",
    percentile(seconds, 95),
)
```

```text
mean 6.2 p50 2 p95 41
```

The mean, 6.2 seconds, describes nobody. Nine people waited two or three seconds, and one waited 41.

**Which requests should I read?** You cannot read them all, so let code pick the odd ones. Some shapes that
nearly always mean trouble:

- the same tool with the same arguments, three times in a row
- a run that ends in success right after a tool error
- input tokens that grow by a factor of ten during a run
- a run that used all its steps

Lab 03 has you build a detector for these.

**What did it cost, and for whom?** Sum the tokens by feature or customer. In most products a small share of
the requests makes up most of the bill.

## Sampling, and what to alert on

With high traffic you may not want to keep every trace. **Head sampling** decides at the start, for example
keeping 5% at random. It is cheap, and it throws away 95% of your failures. **Tail sampling** waits until
the request is finished and then decides: keep all errors, all slow ones, and 5% of the rest. It costs more
to run and is nearly always what you want for agents.

Alert on what users feel, and on what can bankrupt you: the error rate, p95 latency, cost per hour, the rate
of runs that hit the step limit, and the pass rate of sampled grading. Alert on a *change* from the usual
level, and make sure that every alert has something to be done about it.

## What goes wrong

- **Secrets in traces.** An API key in a tool argument is now stored in a system that half the company can
  read.
- **No prompt version.** Quality fell on Thursday. Which prompt was live? Record it on every span.
- **Tracing that breaks the product.** If the tracing backend is down, requests must still work. Export in
  the background, with a limited queue.
- **A trace that ends early.** The run that crashed is the one you want. Close spans in a `finally` block
  (a `with` statement does it) and record the error.
- **Collecting without reading.** Terabytes of traces that nobody opens. Put a weekly half hour in the
  calendar.

## Check yourself

1. Your trace shows an agent span of 10 seconds, with two tool spans that ran at the same time for 6 seconds
   each. What is the agent's self time?
2. Why does head sampling fit badly with debugging agents?
3. After you moved tool calls into a thread pool, the tools appear as separate traces. Why, and what is the
   fix?
4. Your team wants to record all prompts and results in production. List three questions to ask first.

<details>
<summary>Answers</summary>

1. 4 seconds, because the overlapping children cover 6 seconds once. If they had run one after the other
   they would not have fitted.
2. The interesting runs are rare, and the decision to keep a trace is made before anyone knows that it will
   be interesting.
3. The current span is kept in a context variable, and new threads start with an empty context. Submit
   `copy_context().run` with the function as its argument.
4. For example: what personal data will be in there, who will be able to read it, how long is it kept, have
   the users been told, and can we delete one person's data on request?

</details>

## Next

[Lab 03: A trace analyzer](../labs/lab03_trace_analyzer/README.md), then
[Lesson 7: Evals in CI](07-evals-in-ci.md)

## Further reading

- [OpenTelemetry documentation](https://opentelemetry.io/docs/)
- [OpenTelemetry GenAI semantic conventions](https://github.com/open-telemetry/semantic-conventions-genai):
  the current home of the `gen_ai.*` names.
