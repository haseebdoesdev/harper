# 4. Model APIs, streaming and errors

## The problem

The first call to a model API takes five lines. The ten-thousandth call is different. It hits a rate limit, or the connection drops halfway through an answer, or the reply arrives with status 200 but stops in the
middle of a word. Code written for the first call handles none of this, and the third case does not even raise an exception.

This lesson covers what travels over the wire, how to tell why a reply ended, how streaming works, and what to do when things fail.

## What travels over the wire

A model API is an ordinary HTTPS endpoint. You POST JSON and get JSON back. For Anthropic's Messages API:

```bash
curl https://api.anthropic.com/v1/messages \
  -H "content-type: application/json" \
  -H "x-api-key: $ANTHROPIC_API_KEY" \
  -H "anthropic-version: 2026-10-21" \
  -d '{
    "model": "claude-opus-5-6",
    "max_tokens": 16000,
    "system": "You answer in one sentence.",
    "messages": [{"role": "user", "content": "What is a token?"}]
  }'
```

The reply, shortened:

```json
{
  "id": "msg_...",
  "role": "assistant",
  "content": [{"type": "text", "text": "A token is a small chunk of text ..."}],
  "stop_reason": "end_turn",
  "usage": {"input_tokens": 21, "output_tokens": 19}
}
```

OpenAI's Chat Completions API carries the same information in a different shape:

| | Anthropic Messages | OpenAI Chat Completions |
|---|---|---|
| Instructions | top-level `system` field | a message with role `system` or `developer` |
| Reply text | `content`, a list of typed blocks | `choices[0].message.content`, a string |
| Why it stopped | `stop_reason` | `choices[0].finish_reason` |
| Tool result | a block inside a `user` message | a message with role `tool` |
| Tokens | `usage.input_tokens`, `output_tokens` | `usage.prompt_tokens`, `completion_tokens` |

Many servers copy the second format, among them Ollama and vLLM. That is why one "OpenAI-compatible" client reaches so many models. OpenAI also has a newer Responses API with its own shape.

There is one trap in that table. Anthropic's `content` is a **list of blocks**, and the first is not always text. A reasoning model may put a `thinking` block first, and a tool call is a `tool_use` block. So
`response.content[0].text` works in a demo and breaks later. Check each block's `type`.

### Roles

- **system** holds your standing instructions as the developer. Models are trained to give them more weight than user text, but this is a tendency and not a security boundary.
- **user** is input from outside.
- **assistant** is what the model said earlier. You send it back, because the API is stateless.

### Why this course has a wrapper

You saw `aiprep.get_llm()` in module 00. It is a thin layer over the official SDKs that translates both formats into one. `llm.complete(...)` returns an `LLMResponse` with `text`, `tool_calls`, `stop_reason` and `usage`. Read
[`aiprep/llm.py`](../../../aiprep/llm.py) now: having seen both wire formats, you will recognize everything in it.

One detail there is worth noticing. When an assistant turn goes back to Anthropic, the wrapper returns the *original* content blocks and does not rebuild them from the text. Reasoning blocks carry a signature, and the API checks that they come back
unchanged.

## Why did it stop?

Every reply says why generation ended. **Check this before you use the text.** A truncated answer and a complete one both arrive with status 200.

| Meaning | Anthropic | OpenAI | `aiprep` | What to do |
|---|---|---|---|---|
| finished | `end_turn`, `stop_sequence` | `stop` | `end_turn` | use the answer |
| wants a tool | `tool_use` | `tool_calls` | `tool_use` | run it, send the result back |
| hit the output limit | `max_tokens` | `length` | `max_tokens` | treat as incomplete: raise the limit or ask for less |
| declined | `refusal` | `content_filter`, or a `refusal` field | `refusal` | do not retry unchanged; show a sensible message or use another model |
| anything else | e.g. `pause_turn`, `model_context_window_exceeded` | | `other` | consult the provider's documentation |

(Checked December 2026. New values get added, so your code needs a default branch.)

Here is what ignoring it looks like. The model was writing JSON and ran out of room:

```python
from aiprep import FakeLLM, LLMError, LLMResponse
from pydantic import BaseModel


class City(BaseModel):
    name: str


llm = FakeLLM([LLMResponse(text='{"name": "Osl', stop_reason="max_tokens")])
try:
    llm.parse("Capital of Norway?", City)
except LLMError as e:
    print(e)
```

```text
no usable output: stopped with 'max_tokens'
```

`parse` checks the stop reason first, so the error names the real cause. Without the check you would get "invalid JSON", and you would spend an afternoon improving a prompt that was never the problem. Free text is worse still: "The contract may be
terminated only if" looks like a sentence, and nobody notices.

## Streaming

A 600-token answer at 60 tokens per second takes ten seconds. Without streaming, the user looks at a spinner for all ten. With streaming, they start reading after perhaps one. The total time is the same, but the experience is not.

Set `stream: true`, and the server keeps the connection open and sends **server-sent events** (SSE), a simple text format. This is a real stream from Anthropic's documentation, shortened:

```text
event: message_start
data: {"type": "message_start", "message": {"usage": {"input_tokens": 25, "output_tokens": 1}}}

event: content_block_start
data: {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}

event: content_block_delta
data: {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Hello"}}

event: content_block_delta
data: {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "!"}}

event: content_block_stop
data: {"type": "content_block_stop", "index": 0}

event: message_delta
data: {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 15}}

event: message_stop
data: {"type": "message_stop"}
```

Each event ends with a blank line. The text arrives in **deltas**, small additions that you append. The stop reason comes only at the end, so while streaming you cannot know whether the answer will be complete.

To show there is no magic, here is a parser for the text:

```python
import json

raw = """event: content_block_delta
data: {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Hello"}}

event: content_block_delta
data: {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "!"}}

event: message_delta
data: {"type": "message_delta", "delta": {"stop_reason": "end_turn"}}

"""

for block in raw.strip().split("\n\n"):
    data = json.loads(next(line[6:] for line in block.split("\n") if line.startswith("data: ")))
    if data["type"] == "content_block_delta":
        print(data["delta"]["text"], end="")
    elif data["type"] == "message_delta":
        print("\n[stopped:", data["delta"]["stop_reason"] + "]")
```

```text
Hello!
[stopped: end_turn]
```

In real code let the SDK do this, because events can be split across network packets. With `aiprep` it is one loop:

```python
from aiprep import get_llm

llm = get_llm(fallback=["Streaming shows text as it is written."])
for text in llm.stream("Explain streaming in one sentence."):
    print(text, end="", flush=True)
print()
```

`flush=True` matters, because otherwise Python holds the output back until the line is complete.

Two numbers describe a streaming system. **Time to first token** (TTFT) is how long users wait before anything happens. **Tokens per second** is how quickly the text then flows. Reasoning models have a long TTFT, because they think first, so show the user that
something is going on.

**When not to stream:** when a program, and not a person, reads the output. A classifier or JSON extractor needs the entire answer anyway. There is one exception. For very long outputs, stream even if you then wait for the end, because a connection that is silent for many
minutes tends to be cut by something along the way.

## When calls fail

Calls fail in two ways: temporarily and permanently. The distinction decides everything, because repeating a permanent failure wastes time, and giving up on a temporary one loses work.

| Status | Meaning | Retry? |
|---|---|---|
| 400 | malformed request, or too long | no: fix the request |
| 401, 402, 403 | bad key, billing, no permission | no: fix the account |
| 404 | wrong model name or address | no |
| 408, 409 | timeout, conflict | yes |
| 413 | request too large | no: shrink it |
| 429 | rate limit | yes, after waiting |
| 500, 502, 503, 504 | trouble on the server | yes |
| 529 | overloaded (Anthropic) | yes, patiently |
| no response | connection failed or timed out | yes |

There are exceptions. Anthropic, for example, also returns 429 when an account reaches its monthly spending cap, and no amount of waiting fixes that. This is one reason why retries need a limit.

### Rate limits

Providers limit how many requests and how many tokens you may use per minute. A single agent rarely reaches the limits, but fifty running in parallel do. On a 429 the response often has a `retry-after` header with the number of seconds to wait. Respect it. Asking
sooner is pointless.

### Backoff with jitter

Suppose a server is overloaded, and a thousand clients all get an error at the same moment. If each waits exactly one second, all thousand return together and knock it over again. The solution has two parts.

**Exponential backoff:** wait longer after every failure, up to a limit, e.g. 0.5, 1, 2, 4, 8 seconds.

**Jitter:** make the wait random, so that the clients spread out. The variant called *full jitter* picks a random time between zero and the backoff value:

```python
import random


def backoff(attempt, base=0.5, cap=20.0):
    return random.uniform(0, min(cap, base * 2**attempt))
```

It looks odd that the wait may be near zero, but AWS's simulations showed that full jitter needs clearly less total work from the server than waiting without jitter.

### Limits on retrying

Always set a maximum number of attempts **and** a total deadline. Four retries that each wait for a 60-second timeout keep a user waiting five minutes. After 20 seconds, that user has gone, and you are still paying.

Also watch out for **retries on top of retries**. The Anthropic and OpenAI SDKs already retry twice by default. If your wrapper makes five attempts, and each is three attempts inside the SDK, that is 15 requests to a server that is already struggling. If a queue outside
retries three times as well, it is 45. Retry in one layer, and switch it off in the others: `anthropic.Anthropic(max_retries=0)`.

### Failure in mid-stream

This is the awkward case. The stream breaks after half the answer. You cannot simply start again, because the user has already seen the first half, and the second attempt will be worded differently.

- **Nothing delivered yet:** retry. Nobody will notice.
- **Text already delivered:** stop and tell the caller what arrived. The application decides whether to clear the screen and begin again, or to show the partial text with a "try again" button.

An error can also arrive *inside* a stream that began with status 200, as an `error` event. The status code told you only that the stream had started.

### Is it safe to repeat?

Repeating a model call costs money but does no harm. Repeating an *action* may. If an agent sends an email and the connection fails before the result is recorded, a retry sends it twice. The remedy is **idempotency**, which [module 12](../../12-production/README.md) covers.
For now, remember: retry the thinking freely, and the doing carefully.

## Several calls at once

Model calls spend their time waiting for a network, so independent calls should overlap:

```python
import asyncio, time
from aiprep import FakeLLM


class Slow(FakeLLM):
    def complete(self, *a, **k):
        time.sleep(0.5)
        return super().complete(*a, **k)


async def main():
    llm = Slow(lambda m: m[-1].content.upper())
    start = time.perf_counter()
    answers = await asyncio.gather(*(llm.acomplete(q) for q in ("one", "two", "three", "four")))
    print([a.text for a in answers], f"{time.perf_counter() - start:.1f}s")


asyncio.run(main())
```

```text
['ONE', 'TWO', 'THREE', 'FOUR'] 0.5s
```

Four half-second calls take half a second. With hundreds, limit how many run together with an `asyncio.Semaphore`, or you will create your own rate-limit problem.

## What goes wrong

| Mistake | Consequence |
|---|---|
| not checking the stop reason | cut-off answers presented as complete |
| `except Exception: retry` | a bug in your code is retried five times and then hidden |
| no timeout | one stuck connection blocks a worker for ten minutes, the default in Anthropic's SDK |
| logging the entire request | customer data, and perhaps keys, in your logs |
| not logging the request id | the provider's support cannot help you |

## When not to build this yourself

For a script or a small service, the SDK's own retries are enough. Set a timeout and move on. A wrapper pays off when you need an overall deadline, one policy for several providers, or correct behaviour for broken streams. You will build one in the lab so that you know what
to look for in such a library. [Module 12](../../12-production/README.md) extends it to a gateway with fallback models and circuit breakers.

## Check yourself

1. Your JSON extractor fails on 2% of inputs with "unterminated string", always on the longest documents. What do you check first?
2. Which of these would you retry: 400, 401, 429, 503, `KeyError`?
3. Your service has five attempts, uses an SDK with its default of two retries, and is called by a queue with three attempts. How many requests can one job cause?
4. A user sees "The refund will be" and then the connection breaks. Your colleague suggests to retry silently and append the new text. What is wrong with that?
5. Why is waiting a fixed second after each failure worse than waiting a random time up to a second?

<details>
<summary>Answers</summary>

1. The stop reason. It is probably `max_tokens`: long documents produce long JSON, which gets cut off.
2. 429 and 503. The 400 and 401 will fail again in the same way, and `KeyError` is a bug.
3. 5 × 3 × 3 = 45.
4. The new answer starts from the beginning and is probably worded differently, so the user would read "The refund will be Your refund of $40 will ...". The two halves could even contradict each other.
5. Clients that failed together would retry together, again and again. Randomness spreads them out.

</details>

## Next

[Lab 03: a resilient client](../labs/lab03_resilient_client/README.md), then
[Lesson 5: Choosing models and controlling cost](05-choosing-models-and-cost.md)

## Further reading

- [Errors](https://platform.claude.com/docs/en/api/errors), [stop reasons](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons) and
  [streaming](https://platform.claude.com/docs/en/build-with-claude/streaming), Anthropic.
- [Error codes](https://developers.openai.com/api/docs/guides/error-codes), OpenAI.
- [Exponential backoff and jitter](https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/), AWS Architecture Blog.
- [Server-sent events](https://html.spec.whatwg.org/multipage/server-sent-events.html), the specification.
