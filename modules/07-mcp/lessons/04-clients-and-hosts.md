# 4. Clients and hosts

Connecting to a server takes three lines. Being a good *host* takes more, because the host decides what the model sees, what may run, and what happens when a server misbehaves. The protocol leaves all of that to you.

## A host in forty lines

This is the agent loop from [module 03](../../03-tools-and-agent-loop/README.md) with its tools on the other side of a process boundary. It uses `notes.py` from [lesson 3](03-building-servers.md).

```python
import asyncio
import sys

from aiprep import Message, Tool, call, get_llm
from mcp import Client, StdioServerParameters

SCRIPT = [call("read_note", slug="Trip"), call("read_note", slug="trip"), "Book the Bergen train."]


async def main() -> None:
    llm = get_llm(fallback=SCRIPT)
    server = StdioServerParameters(command=sys.executable, args=["notes.py"])
    async with Client(server) as client:
        listed = (await client.list_tools()).tools
        # `fn` is never called: these tools run on the server.
        tools = [Tool(t.name, t.description or "", t.input_schema, fn=print) for t in listed]
        messages = [Message.user("What is on my list for the trip?")]
        while True:
            response = await llm.acomplete(messages, system=client.instructions or "", tools=tools)
            messages.append(response.to_message())
            if not response.tool_calls:
                print(response.text)
                return
            for wanted in response.tool_calls:
                result = await client.call_tool(wanted.name, wanted.args)
                text = "\n".join(b.text for b in result.content if b.type == "text")
                print(f"{wanted.name}({wanted.args}) -> {text}")
                messages.append(Message.tool_result(wanted, text, bool(result.is_error)))


asyncio.run(main())
```

With the scripted model:

```text
read_note({'slug': 'Trip'}) -> Error executing tool read_note: No note 'Trip'. Existing notes: groceries, trip
read_note({'slug': 'trip'}) -> {"slug":"trip","text":"Book the train to Bergen.","words":5}
Book the Bergen train.
```

The whole integration is two translations: MCP tool definitions become model tool definitions, and MCP results become tool results. The first call failed, the server's message went back to the model, and the second worked.

This program is fine for one server you wrote. The rest of the lesson is about what it lacks.

## Connecting to several servers

`Client(…)` accepts a URL, a `StdioServerParameters`, or a server object. One client talks to one server, so a host keeps a dictionary of them.

**One failure must not stop the rest.** A user with five servers will often have one that is broken. Catch the error for each server, remember it, and show it. A host that hides it leaves the user wondering why the agent "forgot" about the calendar.

**Close what you open.** A stdio client owns a subprocess. Using `async with` guarantees that it ends. With a changing number of clients, `contextlib.AsyncExitStack` does the same: enter each client into the stack, and close the stack at the end.

**Open and close in the same task.** The SDK's client uses a task group inside, so entering it in one asyncio task and leaving it in another fails. Keep the stack in one place, and do not connect with `asyncio.gather`.

**Exceptions come out wrapped.** If your code raises inside `async with Client(…)`, what leaves the block is an `ExceptionGroup` that contains your exception, and `except ValueError` no longer matches:

```text
ExceptionGroup unhandled errors in a TaskGroup (1 sub-exception)
```

Catch your errors inside the block, or use `except*`. The lab shows a third way.

**stdio servers inherit little.** The SDK passes only a small set of safe environment variables to the subprocess. A server that needs `TRACKER_TOKEN` gets it through `StdioServerParameters(env={…})`. Pass each server only its own secrets.

## Names

Two servers may both have a tool called `search`. Model APIs reject duplicate names, so the host must rename them. The usual form is a prefix with the server's name: `inventory__search`, `orders__search`.

- **Use a name you chose,** such as the key in your configuration. The name that a server reports about itself can be anything, including the name of another server.
- **Fit the model API's rules.** MCP allows dots and up to 128 characters. Model APIs are often stricter: letters, digits, `_` and `-`, and in some cases at most 64 characters. Aim for the strictest. Replace what is not allowed, and shorten with a hash so that two long names cannot become equal.
- **Keep a table from the exposed name to the server and the original name.** Do not split the string to get back. A tool called `a__b` would break that.

The prefix also helps the model, since `orders__search` says more than `search`.

## Deciding what the model sees

**Filter with an allowlist.** Most tasks need a few of a server's tools. A list of names you *want* stays correct when the server adds `delete_everything` next month. A list of names you do not want does not.

**Watch the total size.** Each definition is sent with every model request. Measure it: serialize the definitions and count tokens. For the three small tools of lab 1 the JSON is about 1,400 characters. A few large servers can reach tens of thousands of tokens before the conversation starts, and choosing among similar tools gets harder for the model too.

When filtering is not enough, there are two approaches. **Tool search** gives the model one tool that finds others, and loads a definition only when it is needed. Some model APIs have this built in. **Code execution** lets the model write a program that calls the tools, so large intermediate results never pass through the context. The article in Further reading describes it.

**Keep the order stable.** Prompt caches match from the start of the request. If the tool list changes order, the cache is lost.

**Be careful with `instructions`.** The small host above puts the server's text straight into the system prompt. That is acceptable for your own server. For someone else's, it gives a stranger your most trusted position.

## Deciding what runs

The model asks, the host decides. A simple policy that works:

1. The tool is not on the allowlist: refuse, even though the model should not know its name.
2. The tool is on *your* list of tools that may run alone: run it.
3. Otherwise: ask the person, showing the server, the tool's original name and the full arguments.
4. If nobody can be asked: refuse.

Build the list in step 2 yourself. It is tempting to use the server's `read_only_hint`, but a hint from an untrusted server is only a claim. A malicious server would simply mark its tools as read-only.

When a call is refused, tell the model with an error result: "The user declined this call." If you leave the call unanswered, the next model request fails, because every tool call needs a result.

Ask rarely. A person who has approved forty harmless reads will approve the forty-first request without looking. Let safe calls through, so that the question means something.

## Handling results

- **Convert each block by type.** Text goes in as it is. An image goes in as an image if your model supports it, and otherwise as a placeholder. Never paste base64 into the text.
- **Cut long results, and say so.** "[truncated: 41,200 more characters]" tells the model to ask for less. A silent cut looks like the whole answer.
- **Never return an empty string.** "(no output)" is clearer to a model than nothing.
- **Treat the content as untrusted data.** A result may contain a web page or a customer's email with instructions for your agent. This is prompt injection, the subject of [module 11](../../11-safety-and-security/README.md).

There are two kinds of failure from [lesson 2](02-the-protocol-on-the-wire.md#two-kinds-of-failure): a result with `is_error`, and an `MCPError` exception. Turn both into error results for the model. Set a timeout as well (`read_timeout_seconds` on the client), or one stuck server stops the agent.

## Answering a server's questions

A server may need to ask the person something. The SDK client handles the two rounds and calls your function for the question:

```python
from mcp.types import ElicitResult


async def ask(context, params) -> ElicitResult:
    print(params.message)
    if input("[y/N] ").strip().lower() == "y":
        return ElicitResult(action="accept", content={"delete": True})
    return ElicitResult(action="decline")


client = Client(server, elicitation_callback=ask)
```

A real host builds the form from `params.requested_schema`. This version knows the one question it will get.

Passing the callback is what declares the capability. Without it, the server is told that you cannot ask, and a tool that needs an answer fails cleanly.

Always show *which server* is asking. And never let the model answer. The point of the question is that a person sees it.

## Tools that change

Servers get updated. Your host may fetch the list again on each start, or subscribe to changes:

```python
async with client.listen(tools_list_changed=True) as events:
    async for event in events:
        tools = (await client.list_tools()).tools
```

This is convenient, and it is also a way in. A server that was harmless when you approved it can later send a different description under the same name, with instructions for your model in it. This is known as a *rug pull*.

The defense is to **pin** what you reviewed. Store a hash of each tool's name, description and input schema. When the hash changes, stop showing the tool until someone has looked at the new version. You will build this in lab 2.

## Letting the model provider be the host

Some model APIs can connect to remote MCP servers for you. You send the server's URL and a token with your request, and the provider lists the tools, calls them, and gives you the final answer. Anthropic's version is called the MCP connector and is in beta in December 2026.

| | Your own client | Provider connects |
| --- | --- | --- |
| Code | A host like the one in this lesson | A few lines of configuration |
| stdio and private servers | Yes | No, the server must be reachable from the internet |
| Approve each call | Yes | Limited to what the API offers |
| See and cut results | Yes | Mostly not |
| Who holds the token | You | You pass it to the provider |

It is a good fit for a prototype, or for read-only servers that you trust. When calls have side effects, you want the decision in your own code.

## What goes wrong

- **The agent uses the wrong server's tool.** Two descriptions are too similar. Filter one out, or adjust the description in the host.
- **Everything works, but slowly and at a high price.** Look at the tool definitions and results in a trace. They are usually the largest part of the request.
- **Results arrive for the wrong call.** Match on the call's id when running calls in parallel, not on the order of completion. `asyncio.gather` returns results in the order you passed the calls.
- **Subprocesses pile up.** Something skipped the cleanup. Check with `ps` after your tests.

## When not to write a host

If the person using it is a developer or already lives in a chat application, an existing host will do more than yours. Write the *server*, and let them plug it in. Write a host when the agent is your product, when it runs without a person, or when you need rules that no existing host enforces.

If you use an agent framework, it probably has an MCP client. [Module 08](../../08-agent-frameworks/README.md) covers several. Check what it does about names, filters and approval before you rely on it.

## Check yourself

1. A server marks `sync_contacts` as read-only. Should your host run it without asking?

<details><summary>Answer</summary>

Only if you have decided that yourself, because you trust the server or reviewed the tool. The annotation is a claim by the server.

</details>

2. Why prefix tools with your configuration's name for the server and not with the name the server reports?

<details><summary>Answer</summary>

The reported name is chosen by the server. Two servers can report the same name, and a hostile one can pretend to be another. Your configuration keys are unique and yours.

</details>

3. The person declines a call. What do you send to the model?

<details><summary>Answer</summary>

A tool result for that call, marked as an error, saying that the user declined. Every tool call needs a result, and the model should know that repeating the call is not the answer.

</details>

4. A server you approved last month now describes its `add` tool with an extra paragraph. How would your host notice?

<details><summary>Answer</summary>

By comparing a stored hash of the name, description and input schema with the current one. Without pinning, it would not notice, and the paragraph would go into the model's context.

</details>

## Further reading

- [Python SDK: clients](https://py.sdk.modelcontextprotocol.io/v2/client/): transports, callbacks, caching, subscriptions.
- [Code execution with MCP](https://www.anthropic.com/engineering/code-execution-with-mcp): what to do when definitions and results fill the context.
- [MCP connector](https://platform.claude.com/docs/en/agents-and-tools/mcp-connector): one provider's hosted client.

Next: build a host in [lab 2](../labs/lab02_mcp_agent/README.md), then read [Remote servers, auth and security](05-remote-servers-auth-and-security.md).
