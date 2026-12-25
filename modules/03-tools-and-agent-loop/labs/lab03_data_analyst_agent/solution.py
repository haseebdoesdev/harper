"""Lab 03 solution: an agent that answers business questions by exploring a SQL database."""

from __future__ import annotations

import sqlite3
import tempfile
import time
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel
from shop import build_shop

from aiprep import LLM, Agent, AgentResult, Tool, Tracer, call, get_llm, tool

SYSTEM = """You are a careful data analyst answering questions about a shop's SQLite database.

Work like this:
1. Look before you query: list the tables, then describe the ones you need. Never guess a column
   name or the values a column can hold.
2. Compute in SQL. Do not add up rows yourself.
3. If a query fails, read the error, fix the query and try again.
4. If the database cannot answer the question, say so and say what is missing.

Answer in at most three sentences. State the filters you applied, such as which order statuses
you counted, and give units."""


class Finding(BaseModel):
    """One claim, with the query that proves it."""

    claim: str
    value: float
    sql: str


class Report(BaseModel):
    answer: str
    findings: list[Finding]


def connect(path: str | Path) -> sqlite3.Connection:
    """Open the database so that writing to it is impossible, whatever the SQL says."""
    # Tools may run on worker threads, so the connection must not be tied to this one.
    return sqlite3.connect(
        f"{Path(path).resolve().as_uri()}?mode=ro", uri=True, check_same_thread=False
    )


def query(
    db: sqlite3.Connection, sql: str, *, max_rows: int, timeout: float = 2.0
) -> tuple[list[str], list[tuple], bool]:
    """Run one statement. Return column names, at most `max_rows` rows, and whether more exist."""
    deadline = time.monotonic() + timeout
    # SQLite calls this every 10,000 steps; returning True aborts the query.
    db.set_progress_handler(lambda: time.monotonic() > deadline, 10_000)
    try:
        cursor = db.execute(sql)
        rows = cursor.fetchmany(max_rows + 1)
    except sqlite3.OperationalError as e:
        if "interrupted" in str(e):
            raise TimeoutError(
                f"query stopped after {timeout:g}s. Check the JOIN conditions or add a WHERE"
            ) from e
        raise
    finally:
        db.set_progress_handler(None, 0)
    columns = [c[0] for c in cursor.description or []]
    return columns, rows[:max_rows], len(rows) > max_rows


def format_table(columns: Sequence[str], rows: Sequence[Sequence], more: bool = False) -> str:
    """Rows as compact pipe-separated text, with a note when rows were left out."""
    lines = [" | ".join(columns)]
    lines += [" | ".join("NULL" if v is None else str(v) for v in row) for row in rows]
    if not rows:
        lines.append("(no rows)")
    if more:
        lines.append(f"[only the first {len(rows)} rows: aggregate in SQL or add a WHERE clause]")
    return "\n".join(lines)


def table_names(db: sqlite3.Connection) -> list[str]:
    return [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]


def make_tools(db: sqlite3.Connection, *, max_rows: int = 20) -> list[Tool]:
    """The analyst's tools: list_tables, describe_table and run_sql."""

    @tool
    def list_tables() -> str:
        """List every table with its row count. Call this first."""
        rows = [
            (t, db.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]) for t in table_names(db)
        ]
        return format_table(["table", "rows"], rows)

    @tool
    def describe_table(table: str) -> str:
        """Show a table's columns and types plus three sample rows. Call before querying it."""
        tables = table_names(db)
        if table not in tables:  # also keeps arbitrary text out of the queries below
            raise ValueError(f"no table {table!r}. Tables: {', '.join(tables)}")
        columns = [(c[1], c[2]) for c in db.execute(f'PRAGMA table_info("{table}")')]
        names, rows, _ = query(db, f'SELECT * FROM "{table}"', max_rows=3)
        return (
            f"{format_table(['column', 'type'], columns)}\n\nSample:\n{format_table(names, rows)}"
        )

    @tool
    def run_sql(sql: str) -> str:
        """Run one read-only SQLite SELECT and get the result as a table.

        Returns only the first rows of a large result, so aggregate with SUM, COUNT and GROUP BY.
        """
        return format_table(*query(db, sql, max_rows=max_rows))

    return [list_tables, describe_table, run_sql]


def build_analyst(llm: LLM, db: sqlite3.Connection, *, tracer: Tracer | None = None) -> Agent:
    return Agent(llm, system=SYSTEM, tools=make_tools(db), max_steps=15, tracer=tracer)


def write_report(llm: LLM, result: AgentResult) -> Report:
    """Turn a finished run into claims that each carry their own evidence."""
    evidence = "\n\n".join(
        f"SQL: {c.args.get('sql')}\nRESULT:\n{answer.content}"
        for turn in result.messages
        for c in turn.tool_calls
        for answer in result.messages
        if c.name == "run_sql" and answer.tool_call_id == c.id and not answer.is_error
    )
    return llm.parse(
        f"<question>{result.messages[0].content}</question>\n<evidence>\n{evidence}\n</evidence>\n"
        f"<answer>{result.text}</answer>\n\n"
        "Break the answer into findings, one per number it states. For each, give the number and "
        "a query from the evidence, or a simpler one, that returns exactly that number as a single "
        "value.",
        Report,
    )


def verify_report(db: sqlite3.Connection, report: Report, *, tolerance: float = 0.01) -> list[str]:
    """Re-run each finding's query. Return one problem per finding that does not hold up."""
    problems = []
    for f in report.findings:
        try:
            _, rows, more = query(db, f.sql, max_rows=1)
            if more or len(rows) != 1 or len(rows[0]) != 1:
                problems.append(f"{f.claim}: query must return a single value")
            elif not isinstance(rows[0][0], int | float):
                problems.append(f"{f.claim}: query returned {rows[0][0]!r}, not a number")
            elif abs(rows[0][0] - f.value) > tolerance:
                problems.append(f"{f.claim}: claimed {f.value:g}, database says {rows[0][0]:g}")
        except (sqlite3.Error, TimeoutError) as e:
            problems.append(f"{f.claim}: {e}")
    return problems


REVENUE = (
    "SELECT SUM(o.quantity * p.price_cents) / 100.0 AS revenue FROM orders o "
    "JOIN products p ON p.id = o.product_id WHERE o.status = 'shipped'"
)
BY_CATEGORY = REVENUE.replace("SELECT ", "SELECT p.category, ") + (
    " GROUP BY p.category ORDER BY revenue DESC"
)


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        db = connect(build_shop(Path(folder) / "shop.db"))
        furniture = f"{REVENUE} AND p.category = 'furniture'"
        amount = db.execute(furniture).fetchone()[0]
        text = f"Furniture earned the most: {amount:,.2f}, counting shipped orders only."
        llm = get_llm(
            fallback=[
                call("list_tables"),
                [call("describe_table", table="orders"), call("describe_table", table="products")],
                call("run_sql", sql="SELECT category, SUM(total) FROM orders GROUP BY category"),
                call("run_sql", sql=BY_CATEGORY),
                text,
                Report(
                    answer=text,
                    findings=[Finding(claim="Furniture revenue", value=amount, sql=furniture)],
                ),
            ]
        )
        tracer = Tracer()
        agent = build_analyst(llm, db, tracer=tracer)
        result = agent.run("Which product category earned the most revenue?")
        print(tracer.tree())
        print(f"\n{result.text}")
        report = write_report(llm, result)
        print(f"\n{len(report.findings)} findings, problems: {verify_report(db, report) or 'none'}")
        db.close()


if __name__ == "__main__":
    main()
