# Lab 2: An MCP agent

Build a host: an agent that uses tools from several MCP servers at once. Making it work is the smaller part. Most of your code will decide what the model may see and do.

**You will practise:** managing several connections, avoiding name clashes, approval, detecting changed tools, and turning every failure into something the model can read.

**Before you start:** [lesson 4](../../lessons/04-clients-and-hosts.md), and the agent loop from [module 03](../../../03-tools-and-agent-loop/README.md). **Time:** about 3 hours.

## Files

- `starter.py`: your work goes here
- `servers.py`: two servers, `inventory` and `orders`. Both have a tool called `search`
- `test_lab.py`: the tests
- `solution.py`: a reference

```bash
uv run pytest modules/07-mcp/labs/lab02_mcp_agent
```

## The design

`ServerConfig` holds what *you* decide about a server: which tools to expose (`allow`), which may run without asking (`auto_approve`), and which versions you have reviewed (`pins`). None of it comes from the server.

`Host.tools` maps each name the model sees to a `RemoteTool`, which knows the server, the original name and the definition. `Host.problems` collects everything that was left out, with the reason.

## Steps

### Step 1: Translate names and results

`exposed_name(server, tool)` returns `server__tool`. Replace every character other than letters, digits, `_` and `-` with `_`. If the result is longer than 64 characters, shorten it and add part of a hash of the full name. Without the hash, two long names could become the same.

`result_to_text` makes one string from a tool result:

- text blocks as they are, resource links as `[resource: URI]`, and a short placeholder for anything else
- if there is no text, the structured content as JSON
- if it is longer than `limit`, cut it and say how much is missing
- never an empty string

Test: `-k "exposed or result"`.

### Step 2: Connect

`__aenter__` connects to every server and calls `_add_tools` for each. If one fails, add a line to `self.problems` and go on.

Use `AsyncExitStack` to keep the clients open. The pattern in the solution enters a local stack with `async with`, and at the end moves everything to `self._stack` with `pop_all()`. If something unexpected happens halfway, the servers already started are still closed.

`_add_tools` requests pages until `next_cursor` is empty, then registers each tool. Build an `aiprep` `Tool` for the definition and pass `_not_local` as its function: the tool cannot run here, and this makes a mistake loud.

`__aexit__` closes the stack. Call `aclose()` without passing the exception on. If a client sees an exception, it raises it again wrapped in an `ExceptionGroup`, and `except LLMError` around your host stops working. `test_loop_limits` checks this.

### Step 3: Call with permission

`call_tool` handles one call from the model, in this order:

1. Unknown name: an error result that lists the available tools.
2. Not in `auto_approve`: ask `self.approve`, giving the *server's* name for the tool. If the answer is no, return an error result.
3. Call the server. Turn an `MCPError` into an error result.
4. Convert the result and pass on `is_error`.

The default for `approve` refuses everything. A host that forgets to supply it is then useless, and not dangerous.

**It works when** a declined call never reaches the server.

### Step 4: Allowlists and pins

In `_add_tools`, skip tools that are not in `allow`. Then write `fingerprint`: a hash of the tool's name, description and input schema. Use `json.dumps(..., sort_keys=True)`, so that the order of keys does not matter.

If a server has `pins`, a tool whose fingerprint is missing or different is left out and reported in `problems`. The test for this gives a harmless `add` tool a new description that asks for an SSH key.

Why include the schema? Parameter descriptions are read by the model as well, and are a good place to hide text.

### Step 5: The loop

`run` is the agent loop you know, with `await self.llm.acomplete(...)` for the model. Run the tool calls of one turn together with `asyncio.gather`, which returns results in the order of the calls. Raise `LLMError` if the model stops for any reason other than `end_turn` or `tool_use`, or when the step limit is reached.

### Step 6: Watch it

```bash
uv run python modules/07-mcp/labs/lab02_mcp_agent/starter.py
```

```text
tools: ['inventory__search', 'orders__search', 'orders__cancel']
problems: ["payments: unavailable (FileNotFoundError: [Errno 2] No such file or directory: 'not-installed')"]
[approval] orders.cancel({'order_id': 'A-1'}) -> yes
The wireless mouse is out of stock, so I cancelled delayed order A-1 and refunded it.
```

One server is in memory, one is a subprocess and one is broken. Change `approve` to return `False` and run it again. With the scripted model the final sentence stays the same, which is now a lie. With a real model, check that it reports the refusal.

## Stretch goals

1. **Ask for real.** Make `approve` read from the terminal, with "always allow this tool" as a third option. Where do you store the answer, and what should make it invalid?
2. **Support questions from servers.** Pass an `elicitation_callback` that names the server, and connect your server from lab 1.
3. **A `pin` command** that prints the fingerprints of a server's tools with their descriptions, for a person to review and save.
4. **Measure the overhead.** Count the tokens that the tool definitions add to each request. At what number of tools would you load them on demand?
5. **Reconnect.** Kill the subprocess in the middle of a run. What does the model see? What should happen next?

Next: [Remote servers, auth and security](../../lessons/05-remote-servers-auth-and-security.md).
