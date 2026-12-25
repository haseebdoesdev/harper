# 1. Why MCP, and how the pieces fit

In [module 03](../../03-tools-and-agent-loop/README.md) you gave a model tools by writing Python functions in the same program as the agent. That works until someone else wants your tools, or you want theirs.

This lesson explains the problem the Model Context Protocol (MCP) solves, who talks to whom, and what each party controls. The next lesson looks at the messages themselves.

## The problem

Suppose your company has an incident tracker. Three applications want to reach it: a chat assistant, a coding agent in the editor, and a support agent you wrote yourself. Without a shared protocol, the tracker needs three integrations:

- each application has its own way to register a tool,
- each integration carries its own copy of the tool descriptions, credentials handling and error handling,
- each breaks separately when the tracker's API changes.

Add a wiki, a database and a calendar, and you have four systems times three applications: twelve integrations. In general, M applications and N systems need up to M × N pieces of glue.

If every application speaks one protocol and every system offers one, the count drops to M + N. You write the incident tracker's side once. Each application implements the protocol once and can use every system.

That is all MCP is: an agreement on how a program that hosts a model asks another program "what can you do?" and "please do it". The usual comparison is the Language Server Protocol, which did the same for editors and programming languages.

MCP is **not**:

- **an agent framework.** It has no loop, no planning and no memory. Your agent loop stays yours.
- **something the model knows about.** The model sees tool definitions and tool results, exactly as in module 03. It cannot tell a local function from an MCP tool.
- **a replacement for your API.** An MCP server is usually a thin layer in front of one.

Anthropic published MCP in November 2024. The specification is versioned by date, and this module teaches revision **2026-07-28**, the current one in December 2026. It changed a lot, and [lesson 2](02-the-protocol-on-the-wire.md) covers what you will meet from before.

## Three roles

```mermaid
flowchart LR
  U[Person] <--> H
  M[Model API] <--> H
  subgraph HP[Host application]
    H[Agent loop,<br/>approval, context]
    C1[Client 1]
    C2[Client 2]
    H --- C1
    H --- C2
  end
  C1 <-->|stdio| S1[Server: files<br/>on this machine]
  C2 <-->|HTTP| S2[Server: tracker<br/>on the internet]
```

- The **host** is the application the person uses: a chat app, an editor, your own agent. It owns the model, the conversation, and every decision.
- A **client** is the part of the host that talks to *one* server. A host connected to five servers has five clients. In code, it is an object from an SDK.
- A **server** is a program that offers capabilities. It may run on the same machine or across the internet. "Server" describes its role, not where it runs.

The important line in the diagram is the one that is missing: there is none between the model and a server. Here is what happens when the model "uses an MCP tool":

1. The host asks each server for its tools, through that server's client.
2. The host decides which of them to show the model, and sends their definitions along with the conversation.
3. The model replies with a tool call: a name and some arguments. Nothing has run yet.
4. The host decides whether the call may happen. It might ask the person.
5. The host's client sends the call to the right server. The server runs it and returns a result.
6. The host decides what part of the result goes into the conversation, and calls the model again.

Steps 2, 4 and 6 are yours when you write a host. Most of what makes an MCP application safe or unsafe is in those three steps, not in the protocol.

Servers cannot see each other, and they cannot read the conversation. A server receives the arguments of the calls sent to it and nothing else. If a server needs context, the model has to put it in an argument.

## What a server offers

A server can offer three kinds of thing. The names matter less than the question *who decides when it is used?*

| Primitive | What it is | Who decides | Example |
| --- | --- | --- | --- |
| **Tool** | A function with a JSON Schema for its input | The model | `open_incident(title, severity)` |
| **Resource** | Data with an address (a URI) | The application | `runbook://disk-full` |
| **Prompt** | A message template with parameters | The person | A `/triage` command in a menu |

A resource is for content that the host may want to load, list in a picker, or attach before the model asks. A prompt is a workflow the person starts on purpose. A tool is for everything the model should reach for by itself.

In practice, tools dominate. Every serious host supports them, while support for resources and prompts varies. If the model must be able to get at some data in *any* host, offer a tool that returns it, and treat the resource as a bonus.

There is one feature in the other direction. With **elicitation**, a server that is in the middle of a call can ask the person a question: "Delete 14 files?" The host shows the question, and the server gets the answer. You will use it in the first lab.

Older material also mentions *sampling* (the server borrows the host's model), *roots* (the host tells the server which folders matter) and protocol-level *logging*. The 2026-07-28 revision marks all three as deprecated. Do not build on them.

Beyond the core, there are optional **extensions** that both sides must support. Three worth knowing by name: *Tasks* for work that takes minutes or hours, *MCP Apps* for servers that supply a user interface, and *Skills*, which lets servers offer instructions that a host loads when it needs them.

## Two ways to connect

The messages are the same in both cases. Only the way they travel differs.

**stdio.** The host starts the server as a subprocess, writes messages to its standard input and reads them from its standard output. The server runs with your user's permissions, and gets its credentials from environment variables. This suits tools that need your machine: files, a local database, a browser.

**Streamable HTTP.** The server is a web service with one URL. Many hosts connect to it. It needs what any web service needs: authentication, authorization per user, rate limits, monitoring. This suits a shared system such as a tracker.

A good default: if the capability belongs to a machine, use stdio; if it belongs to an account, use HTTP. [Lesson 5](05-remote-servers-auth-and-security.md) is about the second case.

## The smallest complete example

The official Python SDK gives you both sides. This program contains a server and a client, connected in memory:

```python
import asyncio

from mcp import Client
from mcp.server.mcpserver import MCPServer

server = MCPServer("greeter", version="1.0.0")


@server.tool()
def greet(name: str) -> str:
    """Greet someone by name."""
    return f"Hello, {name}!"


async def main() -> None:
    async with Client(server) as client:
        tools = (await client.list_tools()).tools
        print([(t.name, t.description, t.input_schema) for t in tools])
        result = await client.call_tool("greet", {"name": "Ada"})
        print(result.content[0].text)


asyncio.run(main())
```

```text
[('greet', 'Greet someone by name.', {'type': 'object', 'properties': {'name': {'type': 'string'}}, 'required': ['name']})]
Hello, Ada!
```

Look at the first line of output. A name, a description and an input schema: the same three things every tool in module 03 had, and the same three things a model API expects. This is why MCP fits into an agent so easily. The host copies them into its model request and is done.

The SDK built the schema from the type hints and took the description from the docstring, as `aiprep`'s `@tool` does. There is no model anywhere in this program. An MCP server is an ordinary program that you can test without one.

`Client(server)` is a shortcut for tests and demos. Replace `server` with a URL and the same code talks to a remote server.

## A note on SDK versions

Search for MCP examples and most of what you find says:

```python
from mcp.server.fastmcp import FastMCP   # SDK version 1
```

This course uses version 2 of the `mcp` package, where that class is called `MCPServer`. With version 2 installed, the old import stops with a message that tells you what to do:

```text
ModuleNotFoundError: No module named 'mcp.server.fastmcp'. This is mcp 2.x, where FastMCP was renamed to MCPServer …
```

The decorators work the same way, so old examples are still useful to read. The differences that will catch you are listed in [lesson 3](03-building-servers.md#if-you-meet-version-1-code). There is also a separate project, the `fastmcp` package, with its own API. Check which one a tutorial means.

## What goes wrong

**Too many tools.** Connecting a server is so easy that hosts end up with a hundred tools. Every definition takes up context in every request, and similar tools confuse the model. A server with 40 tools at 300 tokens each costs 12,000 tokens before anyone says hello. Expose only what the task needs, or load definitions on demand. [Lesson 4](04-clients-and-hosts.md) shows how.

**Wrapping an API one endpoint at a time.** A tracker with 60 REST endpoints does not want 60 tools. The model would have to work out that it needs `list_projects`, then `list_boards`, then `search_issues`. Design tools around what people ask for, as you learned in module 03, and let the server make the three requests.

**Trusting servers because they speak a standard.** The protocol says nothing about whether a server is honest. Its tool descriptions go into your model's context, and a stdio server runs code on your machine. Installing one is installing software.

**Expecting the protocol to share context.** If two servers must cooperate, the host or the model passes data between them. Neither server knows the other exists.

## When not to use MCP

- **The tools and the agent live in one program, and nobody else needs the tools.** A Python function is simpler, faster and easier to debug. MCP would add a process, a serialization step and a new kind of failure.
- **You are calling a fixed API from fixed code.** If no model chooses the call, you want an HTTP client.
- **You need high throughput or low latency between services.** MCP is designed for calls made at the pace of a model.
- **A command-line program already does it, and your agent has a shell.** Models know `git` and `gh` well. A wrapper adds little, unless you need it to restrict what the agent can do.

Reach for MCP when there is a boundary: a different team, a different language, a different host, or a set of tools you want to plug into several applications.

## Check yourself

1. A host is connected to four servers. How many clients does it have, and how many of the servers can read the conversation?

<details><summary>Answer</summary>

Four clients, one for each server. None of the servers can read the conversation. Each sees only the requests sent to it, including the arguments the model wrote.

</details>

2. You want a "summarize this week's incidents" command that people start from a menu. Which primitive is it, and why not a tool?

<details><summary>Answer</summary>

A prompt, because the person decides when to use it. A tool would leave the decision to the model. The prompt can tell the model to use tools, so the two work together.

</details>

3. Your colleague says: "The model connects to the MCP server and runs the tool." What is wrong with that?

<details><summary>Answer</summary>

The model connects to nothing. It outputs a tool call. The host decides whether to act on it and sends it through a client. This matters because approval, filtering and logging all belong in the host.

</details>

4. Your agent is one Python service with five functions as tools. A teammate proposes moving them into an MCP server "because it is the standard". What do you ask?

<details><summary>Answer</summary>

Who else will use them? If a second application or team needs the tools, a server is worth it. If not, it adds a process and a protocol for no gain. It is easy to do later, because the function bodies do not change.

</details>

## Further reading

- [Architecture overview](https://modelcontextprotocol.io/docs/2026-07-28/learn/architecture): the official introduction to the roles and primitives.
- [Introducing the Model Context Protocol](https://www.anthropic.com/news/model-context-protocol): the original announcement, for the motivation.
- [MCP Python SDK documentation](https://py.sdk.modelcontextprotocol.io/v2/): version 2, used in this module.

Next: [The protocol on the wire](02-the-protocol-on-the-wire.md).
