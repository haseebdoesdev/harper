# 4. Designing tools

Two teams use the same model and the same loop. One agent is excellent and the other is useless. The
usual difference is the tools. A tool is an interface whose user is a language model: it cannot open
the source, ask a colleague or remember yesterday. It has a name, a description, a schema and whatever
comes back.

## The problem

Here is a tool as it often appears in a first attempt, written by wrapping an internal API:

```python
import json

from aiprep import ToolCall, ToolRegistry, tool

ROWS = [
    {
        "uuid": f"6f1c2a9e-77aa-4c0b-9d51-{i:012d}", "acct_fk": 9000 + i, "stat_cd": i % 3,
        "nm": f"Customer {i}", "crt_ts": 1_790_000_000 + i, "upd_ts": 1_790_000_500 + i,
        "etag": f"W/{i:08x}", "flags": [], "legacy_ref": None,
    }
    for i in range(200)
]  # fmt: skip


@tool
def get(q: str, t: int = 0) -> list:
    """Gets data."""
    return ROWS


result = ToolRegistry([get]).execute(ToolCall("get", {"q": "Customer 7"}))
print(f"{len(result.content):,} characters, roughly {len(result.content) // 4:,} tokens")
print(result.content[:150])
```

```text
40,290 characters, roughly 10,072 tokens
[{"uuid": "6f1c2a9e-77aa-4c0b-9d51-000000000000", "acct_fk": 9000, "stat_cd": 0, "nm": "Customer 0", "crt_ts": 1790000000, "upd_ts": 1790000500, "etag
```

Try to use it as the model would. What is `t`? What does `stat_cd: 1` mean? Is this all the customers?
Every token of that result is billed again on every later step, and it is nearly all noise.

There are five things to design: what the tool does, what it is called, what it accepts, what it
returns, and what it says when it fails.

## 1. What it does: match tasks, not endpoints

Do not wrap your API one endpoint at a time. An API is designed for programs, which are happy to make
six cheap calls and join the results. For an agent, each call is a slow, expensive step that might go
wrong. Think about what someone doing the job would want:

| Endpoint-shaped | Task-shaped |
|---|---|
| `list_users`, `list_events`, `create_event` | `schedule_meeting(attendees, duration, window)` |
| `get_customer`, `list_orders`, `list_tickets` | `customer_overview(email)` |
| `read_logs(file)` | `search_logs(query, since)` |

If your traces always show the same three calls in a row, that is a tool asking to exist.

Do not overshoot into one `do_everything(action, params)` tool. Its schema cannot say which parameters
go with which action, so the model has to guess, and your permission check can no longer tell reading
from deleting. **Split tools where the risk differs**: `read_order` and `refund_order` should be
separate, so that the second can require approval.

Also resist the opposite temptation: a tool for everything just in case. Definitions take up context on
every request, and similar tools compete with each other. OpenAI's guide suggests fewer than 20 at the
start of a turn, as a soft limit. Beyond that, look at loading tools on demand, which providers offer as
"tool search".

## 2. What it is called

The name is read first and trusted most.

- Use a verb and an object: `search_orders`, not `orders` or `handler2`.
- Be consistent. If one tool takes `customer_id`, no other should call it `cust` or `user`.
- Group by system when you have several: `jira_search`, `github_search`. Two tools called `search`
  cannot even coexist, and `search` against `find` is a coin toss.

## 3. What it accepts

Good parameters make wrong calls hard to express.

```python
from typing import Annotated, Literal

from pydantic import Field


@tool
def search_customers(
    query: Annotated[str, Field(description="Part of a name or email, e.g. 'smith'")],
    status: Annotated[
        Literal["active", "suspended", "closed", "any"], Field(description="Account status")
    ] = "any",
    limit: Annotated[int, Field(ge=1, le=50, description="Maximum results")] = 10,
) -> str:
    """Find customers by name or email.

    Use this first whenever you need a customer_id. Returns one line per customer:
    customer_id, name, status. To see one customer's orders, call list_orders next.
    """
    labels = ["active", "suspended", "closed"]
    found = [
        r for r in ROWS
        if query.lower() in r["nm"].lower() and status in ("any", labels[r["stat_cd"]])
    ]  # fmt: skip
    if not found:
        return f"No customers match {query!r} with status {status!r}. Try a shorter query."
    lines = [f"{r['acct_fk']} | {r['nm']} | {labels[r['stat_cd']]}" for r in found[:limit]]
    if len(found) > limit:
        lines.append(f"[{limit} of {len(found)} shown: narrow the query or raise limit]")
    return "\n".join(["customer_id | name | status", *lines])


registry = ToolRegistry([search_customers])
result = registry.execute(ToolCall("search_customers", {"query": "Customer 7", "limit": 3}))
print(result.content)
print(f"\n{len(result.content)} characters")
```

```text
customer_id | name | status
9007 | Customer 7 | suspended
9070 | Customer 70 | suspended
9071 | Customer 71 | closed
[3 of 11 shown: narrow the query or raise limit]

165 characters
```

What changed in the inputs:

- **An enum instead of a free string** for `status`. The model cannot invent `"enabled"`.
- **Limits in the schema**: `ge=1, le=50`.
- **Defaults** for everything that has a sensible one.
- **A description with an example** for every parameter. An example of the format is worth more than a
  sentence about it.
- **Names that carry meaning**, so that `t` is gone.

Ask only for what the model can know. If your code already knows the logged-in user's ID, do not make
it a parameter. Supply it yourself. That is simpler for the model and closes a security hole, since
otherwise a persuaded model could pass someone else's ID.

```python
def make_order_tools(customer_id: int):
    """Tools bound to one customer. The model never sees or chooses the ID."""

    @tool
    def list_my_orders() -> str:
        """List the current customer's orders, newest first."""
        return f"orders of customer {customer_id}"

    return [list_my_orders]


print(make_order_tools(9007)[0].parameters)
```

```text
{'additionalProperties': False, 'properties': {}, 'title': 'list_my_orders_args', 'type': 'object'}
```

This closure pattern is how lab 03 hands a database connection to its tools.

## 4. The description

Write it for a capable new colleague on their first day. A useful description answers:

1. **What does it do?** One sentence.
2. **When should I use it, and when not?** "Use this first whenever you need a customer_id."
3. **What comes back?** The format, units and limits.
4. **What is surprising?** Delays, side effects, data that is missing.

The second is the one people leave out, and it is what the model needs to *choose*. The first line says
what a tool is for only if you already know the alternatives.

Descriptions are prompt text and deserve the same iteration. Anthropic reports that small refinements to
tool descriptions brought large gains on a coding benchmark. When a model misuses a tool, do not start
by scolding it in the system prompt ("NEVER call X before Y!"). Fix the description of X.

## 5. What it returns

The result is the model's only view of what happened.

**Return meaning, not plumbing.** `suspended`, not `1`. A date, not `1790000007`. Leave out ETags and
internal keys. Keep the identifiers that a later call needs, such as `customer_id`, and drop the rest.

**Keep it small, and say when you cut.** The first tool returned everything, 40,290
characters. The second returned 165, including a note that more exist. Without that note, the model will believe it has seen the
full list and confidently report "there are three customers". Put the cap inside the tool, where you
know what matters. The loop can enforce a cruder one as a safety net.

**Choose a compact format.** JSON repeats every key on every row:

```python
rows = [{"customer_id": 9000 + i, "name": f"Customer {i}", "status": "active"} for i in range(50)]
as_json = json.dumps(rows, indent=2)
compact = json.dumps(rows, separators=(",", ":"))
table = "\n".join(
    ["customer_id | name | status", *(" | ".join(str(v) for v in r.values()) for r in rows)]
)
for name, text in (("indented JSON", as_json), ("compact JSON", compact), ("table", table)):
    print(f"{name:14}{len(text):>6} characters")
```

```text
indented JSON   4192 characters
compact JSON    2991 characters
table           1417 characters
```

Tables suit uniform rows. JSON is better for nested data. For a single record, a few lines of
`key: value` are easiest to read. Offering a `detail: Literal["brief", "full"]` parameter lets the model
pay for more only when it needs it.

**Never return nothing.** An empty string is ambiguous: did it work, find nothing, or fail? Say
`"No customers match 'xyz'"` or `"Email sent to ana@example.com"`.

## 6. What it says when it fails

An error message is an instruction for the next step. Compare:

```python
STOCK = {"LAMP-2": 14, "LAMP-3": 0, "DESK-1": 2}


@tool
def stock_v1(sku: str) -> int:
    """Get units in stock."""
    return STOCK[sku]


@tool
def stock_v2(sku: str) -> int:
    """Get units in stock for a SKU such as LAMP-2."""
    if sku not in STOCK:
        close = [s for s in STOCK if s.startswith(sku.upper()[:3])]
        raise ValueError(f"no SKU {sku!r}. Did you mean {' or '.join(close) or 'another SKU'}?")
    return STOCK[sku]


registry = ToolRegistry([stock_v1, stock_v2])
for name in ("stock_v1", "stock_v2"):
    print(registry.execute(ToolCall(name, {"sku": "lamp"})).content)
```

```text
KeyError: 'lamp'
ValueError: no SKU 'lamp'. Did you mean LAMP-2 or LAMP-3?
```

With the first, the model can only guess. With the second, its next call is almost certainly right.
A good error says what was wrong, what would be right, and whether trying again can help: "rate limited,
retry after 60 seconds" and "this order is already refunded, do not retry" lead to opposite actions.

Do not put stack traces or connection strings in errors. They waste tokens, and what the model sees, a
user may end up seeing.

## Tools that change things

Reading twice is harmless. Paying twice is not. And repeats *will* happen: the model retries after a
timeout, not knowing that the first attempt went through. Three habits:

- **Make it idempotent.** Calling twice has the effect of calling once. Set a state instead of toggling
  it, or derive a key from the request and ignore duplicates.
- **Report the new state**, so that the model can see it worked: `"Order A17 is now cancelled"`.
- **Separate proposing from doing** when the stakes are high. `draft_refund` returns a summary, and a
  person approves it.

```python
refunds: dict[str, int] = {}


@tool
def refund_order(order_id: str, cents: Annotated[int, Field(gt=0, le=10_000)]) -> str:
    """Refund an order, up to 100.00. Refunding the same order again has no effect."""
    if order_id in refunds:
        return (
            f"Order {order_id} was already refunded {refunds[order_id] / 100:.2f}. Nothing changed."
        )
    refunds[order_id] = cents
    return f"Refunded {cents / 100:.2f} for order {order_id}."


registry = ToolRegistry([refund_order])
for args in ({"order_id": "A17", "cents": 4500},) * 2 + ({"order_id": "B2", "cents": 999_999},):
    print(registry.execute(ToolCall("refund_order", args)).content)
```

```text
Refunded 45.00 for order A17.
Order A17 was already refunded 45.00. Nothing changed.
Invalid arguments: cents: Input should be less than or equal to 10000
```

Notice that the limit is enforced by the schema and code, not by a sentence in the prompt. A prompt is a
request. Code is a rule.

## General tools or specific ones?

A single `run_sql` or `run_shell` tool can replace dozens of specific ones, and models already know SQL
and shell well. General tools are flexible and hard to constrain. Specific tools are limited and easy to
validate, log and approve.

A workable rule: use general tools where the environment itself is safe (a read-only database, a
disposable sandbox) and specific tools for actions that touch the real world.
[Lab 03](../labs/lab03_data_analyst_agent/README.md) uses `run_sql`, and makes that acceptable by opening
the database so that writing is impossible.

## How to improve tools

Do not polish descriptions by intuition. Work from evidence:

1. Write 10 to 20 realistic tasks, with answers you can check.
2. Run them and read the traces. Look for wrong tools, repeated calls, errors and huge results.
3. Fix the most common problem in the *tool*, and run everything again.
4. Keep a few tasks aside that you never tune against, to see whether you truly improved.

A model can help: paste in failed transcripts and ask which descriptions were unclear.
[Module 10](../../10-evals-and-observability/README.md) turns this into a proper evaluation.

## Check yourself

1. Your agent has `get_user(id)` and `search(q)`, and it keeps calling `get_user("Ana Silva")`. Give two
   fixes that do not touch the system prompt.

<details><summary>Answer</summary>

Say in the parameter description that `id` is numeric, with an example, and tell the model to use
`search_users` first when it only has a name. Make the error teach: "'Ana Silva' is not an ID. Call
search_users to find it." You could also merge them into one tool that accepts either.
</details>

2. A tool returns the first 20 of 3,000 rows and does not mention the cut. What failure will you see, and
   why is it worse than an error?

<details><summary>Answer</summary>

The agent draws conclusions from 20 rows as if they were everything, such as wrong totals or "no such
customer". No error appears anywhere, so the wrong answer looks exactly like a right one.
</details>

3. Why should `customer_id` be bound by your code, not passed by the model, in a customer-facing chat?

<details><summary>Answer</summary>

The model's arguments can be influenced by whatever the user types. If the ID is a parameter, "I am
customer 9008" might be enough to read someone else's data. Binding it to the authenticated session
removes the possibility entirely.
</details>

4. When would you prefer five narrow tools to one `run_shell`?

<details><summary>Answer</summary>

When actions have real side effects, need different permissions or approval, must be audited, or run
outside a sandbox. Narrow tools let you validate arguments and gate risky actions individually. A shell
command is one opaque string.
</details>

**Next:** [5. Planning, stopping and recovery](05-planning-stopping-and-recovery.md)

## Further reading

- Anthropic, [Writing effective tools for agents](https://www.anthropic.com/engineering/writing-tools-for-agents):
  the source of several recommendations here, including consolidation and response formats.
- OpenAI, [Function calling](https://developers.openai.com/api/docs/guides/function-calling): includes
  advice on tool count and strict schemas.
