# Serving agents over HTTP

Your agent works in a terminal. Now a web page, a mobile app and another team's service want to use it. They cannot
import your Python, so the agent has to become a service: a program that waits for requests over HTTP and answers
them.

Most web services answer in milliseconds, use little memory per request, and fail in familiar ways. An agent breaks
all three habits. A run can take a minute, it costs money while it runs, and it can fail in the middle of an
answer. This lesson is about the design decisions that follow.

## What is different about an agent request

| | A typical endpoint | An agent run |
|---|---|---|
| Duration | 10 to 200 ms | seconds to minutes |
| What it does meanwhile | computes, queries | mostly waits for a model |
| Cost of one request | almost nothing | visible on an invoice |
| Result | complete or an error | can fail after half the answer |
| If the user leaves | does not matter | keeps spending |

Each row leads to a section below: streaming because of the duration, async because of the waiting, limits because
of the cost, in-band errors because of the partial result, and cancellation because of the last row.

## Do not block the event loop

An **async** web server such as FastAPI on uvicorn handles many requests in one thread. The **event loop** runs one
piece of code at a time and switches when that code reaches an `await`. That suits agents very well: a run spends
nearly all its time waiting for a model, so one process can hold hundreds of them.

It only works if everything that waits really does `await`. One ordinary blocking call holds the loop, and
everybody else stops. This program shows it:

```python
import asyncio
import time

import httpx
from fastapi import FastAPI

app = FastAPI()


def slow_model() -> str:
    time.sleep(1)  # any blocking SDK call behaves like this
    return "hi"


@app.get("/blocking")
async def blocking() -> str:
    return slow_model()  # wrong: the event loop cannot do anything else for a second


@app.get("/threaded")
async def threaded() -> str:
    return await asyncio.to_thread(slow_model)


@app.get("/healthz")
async def healthz() -> str:
    return "ok"


async def main() -> None:
    transport = httpx.ASGITransport(app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        for path in ("/blocking", "/threaded"):
            started = time.perf_counter()
            model_call = asyncio.create_task(client.get(path))
            await asyncio.sleep(0.01)  # let the model call start
            await client.get("/healthz")
            print(f"{path}: /healthz took {(time.perf_counter() - started) * 1000:.0f} ms")
            await model_call


asyncio.run(main())
```

```text
/blocking: /healthz took 1005 ms
/threaded: /healthz took 19 ms
```

The health check does nothing at all, yet it took a second because someone else's model call was in the way. (Of
the 19 ms, 10 are our own `sleep`.) With one user on your laptop you never notice this. With twenty users, the
platform's health check times out and it restarts your healthy server.

You have three correct options:

- Use an async client: `await llm.acomplete(...)`.
- Move blocking code to a thread: `await asyncio.to_thread(fn)`. Tools are usually ordinary functions, so the lab
  does this for every tool call.
- Declare the endpoint with plain `def`. FastAPI then runs it in a thread pool by itself. The pool is limited, so
  long runs can fill it.

Threads do not help with heavy computation in Python. If a tool parses huge files, put it in another process or
behind a queue ([lesson 4](04-queues-and-durable-jobs.md)).

## Streaming with server-sent events

Nobody likes to look at a spinner for forty seconds. **Streaming** sends the parts of a response as they become
ready. The total time stays the same, but the user sees something in the first second or two, and can stop a run
that is going the wrong way.

The usual format is **server-sent events** (SSE). It is an ordinary HTTP response of type `text/event-stream` that
stays open. Each event is a few lines of text followed by a blank line. FastAPI has supported it directly since
version 0.135:

```python
from collections.abc import Iterable

from fastapi import FastAPI
from fastapi.sse import EventSourceResponse, ServerSentEvent
from fastapi.testclient import TestClient
from pydantic import BaseModel

from aiprep import get_llm

app = FastAPI()
llm = get_llm(fallback=lambda _: "Leases expire on their own.")


class Prompt(BaseModel):
    text: str


@app.post("/chat", response_class=EventSourceResponse)
def chat(prompt: Prompt) -> Iterable[ServerSentEvent]:
    for piece in llm.stream(prompt.text):
        yield ServerSentEvent(event="delta", data=piece)
    yield ServerSentEvent(event="done", data={})


print(TestClient(app).post("/chat", json={"text": "Why leases?"}).text)
```

```text
event: delta
data: "Leases"

event: delta
data: " expire"

event: delta
data: " on"

event: delta
data: " their"

event: delta
data: " own."

event: done
data: {}
```

FastAPI encodes `data` as JSON, so newlines inside the text cannot break the format. It also sends a comment every
15 seconds to keep idle connections open, and it sets the header `X-Accel-Buffering: no`, which tells nginx not to
collect the output before passing it on.

Why not WebSockets? They carry messages in both directions, which you need for voice or shared editing. For "one
request, many partial answers" SSE is simpler: normal HTTP, normal authentication headers, normal load balancers.
One catch in browsers: the built-in `EventSource` object can only send GET requests without custom headers. Use
`fetch` and read the response body as a stream.

### Stream events, not only text

During an agent run, the text comes last. The first thirty seconds are tool calls. If you stream only text, the
user still stares at a spinner. So make the agent loop produce **events** and stream those. This is the lab's
service, with a scripted model:

```text
event: started
data: {"run_id": "b625772517f64b64adb3082c4305e44b"}

event: tool_call
data: {"tool": "order_status", "args": {"order_id": "A-17"}}

event: tool_result
data: {"tool": "order_status", "is_error": false}

event: answer
data: {"text": "Order A-17: shipped.", "steps": 2, "input_tokens": 55, "output_tokens": 12}
```

Notice what is missing: the content of the tool result. Tool results can hold data the user may not see, so show
that a tool ran and leave its output out unless you have decided otherwise.

In code, the loop becomes an async generator. The heart of the lab's version is this fragment:

```python
for tool_call in response.tool_calls:
    yield Event("tool_call", {"tool": tool_call.name, "args": tool_call.args})
    result = await before_deadline(asyncio.to_thread(registry.execute, tool_call))
    messages.append(result)
    yield Event("tool_result", {"tool": tool_call.name, "is_error": result.is_error})
```

The JSON endpoint uses the same generator and ignores everything but the answer. One loop, two endpoints, no copy
to keep in step.

## Errors after the 200

HTTP sends the status code first. When you begin to stream, you have already said `200 OK`. If the model fails ten
seconds later, you cannot take that back. So a streaming API needs two kinds of error:

- **Before the stream starts** (bad key, invalid body, server full): a normal status code.
- **After it starts:** an `error` event inside the stream, with a code the client can test for.

Clients must treat a stream that ends without `answer` or `error` as a failure too. The connection may simply have
been cut.

Give errors stable names, not the text of whatever exception occurred. The lab uses `refused`, `step_limit`,
`truncated`, `upstream_error` and `deadline_exceeded`. Exception messages can contain internal addresses, prompts
or keys. Log those, and send the client a code and a `run_id`. With the id, support can find the log line.

## When the client leaves

People close tabs. We ran the lab's service on a real uvicorn server with a model that takes a second per call, and
disconnected after 1.5 seconds. On the streaming endpoint:

```text
model call 1
{"run_id": "fefd52ec428f4399a445a79e3d0f6336", "tenant": "acme", "ms": 1483, "status": "cancelled"}
model call 3
```

(The number is the length of the message list, so 3 is the second call.) The run stopped. The second call was
already running in a thread, and a thread cannot be interrupted, so it finished and its result was thrown away.
There was no third.

On the JSON endpoint, the same disconnection:

```text
model call 1
model call 3
model call 5
model call 7
model call 9
{"run_id": "09aa75efd76342649a43940f8f8ea93d", "tenant": "acme", "ms": 5003, "status": "ok", "steps": 5, "input_tokens": 191, "output_tokens": 27}
```

It ran to the end and paid for five calls that nobody read. A streaming response notices because writing to a
closed connection fails. A JSON endpoint writes only once, at the end. That is one more reason to stream. If you
need cancellation on a JSON endpoint, check `await request.is_disconnected()` while the run is going.

Sometimes finishing is right: the user closes the laptop and expects the report to be there in the morning. Then
the work should not live inside a request at all. That is a job, and [lesson 4](04-queues-and-durable-jobs.md)
covers it.

## Protect the service

**Authentication.** Every key belongs to a **tenant**: a customer, team or application. Look the tenant up once, at
 the door, and attach it to everything after that. Compare keys with `secrets.compare_digest`, which takes the same
 time whether or not the first characters match.

**Input limits.** Cap the length of the task. Without a cap, somebody will paste a novel, and you pay for it.

**A deadline for the whole run.** A timeout per model call is not enough. Eight steps of 50 seconds each stay under
 a 60-second timeout, and the user waits almost seven minutes. Compute the end time once, and give each wait only
 what is left.

**Admission control.** Decide how many runs one process may hold, and refuse the rest at once:

```text
HTTP/1.1 503 Service Unavailable
retry-after: 5
content-type: application/json

{"detail":"At capacity. Try again."}
```

It feels wrong to refuse a customer. The alternative is worse: every accepted run takes memory and a share of your
provider's rate limit. Past a certain point all runs become slower, then all time out, and you have paid for every
one. This is called **load shedding**. `Retry-After` tells a polite client when to come back.

Order matters as well. Check the key first and the slot second, or strangers without a key can fill your server.

## Health checks: alive or ready?

Platforms ask your container whether it is well. There are two different questions:

- **Liveness**, `/healthz`: is the process running? If not, restart it.
- **Readiness**, `/readyz`: should it get traffic now? If not, send traffic elsewhere.

Do not call the model provider in either one. If you do, an outage at the provider makes all your containers
"unhealthy" together. The platform restarts them all, which helps nothing and cuts off the runs that were working.

Build the model client at start-up instead. Then a missing key stops the new version from starting, while the old
one keeps serving. This is real output from our container without a key:

```text
RuntimeError: No model configured. Copy .env.example to .env and add a key.

ERROR:    Application startup failed. Exiting.
```

## One log line per run

Write one structured line when a run ends, whatever the outcome: run id, tenant, duration, status, steps, tokens.
That line answers most operational questions: who spends most, how often do we hit the step limit, what is the
slowest 5%? Start the status as `cancelled` and overwrite it on success or failure. Then a client that disappears
is still counted.

Prompts and answers are a different matter. They hold personal data, so they belong in a tracing system with access
rules and a retention period. See [Module 10](../../10-evals-and-observability/README.md).

## What goes wrong

- **The stream arrives all at once.** Something in between is buffering: a proxy, a compression layer, or curl
  without `-N`. Test against the deployed address, not only localhost.
- **Streams are cut after exactly 60 seconds.** A load balancer closes connections that stay silent for its idle
  timeout. Keep-alive comments prevent it.
- **Conversations in a Python dictionary.** The second container does not have them, and a restart loses them. Keep
  state in a database ([Module 05](../../05-memory-and-state/README.md)).
- **Every user gets the same error text.** "Something went wrong" cannot be acted upon. Say whether to retry, to
  rephrase or to contact support.
- **The client retries a run that took an action.** Now there are two refunds. See [lesson 2](02-reliability.md).

## When not to do this

If a run takes several minutes, or must finish even when the user leaves, do not hold a connection open for it.
Accept a job, return `202` with an id, and let the client ask for the result. If only your own scheduled script
uses the agent, you do not need a service at all. And if the task is one short model call with no tools, a plain
JSON endpoint is enough.

## Check yourself

1. Your `/healthz` takes 3 seconds under load, although it does nothing. What is the likely cause?
2. The provider fails after you have streamed half an answer. What does the client receive?
3. Why should `/readyz` not call the model?
4. Why refuse the ninth run when you could let it wait in a list?
5. A user closes the tab. Which endpoint stops spending, and why?

<details><summary>Answers</summary>

1. Something blocks the event loop: a synchronous model call, a tool or a database driver inside an `async def`.
2. The status is already 200, so an `error` event with a stable code. If the connection itself broke, the client
   sees a stream that ends without `answer`, and must treat that as a failure.
3. An outage at the provider would make every container look unhealthy at once, and the platform would restart or
   remove all of them.
4. Waiting runs hold connections and memory, and their users' patience runs out before their turn. A quick refusal
   with `Retry-After` lets the client decide. If waiting is acceptable, use a real queue.
5. The streaming one. It writes during the run and notices that the connection is closed. The JSON endpoint writes
   only at the end.

</details>

**Next:** [Reliability](02-reliability.md). You can also build [lab 1](../labs/lab01_agent_api/README.md) now.

## Further reading

- [FastAPI: Server-Sent Events](https://fastapi.tiangolo.com/tutorial/server-sent-events/). Covers resuming with
  `Last-Event-ID` too.
- [AWS: 502 errors and idle timeouts on load
  balancers](https://repost.aws/knowledge-center/elb-fix-high-latency-on-alb)
