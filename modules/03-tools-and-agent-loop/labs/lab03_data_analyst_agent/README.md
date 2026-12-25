# Lab 03: a data analyst agent

*"Which product category earned the most revenue?"* Somebody asks a question like this every day, and
somebody else drops their work to write the SQL. You will build an agent that explores a database it has
never seen, writes and corrects its own queries, and then backs up every number it reports.

This lab is about the parts around the model: safe access, tools that teach, and verification.

**Time:** 3 to 4 hours. **Read first:** lessons [4](../../lessons/04-designing-tools.md) and
[5](../../lessons/05-planning-stopping-and-recovery.md).

**Edit:** `starter.py`. Use `Agent`, `tool` and the rest of `aiprep` freely.

```bash
uv run pytest modules/03-tools-and-agent-loop/labs/lab03_data_analyst_agent -k step1
```

## The database

`shop.py` creates a small SQLite database, the same every time:

```mermaid
erDiagram
    customers ||--o{ orders : place
    products ||--o{ orders : "appear in"
    customers {
        int id
        text name
        text country
    }
    products {
        int id
        text name
        text category
        int price_cents
    }
    orders {
        int id
        int customer_id
        int product_id
        int quantity
        text status
        text ordered_on
    }
```

It contains two traps that real databases have too. Prices are in *cents*. And an order's status can be
`shipped`, `returned` or `cancelled`, so adding up all orders overstates revenue.

## Step 1: make damage impossible

The model will write SQL that you have not reviewed. Telling it "only use SELECT" is a request, and
checking whether the text starts with `SELECT` is easy to get around (one of the tests hides an
`INSERT` behind a `WITH`). Remove the ability instead: open the file read-only.

SQLite accepts a URI: `file:///path/to/shop.db?mode=ro`, with `uri=True`. `Path.as_uri()` builds the
first part and handles spaces and special characters. As a bonus, a wrong path becomes an error instead
of a new, empty database.

**It works when** `-k step1` passes.

## Step 2: limit what a query can cost

Read-only does not mean harmless. A bad join can run for hours, and `SELECT *` can return a million rows.

- `query` fetches `max_rows + 1` rows. If the extra one arrives, you know there is more without
  counting everything.
- For the time limit, use `db.set_progress_handler(callback, n)`. SQLite calls your function every `n`
  internal steps and aborts if it returns true. Turn the resulting `OperationalError` ("interrupted") into
  a `TimeoutError` that suggests what to change. Remove the handler afterwards, or it will also abort the
  next query.
- `format_table` turns rows into compact text. Say so explicitly when there are no rows, or when some
  were left out.

**It works when** `-k step2` passes.

## Step 3: three tools

Define them inside `make_tools`, so that they can use `db` without the model knowing that it exists.

| Tool | Returns |
|---|---|
| `list_tables()` | Every table with its row count |
| `describe_table(table)` | Column names and types, plus three sample rows |
| `run_sql(sql)` | The result, at most `max_rows` rows |

The sample rows matter. A column called `status` of type `TEXT` does not tell the model that the values
are lowercase `shipped`. Three rows do.

You cannot use a `?` placeholder for a table name. Check the name against the real list first, and if it
is wrong, put the real names in the error. Let SQLite's own errors through: "no such column: total" is
exactly what the model needs.

**It works when** `-k step3` passes.

## Step 4: assemble the agent

Write `SYSTEM` and `build_analyst`. Describe how a careful analyst works: look at the schema before
querying, compute in SQL and not in your head, recover from errors, and admit when the data cannot answer
the question. Ask for the filters to be stated in the answer. "Revenue was 82,000" and "revenue from
shipped orders was 82,000" are different claims.

**It works when** `-k step4` passes.

## Step 5: turn prose into claims

An answer in prose is hard to check. `write_report` makes a second model call that splits it into
`Finding`s, each with a number and the SQL that produces it. Give that call the question, the answer and
the evidence: every `run_sql` call that *succeeded*, with its result. Match a call to its result by
`tool_call_id`.

**It works when** `-k step5` passes.

## Step 6: check the claims

`verify_report` runs each finding's query again and compares. Report a problem when the query fails,
returns more than a single value, returns something that is not a number, or disagrees with the claim.

This catches a real class of error: a number the model misread, rounded or made up. It cannot catch a
query that is valid but answers the *wrong question*, such as forgetting to exclude cancelled orders.
That is why the answer must state its filters, and why
[module 10](../../../10-evals-and-observability/README.md) exists.

**It works when** all tests pass.

## See it run

```bash
uv run python modules/03-tools-and-agent-loop/labs/lab03_data_analyst_agent/solution.py
```

You will see the trace as a tree. Look for the first `run_sql`: it uses a column that does not exist,
the error goes back, and the next query is right. The end reads:

```text
Furniture earned the most: 60,480.00, counting shipped orders only.

1 findings, problems: none
```

With a real model configured, change the question in `main` and try these. The last two are meant to be
hard:

- "Which country returns the most, relative to what it orders?"
- "How did revenue develop from July to September?"
- "What was our profit on lamps?" (There is no cost data. Does it admit that?)
- "Who is our best customer?" (Best by what? Does it say how it decided?)

## Stretch goals

1. **Send it back.** If verification finds problems, return them to the agent and let it correct itself, at
   most twice.
2. **Charts.** Add a `plot(sql, kind)` tool that saves an image and returns its path and a one-line summary.
3. **Your own data.** Load a CSV file with `sqlite3` and ask about something you know well. Where does it go
   wrong? Fix the tools, not the prompt.
4. **A scoreboard.** Write ten questions with known answers, run them all, and count. You have just built
   your first evaluation.
