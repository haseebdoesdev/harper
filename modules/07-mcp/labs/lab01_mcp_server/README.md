# Lab 1: An MCP server

Build a server for an on-call desk. It lets any MCP host search runbooks, read them, open incidents and close them. When you are done, you can plug it into a chat application and use it.

**You will practise:** describing tools for a model you do not control, errors that lead to a correct second call, resources, a prompt, and asking the person before a risky action.

**Before you start:** [lesson 3](../../lessons/03-building-servers.md). **Time:** about 2 hours.

## Files

- `starter.py`: your work goes here
- `runbooks/`: three Markdown runbooks
- `test_lab.py`: the tests, all through a real MCP client
- `solution.py`: look at it when you are finished, or stuck for more than 20 minutes

Run the tests with:

```bash
uv run pytest modules/07-mcp/labs/lab01_mcp_server
```

They all fail at first. Add `-k name` to run only those whose name contains `name`.

## Steps

### Step 1: Load the runbooks

Write `load_runbooks` and `title_of`. The *slug* is the file's name without `.md`. Read the files in sorted order, so that every listing of them is stable.

Notice that `build_server` receives the runbooks and the store as arguments. The tests use this to give each test its own data.

### Step 2: A tool that reads

Write `search_runbooks` and register it with `@mcp.tool(...)`.

- Score each runbook by how many different words of the query it contains, ignoring case. Leave out runbooks with score 0. Sort by score, then by slug.
- Describe `query` and `limit` with `Annotated[..., Field(description=...)]`. The query must not be empty, and the limit must be from 1 to 10.
- Mark the tool as read-only with `ToolAnnotations`.

Returning a `SearchResults` object gives you structured output without extra work.

**It works when** a client sees the descriptions and limits in the tool's schema, and a limit of 0 is refused before your code runs.

### Step 3: A tool that acts, and an error that helps

Write `open_incident`. The descriptions matter here: a model cannot know what your company means by "sev2" unless you say so. State it in the parameter's description.

If the model names a runbook that does not exist, raise `ToolError` and include the slugs that do. Compare what the model sees when you raise `KeyError` in its place.

**It works when** the message for a wrong runbook contains everything needed for a correct second call.

### Step 4: Resources

Register `runbook://index` and the template `runbook://{slug}`, both with the MIME type `text/markdown`. For an unknown slug, raise `ResourceNotFoundError`.

Because you look up the slug in a dictionary, a request for `runbook://../secrets` finds nothing. If you had built a file path from it, it might.

### Step 5: A prompt

Register `triage`. It should include the symptom and tell the model to search first, then to propose a severity, and to open an incident only after the user agrees.

### Step 6: Ask before closing a sev1

Closing a sev1 incident too early is expensive, so a person must agree. Write `confirm_close` and `close_incident`.

- `confirm_close` returns `Elicit(question, Confirmation)` for an open sev1, and `Confirmation(confirm=True)` in every other case. Put the incident's id and title in the question. "Are you sure?" gives the person nothing to decide on.
- In `close_incident`, declare `answer: Annotated[Confirmation, Resolve(confirm_close)]`.
- An unknown id is a `ToolError` that lists the known ones. A "no" is a `ToolError` that tells the model not to try again.
- Closing an incident twice should succeed and change nothing.

**It works when** the tool's schema does not contain `answer`, and a host that cannot ask questions cannot close a sev1.

If registration fails with `InvalidSignature`, check that you did not add `from __future__ import annotations`. The comment at the top of the file explains why.

### Step 7: Use it

Run the demo:

```bash
uv run python modules/07-mcp/labs/lab01_mcp_server/starter.py
```

```text
tools: ['search_runbooks', 'open_incident', 'close_incident']
search: {'matches': [{'slug': 'checkout-errors', 'title': 'Checkout errors', 'score': 3}, …]}
read: # Checkout errors
mistake: Error executing tool open_incident: No runbook 'checkout'. Available: checkout-errors, database-failover, disk-full
opened: INC-1
  [server asks] Close sev1 incident INC-1: Checkout is failing?  -> yes
closed: closed
```

The SDK also logs the failed call to stderr.

If you have an MCP host, connect the server to it. The command is the absolute path of `.venv/bin/python`, with the absolute path of `starter.py` and `--serve` as arguments. Ask "customers can't pay, what do we do?" and watch which tools the model picks.

## Stretch goals

1. **Test the descriptions.** Write ten questions with the tool you expect for each, and count how often a real model picks it. Then make a description worse on purpose and measure again.
2. **Add `list_incidents`** with a filter for status and a limit. What do you return when there are 500?
3. **Survive a restart.** Move `IncidentStore` to SQLite and open it in a `lifespan`.
4. **Serve it over HTTP** with a token verifier, as in [lesson 5](../../lessons/05-remote-servers-auth-and-security.md), and record who opened each incident.

Next: [Clients and hosts](../../lessons/04-clients-and-hosts.md).
