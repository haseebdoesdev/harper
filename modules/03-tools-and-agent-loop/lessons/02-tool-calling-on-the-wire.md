# 2. Tool calling on the wire

Frameworks make tool calling look like the model reaches into your program and runs a function. It
does not. A language model reads tokens and writes tokens. This lesson opens up the HTTP requests so
you can see what is really exchanged. When an agent misbehaves, this is the level at which you will
debug it.

## The problem

You want a model to be able to say "please run `get_weather` with `city = Oslo`", and you want your
program to understand it every time. You could ask for that in the prompt and parse the reply. People
did, and [lesson 6](06-react.md) shows how fragile it is. Providers therefore made it part of the API:

1. You **describe** your functions in the request, as data.
2. The model, trained for this, can reply with a **structured request** to call one.
3. You run it and send the **result** back in a new request.

*Tool calling*, *tool use* and *function calling* are three names for this.

```mermaid
sequenceDiagram
    participant C as Your code
    participant M as Model API
    C->>M: question + tool definitions
    M-->>C: stop reason "tool use": get_weather(Oslo), get_weather(Rome)
    Note over C: validate, run both functions
    C->>M: the whole conversation again + both results
    M-->>C: stop reason "end": "Rome is warmer"
```

Two requests for one question. The API is stateless: it does not remember the first request when the
second arrives, so you send the conversation again.

## Request 1: describe the tools

We will follow one question all the way through: *"Which is warmer right now, Oslo or Rome?"* The
request bodies below were captured by pointing the official SDKs at a local server and printing what
arrived. Pydantic's extra `title` keys and the `cache_control` setting are removed for readability.
The responses are written by hand in the documented format, with shortened IDs.

This is the body sent to Anthropic's `POST /v1/messages`:

```json
{
  "model": "claude-opus-5-6",
  "max_tokens": 16000,
  "messages": [
    {"role": "user", "content": "Which is warmer right now, Oslo or Rome?"}
  ],
  "tools": [
    {
      "name": "get_weather",
      "description": "Get the current weather for a city.",
      "input_schema": {
        "type": "object",
        "properties": {
          "city": {"type": "string", "description": "City name, e.g. Oslo"}
        },
        "required": ["city"],
        "additionalProperties": false
      }
    }
  ]
}
```

A tool definition has three parts, and the model sees all three:

- **`name`** identifies the tool.
- **`description`** is prompt text. It is how the model decides *whether* and *when* to call.
- **`input_schema`** is [JSON Schema](https://json-schema.org/understanding-json-schema/reference/object),
  a standard way to describe the shape of JSON data. `properties` lists the arguments, `required` says
  which must be present, and `additionalProperties: false` forbids inventing others.

The function's code is not in there. The model has no idea how `get_weather` works, only what you
wrote about it. Definitions also cost input tokens on *every* request. On top of your own text, the
provider adds a short hidden instruction that teaches the model the calling format: Anthropic
documents 285 tokens for Claude Opus 5.6 (December 2026).

## Response 1: the model asks

```json
{
  "id": "msg_1",
  "type": "message",
  "role": "assistant",
  "model": "claude-opus-5-6",
  "content": [
    {"type": "text", "text": "I'll check both cities."},
    {"type": "tool_use", "id": "toolu_01A", "name": "get_weather", "input": {"city": "Oslo"}},
    {"type": "tool_use", "id": "toolu_01B", "name": "get_weather", "input": {"city": "Rome"}}
  ],
  "stop_reason": "tool_use",
  "usage": {"input_tokens": 400, "output_tokens": 90}
}
```

Read it slowly, because every field matters to your loop:

- **`content` is a list of blocks.** Text and tool requests can be mixed. Code that reads
  `content[0].text` breaks as soon as the first block is something else.
- **`stop_reason: "tool_use"`** says the model paused because it is waiting for you.
- **Each request has an `id`.** You must quote it when you answer.
- **There are two calls.** They do not depend on each other, so the model asked for both at once
  (*parallel tool calls*). You may run them at the same time.

Nothing has happened yet. If your program exits here, no weather was fetched.

## Request 2: send the results

You run the function twice, then send the entire conversation again with two additions:

```json
{
  "model": "claude-opus-5-6",
  "max_tokens": 16000,
  "tools": ["... same as before ..."],
  "messages": [
    {"role": "user", "content": "Which is warmer right now, Oslo or Rome?"},
    {
      "role": "assistant",
      "content": [
        {"type": "text", "text": "I'll check both cities."},
        {"type": "tool_use", "id": "toolu_01A", "name": "get_weather", "input": {"city": "Oslo"}},
        {"type": "tool_use", "id": "toolu_01B", "name": "get_weather", "input": {"city": "Rome"}}
      ]
    },
    {
      "role": "user",
      "content": [
        {
          "type": "tool_result",
          "tool_use_id": "toolu_01A",
          "content": "{\"temp_c\": -4, \"sky\": \"snow\"}",
          "is_error": false
        },
        {
          "type": "tool_result",
          "tool_use_id": "toolu_01B",
          "content": "{\"temp_c\": 12, \"sky\": \"clear\"}",
          "is_error": false
        }
      ]
    }
  ]
}
```

The rules here cause most beginner errors:

- **Echo the assistant turn unchanged.** Include all of its blocks. Models that reason before
  answering attach signed `thinking` blocks, and rebuilding the turn from the text and calls alone
  loses them. This is why `aiprep.Message` carries a `native` field.
- **Every call needs exactly one result**, in the very next message. Leave one out and the API rejects
  the request with an error like *"tool_use ids were found without tool_result blocks immediately
  after"*. This applies even when you refused to run the tool or it crashed: then the result says so,
  with `is_error: true`.
- **All results go in one user message**, before any text in that message.
- **Tool results are `user` messages** on this API. The model's side of the conversation is
  `assistant`. Everything that comes from outside the model is `user`.

The model now replies with `stop_reason: "end_turn"` and *"Rome is warmer: 12 C and clear, against -4 C
and snow in Oslo."* The exchange is over.

## The same exchange with OpenAI

OpenAI's Chat Completions API carries the same information in a slightly different layout. It is worth
learning because many other servers, including Ollama and vLLM, copy it. This is the captured second
request:

```json
{
  "model": "gpt-5.4-mini",
  "max_completion_tokens": 16000,
  "messages": [
    {"role": "user", "content": "Which is warmer right now, Oslo or Rome?"},
    {
      "role": "assistant",
      "content": null,
      "tool_calls": [
        {
          "id": "call_a",
          "type": "function",
          "function": {"name": "get_weather", "arguments": "{\"city\": \"Oslo\"}"}
        },
        {
          "id": "call_b",
          "type": "function",
          "function": {"name": "get_weather", "arguments": "{\"city\": \"Rome\"}"}
        }
      ]
    },
    {"role": "tool", "tool_call_id": "call_a", "content": "{\"temp_c\": -4, \"sky\": \"snow\"}"},
    {"role": "tool", "tool_call_id": "call_b", "content": "{\"temp_c\": 12, \"sky\": \"clear\"}"}
  ],
  "tools": [
    {
      "type": "function",
      "function": {
        "name": "get_weather",
        "description": "Get the current weather for a city.",
        "parameters": {
          "type": "object",
          "properties": {
            "city": {"type": "string", "description": "City name, e.g. Oslo"}
          },
          "required": ["city"],
          "additionalProperties": false
        }
      }
    }
  ]
}
```

OpenAI also has the newer Responses API, where a conversation is a flat list of *items*. A call is an
item `{"type": "function_call", "call_id": ..., "name": ..., "arguments": "..."}` and you answer with
`{"type": "function_call_output", "call_id": ..., "output": "..."}`.

| | Anthropic Messages | OpenAI Chat Completions | OpenAI Responses |
|---|---|---|---|
| Schema key | `input_schema` | `function.parameters` | `parameters` |
| The call | `tool_use` block in `content` | entry in `tool_calls` | `function_call` item |
| Arguments | JSON object | JSON **as a string** | JSON **as a string** |
| The result | `tool_result` block, `user` role | `tool` role message | `function_call_output` item |
| Match by | `tool_use_id` | `tool_call_id` | `call_id` |
| Signals a call | `stop_reason: "tool_use"` | `finish_reason: "tool_calls"` | the item's presence |
| Mark a failure | `is_error: true` | say so in the text | say so in the text |

Arguments as a string is the difference that bites. You must run `json.loads` on them, and it can
fail, because a model wrote that string.

The concepts are the same three every time: a definition, a request with an ID, a result that quotes
the ID. That is why one small interface can cover all of them.

## The provider-neutral version

`aiprep` maps both formats onto one set of types. The whole exchange looks like this:

```python
from aiprep import FakeLLM, Message, ToolRegistry, call, tool

WEATHER = {"Oslo": {"temp_c": -4, "sky": "snow"}, "Rome": {"temp_c": 12, "sky": "clear"}}


@tool
def get_weather(city: str) -> dict:
    """Get the current weather for a city."""
    return WEATHER[city]


llm = FakeLLM([[call("get_weather", city="Oslo"), call("get_weather", city="Rome")], "Rome."])
messages = [Message.user("Which is warmer right now, Oslo or Rome?")]

first = llm.complete(messages, tools=[get_weather])
print(first.stop_reason, first.tool_calls)

messages.append(first.to_message())
messages += [ToolRegistry([get_weather]).execute(c) for c in first.tool_calls]
second = llm.complete(messages, tools=[get_weather])
print(second.stop_reason, repr(second.text))
print([m.role for m in messages])
```

```text
tool_use [ToolCall(name='get_weather', args={'city': 'Oslo'}, id='call_1'), ToolCall(name='get_weather', args={'city': 'Rome'}, id='call_2')]
end_turn 'Rome.'
['user', 'assistant', 'tool', 'tool']
```

Replace `FakeLLM(...)` with `get_llm()` and it runs against whichever provider you configured. Read
`_request` and `complete` in [`aiprep/llm.py`](../../../aiprep/llm.py) next. They are the translation
you have just seen, and there is not much of it.

## Stop reasons are part of the protocol

A response with tool calls in it is not always safe to act on. Check *why* the model stopped first:

| Meaning | Anthropic | OpenAI Chat | What your loop does |
|---|---|---|---|
| Finished | `end_turn` | `stop` | Return the answer |
| Wants tools | `tool_use` | `tool_calls` | Run them, continue |
| Hit your output limit | `max_tokens` | `length` | **Do not run tools**: arguments may be cut off |
| Declined | `refusal` | `content_filter`, or a `refusal` field | Stop and report |

The third row deserves an example. Suppose the model is writing
`delete_files(paths=["build/tmp", "build/cache"])` and hits the limit after the first path. Lenient JSON
parsers will happily close the brackets for you and hand over a valid-looking call with different
contents. Only the stop reason tells you it is incomplete. `aiprep` discards tool calls unless the
model really stopped to use a tool.

There are further reasons you will meet as you use more features, such as Anthropic's `pause_turn` for
long-running server tools. Treat any value you do not recognise as "stop", never as "finished".

## Controlling the choice

By default the model decides whether to call a tool. `tool_choice` changes that:

- **auto**: the model decides. This is the default, and right for agents.
- **none**: no tools this turn, for example to force a final summary.
- **required** (OpenAI) or **any** (Anthropic): at least one call.
- **a specific tool**: call exactly this one.

Check support before relying on forced calls. As of December 2026, Anthropic's newest models,
including Claude Opus 5.6, reject both forced forms with a 400 error. If you were forcing a call only
to get JSON back, use structured outputs instead
([module 02](../../02-prompt-and-context-engineering/README.md)).

## Will the arguments match the schema?

Usually, but by default this is a trained habit and not a guarantee. Models sometimes send `"3"` for `3`,
or omit a field. Two defences, and you want both:

- **Strict mode.** Set `strict: true` on the tool and the provider constrains generation to your
  schema. Every object then needs `additionalProperties: false`. OpenAI also requires every property to
  be listed in `required`, so optional values are expressed as "string or null". Strict modes accept only part of JSON Schema: Anthropic's,
  for example, does not support numeric limits such as `minimum`.
- **Validation in your code.** Always. A schema can say that `order_id` is a string. It cannot say that
  the order exists, or that this customer owns it.

```python
from aiprep import ToolCall

registry = ToolRegistry([get_weather])
for args in ({"city": "Oslo"}, {"town": "Oslo"}, {"city": "Atlantis"}):
    result = registry.execute(ToolCall("get_weather", args, id="x"))
    print(result.is_error, "|", result.content)
```

```text
False | {"temp_c": -4, "sky": "snow"}
True | Invalid arguments: city: Field required; town: Extra inputs are not permitted
True | KeyError: 'Atlantis'
```

The second result is good: it names both problems. The third is poor. `KeyError: 'Atlantis'` tells the
model something broke, but not what to do about it. [Lesson 4](04-designing-tools.md) fixes that.

## Who runs the tool?

Everything above describes **client tools**, which your code runs. Providers also offer **server
tools**, such as web search and code execution, which run on their machines. You enable one in the
request and its results appear inside the same response, with no round trip through you. Server tools
are convenient, but you cannot intercept, log or approve each call the way you can with your own.

## Debugging at this level

When an agent does something baffling, print the exact request and read it as if you were the model.
Most mysteries end here: the tool result was an empty string, the description contradicted the system
prompt, or the history was missing a turn. `FakeLLM` records every request for this purpose:

```python
for turn, request in enumerate(llm.requests, 1):
    print(
        f"request {turn}: {len(request['messages'])} messages, "
        f"tools {[t.name for t in request['tools']]}"
    )
print(llm.requests[1]["messages"][-1].content)
```

```text
request 1: 1 messages, tools ['get_weather']
request 2: 4 messages, tools ['get_weather']
{"temp_c": 12, "sky": "clear"}
```

For real calls, set `ANTHROPIC_LOG=debug` or `OPENAI_LOG=debug` to make the SDK log its requests.
Those logs contain your prompts and tool results, so keep them away from shared systems.

## Check yourself

1. The model requests three calls. The second one fails with a network error. What do you send back?

<details><summary>Answer</summary>

Three results in one message, in answer to the three IDs. The second has `is_error: true` and a message
explaining what failed and whether retrying makes sense. Sending only two results makes the request
invalid.
</details>

2. Why must you resend the tool definitions on the second request, when the model has already made its
   call?

<details><summary>Answer</summary>

The API is stateless, so the definitions exist only if they are in this request. Without them the model
could not make a further call. Changing them mid-conversation also invalidates the prompt cache, since
tools come first in the prompt.
</details>

3. A response has `stop_reason: "max_tokens"` and contains a complete-looking `tool_use` block. Your
   colleague wants to run it "since it parsed fine". What do you say?

<details><summary>Answer</summary>

Parsing does not prove completeness: a truncated list or string can be closed by a tolerant parser and
look valid. Discard the calls, raise the output limit or ask for smaller steps, and retry.
</details>

4. You switch from Anthropic to an OpenAI-compatible server and get `TypeError: string indices must be
   integers` when reading a call's arguments. What happened?

<details><summary>Answer</summary>

OpenAI's format delivers arguments as a JSON-encoded string, not an object. Decode them with
`json.loads` and handle the case where decoding fails.
</details>

**Next:** do [lab 01](../labs/lab01_tool_decorator/README.md) to build the tool layer yourself, then
read [3. The agent loop](03-the-agent-loop.md).

## Further reading

- Anthropic, [Tool use overview](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview)
  and [Handle tool calls](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls).
- OpenAI, [Function calling](https://developers.openai.com/api/docs/guides/function-calling).
- [Understanding JSON Schema: object](https://json-schema.org/understanding-json-schema/reference/object).
