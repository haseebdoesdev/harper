# Lab 3: The wire protocol

Write an MCP server and an MCP client with nothing but `json` and `subprocess`. Then prove that they are real: the official SDK's client will use your server, and your client will use the official SDK's server.

**You will practise:** JSON-RPC, telling protocol errors from tool errors, framing messages over stdio, matching answers to requests, and the headers of the HTTP transport.

**Before you start:** [lesson 2](../../lessons/02-the-protocol-on-the-wire.md). Keep it open while you work. **Time:** about 3 hours.

## Files

- `starter.py`: your work goes here
- `sdk_server.py`: a small server built with the official SDK, for your client to talk to
- `test_lab.py`: the tests
- `solution.py`: a reference

```bash
uv run pytest modules/07-mcp/labs/lab03_wire_protocol
```

You implement revision 2026-07-28: discovery and tools. Resources, prompts and questions to the user are left out.

## Steps

### Step 1: The envelope

Write `ok` and `error`, then `Server.handle_line` and the first half of `Server.handle`.

- Text that is not JSON: code -32700. Valid JSON that is not a JSON-RPC 2.0 request: -32600. In both cases leave `id` out of the answer, because you do not know it.
- `0` is a valid id. `None` and `True` are not. (In Python, `True` is an `int`. Check for it.)
- A message without an `id` is a notification: return `None`, whatever it says.

`handle` works on dictionaries and does no input or output. That makes it easy to test, and lets you reuse it for HTTP.

### Step 2: Required metadata

Write `check_meta`. Every request needs `params._meta` with `io.modelcontextprotocol/protocolVersion` and `io.modelcontextprotocol/clientCapabilities`. If one is missing, raise `RpcError` with -32602. If the version is not the one you support, raise -32022 with `{"supported": [...], "requested": ...}` as data, so that the client can choose another.

Call it in `handle`, and turn any `RpcError` into an error response in one place.

### Step 3: Discovery and listing

`discover` returns `supportedVersions` and `capabilities`. `list_tools` returns each tool's `name`, `description` and `inputSchema`. Both need `ttlMs` and `cacheScope`.

Every result also needs `resultType: "complete"` and the server's name and version in `_meta`. Add those in `handle`, so that no method can forget them. An unknown method is -32601.

### Step 4: Calling tools, and the loop

`call_tool` has to choose between two kinds of failure:

- An unknown tool: the caller got the protocol wrong. Raise `RpcError` with -32602.
- Bad arguments, or an exception inside the tool: return a normal result with `isError: true` and a text that helps the model.

`Tool.run` from `aiprep` validates arguments and raises pydantic's `ValidationError`. This server passes the text of other exceptions on to the model. That is convenient here. Remember from lesson 3 why the SDK does not do it.

`serve` reads lines until the input ends. Skip empty lines, write one line per answer, and **flush after each**. Without the flush, the answer sits in a buffer while the client waits.

**It works when** `test_official_client_can_use_your_server` passes. You have now written an MCP server that existing hosts can use.

### Step 5: The client

`request` sends a message with a new id and the required `_meta`, then reads lines until it finds the response with that id. On the way it may see notifications, which go into `self.notifications`, and answers to other requests, which it ignores. If the output ends first, raise `ConnectionError`. Do not wait forever.

Pass each line to `self.log`, with `> ` before what you send and `< ` before what you receive.

`call_tool` returns the text and the error flag. If `resultType` is something other than `complete`, raise `NotImplementedError`. Failing clearly is better than reading a field that is not there.

**It works when** `test_your_client_can_use_an_official_server` passes. That server sends a progress notification before its answer, on purpose.

### Step 6: HTTP headers

Over HTTP, the client repeats the method and the name in headers, and the server checks them against the body.

- `encode_header` returns a value unchanged if it is safe. Values with non-ASCII or control characters, or with spaces at either end, become `=?base64?…?=`. So do values that already look like that, or the receiver would decode something you never encoded.
- `decode_header` does the reverse.
- `http_headers` builds the headers for a request. `Mcp-Name` is only sent for the methods in `NAME_FIELDS`.
- `header_mismatch` returns the first MCP header that is missing or different, or `None`. Header names ignore case. Compare *decoded* values, because a client may encode a name that did not need it.

The test for `header_mismatch` shows the attack: the header says `read`, the body says `delete_all`.

### Step 7: Read your own traffic

```bash
uv run python modules/07-mcp/labs/lab03_wire_protocol/starter.py
```

You should see eight lines, four in each direction. Find these in the output: the version in every request, the place where a tool failure differs from a protocol error, and how an answer is matched to its request.

## Stretch goals

1. **Serve HTTP.** Wrap `handle` in a small web server: one POST endpoint, `header_mismatch` before anything else, 202 for notifications, 405 for GET, 403 for a foreign `Origin`. Then connect the SDK's client to it by URL.
2. **Speak the old protocol too.** Answer `initialize`, accept `notifications/initialized`, and after that allow requests without `_meta`. Test with `Client(..., mode="legacy")`.
3. **Ask the person.** Return an `input_required` result, and sign `requestState` with an HMAC over the tool name, the arguments and an expiry time. Write a test in which the client changes the arguments on the second round.
4. **Several requests at once.** Let the client send three requests before it reads, and match the answers by id.
5. **Timeouts.** A server that never answers blocks `request` forever. Read in a thread with a queue, and give up after a deadline.

Next: the module's [quiz](../../quiz.md).
