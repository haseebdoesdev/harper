# 2. The protocol on the wire

An SDK hides the messages, and most days that is what you want. But when a server "does not show up", or a call hangs, or a proxy returns a 400 that no log explains, you have to read the traffic. This lesson shows what is in it. Everything here was captured from the official Python SDK (version 2.4.1) and is shortened only where marked with `…`.

In [lab 3](../labs/lab03_wire_protocol/README.md) you will write both ends yourself. If you like to learn from the bottom up, do that lab straight after this lesson.

## The envelope: JSON-RPC 2.0

MCP messages are JSON-RPC 2.0, a small older standard for calling a named method with parameters. There are three kinds of message:

- A **request** has an `id` and a `method`. It must get exactly one response.
- A **response** has the same `id`, and either a `result` or an `error`.
- A **notification** has a `method` and no `id`. It never gets an answer, not even if it is wrong.

The `id` is chosen by the sender and lets it match answers to questions, since several requests can be in progress at once and answers can arrive in any order.

Over stdio, each message is one line of JSON followed by a newline. That is the entire framing. JSON escapes a newline inside a string as `\n`, so a serialized message is always a single line.

## A conversation, message by message

A client starts a weather server and calls a tool. Lines marked `>` go to the server and `<` come back.

### Discovery

```text
> {"jsonrpc":"2.0","id":1,"method":"server/discover","params":{"_meta":{
    "io.modelcontextprotocol/protocolVersion":"2026-07-28",
    "io.modelcontextprotocol/clientInfo":{"name":"mcp","version":"0.1.0"},
    "io.modelcontextprotocol/clientCapabilities":{"elicitation":{"form":{},"url":{}}}}}}

< {"jsonrpc":"2.0","id":1,"result":{
    "resultType":"complete",
    "supportedVersions":["2026-07-28"],
    "capabilities":{"tools":{"listChanged":true},"resources":{…},"prompts":{…}},
    "instructions":"Demo server.",
    "ttlMs":0,"cacheScope":"private",
    "_meta":{"io.modelcontextprotocol/serverInfo":{"name":"demo","version":"1.0.0"}}}}
```

(Line breaks added for reading. On the wire each message is one line.)

Look at `_meta` in the request. **Every** request carries it, with the protocol version and the client's capabilities. A request without them is rejected with error -32602. There is no login, no handshake and no session: a server can answer any request without having seen an earlier one. The spec calls this *stateless*, and it is what lets a remote server run behind an ordinary load balancer.

`capabilities` says what each side supports. This client can show forms to a person (`elicitation`), and this server has tools, resources and prompts. Neither side should use a feature the other did not declare.

Servers must support `server/discover`. Clients may skip it and start with the call they want.

`ttlMs` and `cacheScope` tell the client how long it may cache this answer, and whether the cached copy may be shared between users. `0` and `private` mean: do not cache.

The server's name and version are what the server claims about itself. Log them, but never base a security decision on them.

### Listing tools

`tools/list` returns the definitions. It has the fields you would expect:

```json
{"name": "weather",
 "description": "Current weather.",
 "inputSchema": {"type": "object",
   "properties": {"city": {"type": "string", "description": "City name"}},
   "required": ["city"]},
 "outputSchema": {"type": "object", "title": "W",
   "properties": {"city": {"type": "string"}, "c": {"type": "number"}},
   "required": ["city", "c"]}}
```

A long list may come in pages. The result then has a `nextCursor`, which the client sends back as `cursor` until no `nextCursor` arrives. A client that ignores it loses tools without any error.

### Calling a tool

```text
> {"jsonrpc":"2.0","id":3,"method":"tools/call","params":{
    "name":"weather","arguments":{"city":"Oslo"},"_meta":{…}}}

< {"jsonrpc":"2.0","id":3,"result":{
    "resultType":"complete",
    "content":[{"type":"text","text":"{\"city\":\"Oslo\",\"c\":3.5}"}],
    "structuredContent":{"city":"Oslo","c":3.5},
    "isError":false,"_meta":{…}}}
```

The result carries the same data twice. `content` is a list of blocks for the model to read: text, images, audio, or links to resources. `structuredContent` is JSON for programs, and follows the tool's `outputSchema`. A server that returns structured content should also return it as text, because some hosts only read `content`.

## Two kinds of failure

This distinction is the most useful thing in this lesson. When a tool cannot do its job, the *request* still succeeded:

```text
< {"jsonrpc":"2.0","id":4,"result":{
    "content":[{"type":"text","text":"Error executing tool weather: no such city; try Oslo"}],
    "isError":true, …}}
```

That is a **tool execution error**: a normal result with `isError: true`. It goes to the model, which reads "try Oslo" and calls again.

A **protocol error** is different. The message itself was wrong, and the answer has `error` in place of `result`:

```text
< {"jsonrpc":"2.0","id":15,"error":{"code":-32602,
    "message":"Unknown resource: zzz://q","data":{"uri":"zzz://q"}}}
```

This is for the *program* that sent the request. The codes you will meet:

| Code | Meaning | Usual cause |
| --- | --- | --- |
| -32700 | Parse error | Something that is not JSON |
| -32600 | Invalid request | JSON, but not a JSON-RPC message |
| -32601 | Method not found | The server does not support this feature |
| -32602 | Invalid params | Missing `_meta`, unknown resource, bad arguments |
| -32603 | Internal error | A bug in the server |
| -32020 | Header mismatch | HTTP headers disagree with the body |
| -32021 | Missing client capability | The server needs something the client did not declare |
| -32022 | Unsupported protocol version | See below |

Which kind should bad arguments be? The spec asks for tool input validation to come back as an execution error, because the model can fix its arguments if it sees the message. For an *unknown tool name* the spec shows a protocol error, but SDK 2.4.1 returns `isError: true` with the text `Unknown tool: nope`. A client should therefore handle both.

## Asking the person: a call in two rounds

A server cannot send requests to a client. So how does it ask "are you sure?" in the middle of a call? It ends the call early, with a question:

```text
< {"jsonrpc":"2.0","id":8,"result":{
    "resultType":"input_required",
    "inputRequests":{"confirm":{
       "method":"elicitation/create",
       "params":{"mode":"form","message":"Delete Oslo?","requestedSchema":{…}}}},
    "requestState":"v1.tiIAN00q…"}}
```

The client asks the person, then sends the **original call again**, with a new `id`, the answers, and the `requestState` string exactly as it came:

```text
> {"jsonrpc":"2.0","id":9,"method":"tools/call","params":{
    "name":"delete","arguments":{"city":"Oslo"},
    "inputResponses":{"confirm":{"action":"accept","content":{"confirm":true}}},
    "requestState":"v1.tiIAN00q…","_meta":{…}}}
```

(I shortened the key, which the SDK generates.) The spec calls this pattern *multi round-trip requests*. The server keeps nothing in memory between the two rounds. Whatever it must remember travels in `requestState`. Because that string passes through the client, a server must treat it as something an attacker may have changed. The SDK protects it for you. If you write your own, sign it and tie it to the user, the request and an expiry time.

One consequence for your code: a tool may start twice for one logical call. Ask first and act afterwards, so nothing happens twice.

This is also why every result has a `resultType`. A client must check it, and must treat a missing one as `complete`, for older servers.

## Progress, cancelling and changes

If the client includes a `progressToken` in `_meta`, the server may send notifications while it works:

```text
< {"jsonrpc":"2.0","method":"notifications/progress","params":{
    "progressToken":10,"progress":1,"total":2,"message":"half"}}
```

They arrive *before* the response, on the same stream. A client that assumes the next line is its answer breaks here. Read until you see your `id`.

To cancel over stdio, the client sends `notifications/cancelled` with the request's id. Over HTTP it closes the response stream.

If a client wants to know when the server's tool list changes, it opens a `subscriptions/listen` request and keeps it open. Notifications arrive on that request's stream.

## The two transports

### stdio

- The host starts the process. The server reads stdin and writes stdout.
- **Only protocol messages may go to stdout.** Logs go to stderr.
- To stop a server, close its stdin and wait. If it does not exit, send SIGTERM and then SIGKILL.

The classic bug is a stray `print()`. Here is a server that prints "starting" before it begins to serve. The client tries to parse that as a message:

```text
pydantic_core._pydantic_core.ValidationError: 1 validation error for union[JSONRPCRequest,…]
  Invalid JSON: expected value at line 1 column 1 [type=json_invalid, input_value='starting', …]
```

This client logged the error and carried on, but others give up. Version 2 of the Python SDK also moves stray prints away from the protocol stream *while the server is running*. Neither saves you in another language or with another client, so use `logging`, which writes to stderr.

### Streamable HTTP

There is one URL. Every message is a POST with one JSON-RPC message as its body. The server answers with plain JSON, or with an event stream if it wants to send progress first. A notification gets `202 Accepted` and no body.

The client repeats the important parts of the body in headers:

```text
POST /mcp HTTP/1.1
Content-Type: application/json
Accept: application/json, text/event-stream
MCP-Protocol-Version: 2026-07-28
Mcp-Method: tools/call
Mcp-Name: weather
```

This lets a gateway route, rate-limit or block calls without parsing JSON. It also creates a risk: what if a request says `Mcp-Name: weather` in the header and `delete_all` in the body? The gateway approves one thing and the server does another. So the server **must** compare them:

```text
HTTP/1.1 400 Bad Request
{"jsonrpc":"2.0","id":1,"error":{"code":-32020,
  "message":"mcp-name header does not match the request body's 'name' parameter"}}
```

HTTP headers cannot safely carry every character, so a name like `Hello, 世界` is sent as `=?base64?SGVsbG8sIOS4lueVjA==?=`.

Some more answers I got from the SDK's server, each worth recognizing in a log:

| Request | Answer |
| --- | --- |
| Unknown method | 404, code -32601 |
| `MCP-Protocol-Version: 2099-01-01` | 400, code -32022, with the supported versions |
| `GET` | 405, `allow: POST` |
| `Origin: https://evil.example` | 403 `Invalid Origin header` |
| `Host: evil.example` | 421 `Invalid Host header` |

The last two protect servers on your own machine from web pages you visit. Lesson 5 explains the attack.

## Versions, and the older protocol you will still meet

A version is a date. A client that asks for one the server does not support gets a list to choose from:

```text
{"code":-32022, …, "data":{"supported":["2026-07-28"],"requested":"2099-01-01"}}
```

Revisions up to 2025-11-25 worked differently, and many servers and hosts still use them. They begin with a handshake:

```text
> {"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25",
    "capabilities":{},"clientInfo":{"name":"mcp","version":"0.1.0"}}}
< {"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2025-11-25","capabilities":{…},
    "serverInfo":{"name":"demo","version":"1.0.0"},"instructions":"Demo server."}}
> {"jsonrpc":"2.0","method":"notifications/initialized"}
> {"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"weather","arguments":{"city":"Oslo"}}}
```

| | Up to 2025-11-25 ("legacy") | 2026-07-28 ("modern") |
| --- | --- | --- |
| Start | `initialize`, then `notifications/initialized` | none; optional `server/discover` |
| Version and capabilities | agreed once per connection | in `_meta` of every request |
| HTTP session | `Mcp-Session-Id` header | none |
| Server asks the person | server sends a request to the client | `input_required` result, then retry |
| Results | no `resultType` | `resultType` required |

An even older HTTP transport with two endpoints, known as HTTP+SSE, is deprecated. If a server's URL ends in `/sse`, that is probably what it speaks.

You rarely handle this yourself. SDK 2 servers answer both kinds of client, and `Client(…)` tries the modern form first and falls back. You need the table when reading logs, and when an old tutorial describes messages you cannot find.

## What goes wrong

- **The server never answers.** Its output is stuck in a buffer. Flush after every message.
- **It works in the terminal and not in the host.** The host starts it with a different working directory and environment. Use absolute paths and pass variables explicitly.
- **State kept in a global variable.** It works over stdio with one client, and then leaks between users over HTTP. If calls belong together, return a handle such as `basket_id` from the first and take it as an argument in the next. Check on every use that the caller owns it.
- **Retrying a call after a timeout.** The server may have done the work. Only retry tools that are safe to repeat.

To look at live traffic, use the [MCP Inspector](https://modelcontextprotocol.io/docs/2026-07-28/tools/inspector), a web interface for calling a server by hand, or put a small script between client and server that copies each line to a file. The captures in this lesson were made that way.

## When not to work at this level

Writing the protocol by hand is good for learning, for debugging, and for a language without an SDK. For production, use an SDK: version fallback, signed request state, cancelling and header encoding are all places where a homemade version is slightly wrong for a long time before anyone notices.

## Check yourself

1. A tool cannot find the file it was asked for. Protocol error or execution error? Why does it matter?

<details><summary>Answer</summary>

Execution error: a result with `isError: true`. The model sees it and can try another path. A protocol error is addressed to the client program, and the host may not show it to the model at all.

</details>

2. You send request 5 and the next line you read has no `id`. What is it, and what do you do?

<details><summary>Answer</summary>

A notification, probably progress. Handle or ignore it, and keep reading until you find the response with id 5.

</details>

3. Why can a 2026-07-28 server run behind a load balancer that sends each request to a random machine?

<details><summary>Answer</summary>

Every request carries its version and capabilities, and there is no session. Anything that must survive between requests is in an explicit handle or in `requestState`, so any machine can answer.

</details>

4. Why must a server reject a request whose `Mcp-Name` header differs from the body?

<details><summary>Answer</summary>

A gateway may have made its decision from the header. If the server then acts on the body, a caller can get a forbidden call past the gateway by lying in the header.

</details>

## Further reading

- [Specification 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28): start with Base Protocol, then Transports.
- [Multi round-trip requests](https://modelcontextprotocol.io/specification/2026-07-28/basic/patterns/mrtr): the rules for `input_required` and `requestState`.
- [Versioning](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning): how modern and legacy sides find a common version.
- [JSON-RPC 2.0](https://www.jsonrpc.org/specification): short and readable.

Next: [Building servers](03-building-servers.md), or go straight to [lab 3](../labs/lab03_wire_protocol/README.md).
