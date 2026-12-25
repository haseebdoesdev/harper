# Lab 01: an agent behind HTTP

**Time:** 2.5 to 3 hours. **You need:** [lesson 1](../../lessons/01-serving-agents.md). Basic FastAPI helps
but is not required.

You will put an agent behind an HTTP API that other people's code can depend on. It answers in one piece or
as a live stream, knows who is calling, refuses work it cannot do, and gives every failure a stable code.
[Lesson 5](../../lessons/05-containers-and-cloud.md) packages this exact service in a container.

Work in `starter.py`. The settings, event type, error type, request models and wiring are given. Run all the
tests from the course root:

```bash
uv run pytest modules/12-production/labs/lab01_agent_api
```

One thing you may trip over: this file has no `from __future__ import annotations`. That import turns
annotations into strings, and FastAPI cannot look up a string that names a variable local to `create_app`.
The symptom is a confusing 422 that says a query parameter called `tenant` is missing.

## Step 1: the agent loop as events

Write `run_events`. It is the loop from [Module 03](../../../03-tools-and-agent-loop/README.md), but as an
async generator, so the caller sees each thing as it happens.

- Call `llm.acomplete(...)`, add up `usage`, append the response to `messages`.
- `end_turn`: yield an `answer` event with `text`, `steps`, `input_tokens` and `output_tokens`, then return.
- `tool_use`: for each call, yield `tool_call`, run it, append the result, yield `tool_result`.
- Everything else is a `RunFailed` with a code: `refused`, `truncated`, `upstream_error`, `step_limit` or
  `deadline_exceeded`.

Two details matter. Tools are ordinary blocking functions, so run them with `asyncio.to_thread`, or one slow
tool freezes every other request. And the deadline covers the **whole run**: compute the end time once, then
give each wait only the time that remains.

*Why events:* the JSON endpoint and the streaming endpoint can share one loop. The first ignores everything
except the answer.

*It works when* `-k "events or closing or failures_have or deadline"` passes.

## Step 2: who is calling

Write `authenticate(authorization, api_keys)`. Return the tenant for a valid `Bearer` header and raise a
`401` with a `WWW-Authenticate: Bearer` header for anything else.

Compare keys with `secrets.compare_digest`, and do not stop at the first match. An ordinary `==` returns
sooner when the first characters differ, and that time difference is information.

*Why:* the tenant name goes into the log line for every run. Without it you cannot answer "who spent this?"

*It works when* `-k authenticate` passes.

## Step 3: how much at once

Write `Admission.slot`. It is a FastAPI dependency with a `yield`: code before the `yield` runs before the
endpoint, code after it runs once the response has been sent. Take a slot, yield, give it back in `finally`.
When there is no slot, raise a `503` with `Retry-After: 5`.

*Why refuse:* a run holds memory, a connection and provider quota for a long time. Accepting unlimited runs
makes all of them slow until they all time out. Refusing one is kinder.

*It works when* `-k admission` passes.

## Step 4: the HTTP surface

Write `create_app`:

- a lifespan function that builds the model client at start-up and sets `app.state.ready`
- `GET /healthz`, which says the process is alive, and `GET /readyz`, which says it can take traffic
- `POST /v1/runs`, which returns JSON and maps `RunFailed` to the status in `RunFailed.STATUS`
- `POST /v1/runs/stream`, which sends `started`, then each event, as server-sent events
- one JSON log line per run with the run id, tenant, duration, outcome and tokens

A failure in the stream cannot change the status code, because the `200` has already gone. Send an `error`
event instead. In the log line, start with the status `cancelled` and overwrite it on success or failure. If
the client leaves, neither happens, and the log tells the truth.

*It works when* the whole file passes.

## Step 5: run it for real

The demo runs offline:

```bash
uv run python modules/12-production/labs/lab01_agent_api/solution.py
```

Now start a server. `OFFLINE_DEMO=1` uses a scripted model; leave it out to use the model from your `.env`.
In PowerShell, set the variables with `$env:OFFLINE_DEMO = "1"` first.

```bash
OFFLINE_DEMO=1 API_KEYS="acme:demo-key" \
  uv run uvicorn --app-dir modules/12-production/labs/lab01_agent_api starter:build_app --factory --port 8080
```

From another terminal:

```bash
curl -N localhost:8080/v1/runs/stream \
  -H "Authorization: Bearer demo-key" -H "Content-Type: application/json" \
  -d '{"task": "Where is order A-17?"}'
```

`-N` stops curl from buffering. You should see `started`, `tool_call`, `tool_result` and `answer`.

With a real model, press Ctrl-C in curl halfway through. The server should log `"status": "cancelled"`. Then
do the same with `/v1/runs`, and see what happens instead.

## Stretch goals

- **Stream the text.** Yield a `delta` event for each piece of the answer. `llm.stream` gives you the pieces,
  but not tool calls, so decide when to use it.
- **Rate limits per tenant.** Give each tenant its own limit, so one customer cannot take every slot.
- **Resume.** Give events ids, keep recent ones in memory, and honour the `Last-Event-ID` header.
- **Cancel on disconnect for JSON.** Poll `request.is_disconnected()` alongside the run.
