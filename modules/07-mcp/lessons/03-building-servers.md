# 3. Building servers

[Lesson 1](01-why-mcp.md) had a server with one function. This lesson builds one you could give to other people: described parameters, errors a model can act on, resources, a prompt, progress, and a question to the person before something is deleted.

A server has two readers. The *client program* reads the schemas. The *model* reads names, descriptions and error texts, and has nothing else to go on. Most bad servers are correct for the first reader and useless to the second.

## The server we will build

Here is all of it. The sections below take it apart.

```python
# notes.py
from typing import Annotated

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ResourceNotFoundError, ToolError
from mcp.server.mcpserver.resolve import Elicit, Resolve
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

NOTES = {"groceries": "eggs, rice", "trip": "Book the train to Bergen."}


class Note(BaseModel):
    slug: str
    text: str
    words: int


mcp = MCPServer("notes", version="1.0.0", instructions="Personal notes. Slugs are lowercase words.")


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
def read_note(slug: Annotated[str, Field(description="For example 'trip'")]) -> Note:
    """Read one note."""
    if slug not in NOTES:
        raise ToolError(f"No note {slug!r}. Existing notes: {', '.join(NOTES)}")
    return Note(slug=slug, text=NOTES[slug], words=len(NOTES[slug].split()))


@mcp.tool()
async def reindex(ctx: Context) -> str:
    """Rebuild the search index."""
    for i, slug in enumerate(NOTES, start=1):
        await ctx.report_progress(i, len(NOTES), slug)
    return f"Indexed {len(NOTES)} notes"


class Confirm(BaseModel):
    delete: bool = Field(description="True to delete the note")


def confirm_delete(slug: str) -> Elicit[Confirm]:
    return Elicit(f"Delete the note {slug!r}?", Confirm)


@mcp.tool(annotations=ToolAnnotations(destructive_hint=True))
def delete_note(slug: str, answer: Annotated[Confirm, Resolve(confirm_delete)]) -> str:
    """Delete one note. The user is asked first."""
    if not answer.delete:
        raise ToolError("The user kept the note.")
    NOTES.pop(slug, None)
    return f"Deleted {slug}"


@mcp.resource("note://index")
def index() -> str:
    """Every note's slug."""
    return "\n".join(NOTES)


@mcp.resource("note://{slug}")
def note(slug: str) -> str:
    """The text of one note."""
    if slug not in NOTES:
        raise ResourceNotFoundError(f"No note {slug!r}")
    return NOTES[slug]


@mcp.prompt()
def weekly_review(focus: str = "everything") -> str:
    """Review the week's notes."""
    return f"Read my notes and list the open tasks. Focus on {focus}."


if __name__ == "__main__":
    mcp.run()
```

A client that calls each part, connected in memory, printed this:

```text
read_note {'slug': 'trip'} ok | {"slug":"trip","text":"Book the train to Bergen.","words":5}
read_note {'slug': 'Trip'} ERROR | Error executing tool read_note: No note 'Trip'. Existing notes: groceries, trip
read_note {'slug': 7} ERROR | Error executing tool read_note: 1 validation error for read_noteArguments
slug
  Input should be a valid string [type=string_type]
    …
   progress 1/2 groceries
   progress 2/2 trip
reindex {} ok | Indexed 2 notes
   asked: Delete the note 'trip'? {'delete': {'description': 'True to delete the note', 'title': 'Delete', 'type': 'boolean'}}
delete_note {'slug': 'trip'} ok | Deleted trip
groceries
MCPError -32602 No note 'trip'
Read my notes and list the open tasks. Focus on travel.
```

## Tools

The decorator turns the function into a tool definition. The name comes from the function, the description from the docstring, and the input schema from the type hints. Use `Annotated[type, Field(...)]` to describe a parameter and to constrain it (`ge=1`, `le=10`, `min_length=5`). Use `Literal["sev1", "sev2"]` when only a few values are valid. The SDK checks arguments against all of this *before* your function runs.

Everything you learned about tool design in [module 03](../../03-tools-and-agent-loop/README.md) applies. Two points matter more for a server, because you do not control the agent:

- **Say what the tool does without assuming a system prompt.** The host may connect twenty other servers. "Search" is a poor name there. "Find runbooks that match a symptom" is a useful description anywhere.
- **Return what the next step needs.** If another tool takes a slug, return slugs, and say so in the description.

### Structured output

`read_note` returns a Pydantic model. The SDK publishes its schema as the tool's `outputSchema`, and sends the value both as JSON text for the model and as `structuredContent` for programs. A plain `str` return works too.

Do not return your database row. Every field costs context in someone else's agent. Return the few that help, and put a limit on lists.

### Errors

There are three kinds of failure, and the SDK treats each differently:

| What happens | What the model sees |
| --- | --- |
| Arguments do not fit the schema | The validation message |
| You raise `ToolError("…")` | Your message |
| Any other exception | `Error executing tool read_note`, with no details |

The third row protects you. An unexpected exception may contain a connection string or a file path, so version 2 of the SDK writes the traceback to the server's log and tells the model nothing. The consequence is that **every failure a model could recover from needs a `ToolError`**, with text that says what to do next. "No note 'Trip'. Existing notes: groceries, trip" leads to a correct second call. "KeyError" does not.

### Annotations

`ToolAnnotations` carries hints: `read_only_hint`, `destructive_hint`, `idempotent_hint` (calling twice has the same effect as once). A host can use them to choose an icon or to skip a confirmation.

They are claims by the server's author. Fill them in honestly on your own server. When you write a host, do not trust them from a server you do not control.

## Resources

A resource has a URI. `note://index` is a fixed one. `note://{slug}` is a *template*: the SDK matches the URI, extracts `slug`, and calls the function with it. You choose the scheme (`note://`), which should not be one that means something else, like `https://`.

Clients list the two kinds separately: `list_resources()` returns `note://index`, and `list_resource_templates()` returns the pattern. For something missing, raise `ResourceNotFoundError`. It becomes a protocol error, since the reader here is a program and not a model.

If a slug ends up in a file path, someone will try `../../etc/passwd`. Look values up in a known set, as this server does, or resolve the path and check that it is still inside your folder.

## Prompts

A prompt returns the text of a message, or a list of messages. It is how you ship the *way to use* your server: the order of steps, and what to check before acting. A host might show it as a slash command, with the function's parameters as fields.

`instructions`, on the server itself, is related. It is a short text that the host may add to its system prompt. Put there what applies to all your tools, such as "slugs are lowercase words". Hosts may ignore or cut it, so nothing should break without it.

## Context: progress and shared objects

A parameter annotated as `Context` is filled in by the SDK and hidden from the model. `ctx.report_progress(done, total, message)` sends a progress notification if the client asked for them, and does nothing if it did not. Use it for anything that takes more than a few seconds.

For something expensive that all calls share, such as a database connection, pass a `lifespan`: an async context manager that runs at start and at shutdown.

```python
@asynccontextmanager
async def lifespan(server):
    db = sqlite3.connect("notes.db", check_same_thread=False)
    try:
        yield {"db": db}
    finally:
        db.close()


mcp = MCPServer("notes", lifespan=lifespan)


@mcp.tool()
def count(ctx: Context) -> int:
    """Count the notes."""
    db = ctx.request_context.lifespan_context["db"]
    return db.execute("select count(*) from notes").fetchone()[0]
```

Why `check_same_thread=False`? The SDK runs ordinary `def` tools on worker threads, so that a slow one does not block the others. Anything they share must be safe to use from several threads. `async def` tools run on the event loop, where a blocking call such as `time.sleep` or `requests.get` stops *every* request. If in doubt, use `def`.

## Asking the person

Some actions need a person to agree. On the wire this is the two-round call from [lesson 2](02-the-protocol-on-the-wire.md#asking-the-person-a-call-in-two-rounds). In code it is a dependency:

- `answer: Annotated[Confirm, Resolve(confirm_delete)]` tells the SDK to obtain the value by calling `confirm_delete`. The model never sees this parameter, so it cannot fill in the answer itself.
- `confirm_delete` receives the tool's own `slug` argument by name. It returns `Elicit(question, schema)` to ask, or a `Confirm` directly if there is nothing to ask.
- If the person declines or closes the dialog, the tool body does not run, and the model gets an error result.

What if the host cannot show questions? The client declared its capabilities, so the SDK knows, and the call fails before anything happens:

```text
-32021 Client did not declare the form elicitation capability required by resolver 'notes:confirm_delete'
```

That is the safe direction, but it makes the tool unusable in such a host. Reserve questions for actions where that is the right outcome.

Three rules. Ask *before* any side effect, because the call runs again after the answer. Never ask for passwords or keys in a form. And remember that the question is a courtesy from your server. Enforcing permissions is a separate job, for the server's own access checks.

Note one trap: with `from __future__ import annotations`, annotations become strings, and the SDK must look the names up later. If `confirm_delete` is defined *inside* a function, it cannot be found, and registration fails with `InvalidSignature`. Leave that import out of server files.

## Running and testing it

**In a test**, connect a client straight to the server object. No process, no network, no model:

```python
def test_a_wrong_slug_lists_the_right_ones():
    async def go():
        async with Client(mcp) as client:
            return await client.call_tool("read_note", {"slug": "Trip"})

    result = asyncio.run(go())
    assert result.is_error
    assert "groceries, trip" in result.content[0].text
```

Test the error texts as you test the results. They are part of your interface.

**By hand**, use the MCP Inspector (it needs Node.js). It lists everything the server offers and lets you call it:

```bash
npx @modelcontextprotocol/inspector uv run python notes.py
```

**In a real host**, you register the command that starts it. Many hosts read a JSON file with this shape:

```json
{"mcpServers": {"notes": {"command": "/abs/path/.venv/bin/python", "args": ["/abs/path/notes.py"]}}}
```

Use absolute paths, since the host will not start in your folder. In Claude Code, the equivalent is `claude mcp add notes -- /abs/path/.venv/bin/python /abs/path/notes.py`.

Then do the test that matters: ask questions in ordinary words, and watch which tool the model picks. When it picks the wrong one, fix the names and descriptions first. [Module 10](../../10-evals-and-observability/README.md) turns this into a repeatable evaluation.

## If you meet version 1 code

Version 1 of the Python SDK is everywhere in tutorials, and some frameworks still depend on it.

| Version 1 | Version 2 |
| --- | --- |
| `from mcp.server.fastmcp import FastMCP` | `from mcp.server.mcpserver import MCPServer` |
| `FastMCP("x", host=…, port=…)` | `MCPServer("x")`, then `run(…, host=…, port=…)` |
| `tool.inputSchema`, `result.isError` | `tool.input_schema`, `result.is_error` |
| `readOnlyHint=True` | `read_only_hint=True` |
| `McpError` | `MCPError` |
| `stdio_client` + `ClientSession` + `initialize()` | `Client(…)` |
| `await ctx.elicit(…)` in the tool | `Resolve` and `Elicit` for 2026-07-28 clients |
| `def` tools run on the event loop | `def` tools run on worker threads |

Only Python attribute names changed to snake_case. The JSON on the wire is still camelCase.

The two versions cannot be installed in one environment. If a dependency needs version 1, pin `mcp<2` in its own environment. A version 2 server still answers version 1 clients.

## What goes wrong

- **`print()` in a stdio server.** Covered in lesson 2. Use `logging`.
- **A tool that returns everything.** A 200 KB result fills the context or is cut off by the host. Return a page, and say how to get the next.
- **Credentials as tool arguments.** The model would have to see them. Read them from the environment, or use the signed-in user's identity ([lesson 5](05-remote-servers-auth-and-security.md)).
- **Tools that depend on hidden state**, such as `select_project` followed by `list_issues`. Two conversations will overwrite each other. Take `project` as an argument.
- **Work that takes minutes.** The client will time out. Return a job id at once and offer a tool to check it, or look at the Tasks extension.

## When not to add another tool

If two tools are always called one after the other, make them one. If a tool is an alias for a shell command the agent can already run, drop it. If the data never changes and is short, put it in `instructions`. A server with six clear tools is used correctly more often than one with thirty.

## Check yourself

1. A database call inside your tool raises `ConnectionError("postgres://admin:hunter2@db")`. What does the model see?

<details><summary>Answer</summary>

Only `Error executing tool <name>`. The details go to the server log. If the model could do something useful, catch the exception and raise a `ToolError` such as "The database is unavailable. Try again in a minute."

</details>

2. Why is `answer` in `delete_note` not simply a `confirm: bool` parameter?

<details><summary>Answer</summary>

The model would fill it in, and models are happy to write `true`. With `Resolve`, the parameter is not in the schema and the value comes from the person, through the host.

</details>

3. Your tool sends an email and then asks "send a copy to your manager?". What is wrong?

<details><summary>Answer</summary>

The question ends the first round, and the call runs again from the start after the answer. The email could be sent twice. Resolve all questions before the first side effect.

</details>

4. A `def` tool calls `requests.get`. Is that a problem? What about an `async def` tool?

<details><summary>Answer</summary>

In a `def` tool it is fine, because it runs on a worker thread. In an `async def` tool it blocks the event loop and stalls all other requests.

</details>

## Further reading

- [Python SDK: servers](https://py.sdk.modelcontextprotocol.io/v2/servers/): the reference for everything used here.
- [Python SDK: migration guide](https://py.sdk.modelcontextprotocol.io/v2/migration/): the complete list of changes since version 1.
- [Specification: tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools): naming rules, output schemas, error handling.

Next: build one in [lab 1](../labs/lab01_mcp_server/README.md), then read [Clients and hosts](04-clients-and-hosts.md).
