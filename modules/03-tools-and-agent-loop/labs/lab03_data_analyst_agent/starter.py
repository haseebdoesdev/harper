"""Lab 03: an agent that answers business questions by exploring a SQL database."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel

from aiprep import LLM, Agent, AgentResult, Tool, Tracer

SYSTEM = "TODO (step 4): tell the analyst how to work"


class Finding(BaseModel):
    """One claim, with the query that proves it."""

    claim: str
    value: float
    sql: str


class Report(BaseModel):
    answer: str
    findings: list[Finding]


def connect(path: str | Path) -> sqlite3.Connection:
    """Open the database so that writing to it is impossible, whatever the SQL says.

    Tools may run on worker threads, so also pass check_same_thread=False.
    """
    raise NotImplementedError("Step 1: open read-only")


def query(
    db: sqlite3.Connection, sql: str, *, max_rows: int, timeout: float = 2.0
) -> tuple[list[str], list[tuple], bool]:
    """Run one statement. Return column names, at most `max_rows` rows, and whether more exist.

    Raise TimeoutError, with advice in the message, when the query runs longer than `timeout`.
    """
    raise NotImplementedError("Step 2: run a query with limits")


def format_table(columns: Sequence[str], rows: Sequence[Sequence], more: bool = False) -> str:
    """Rows as compact pipe-separated text, with a note when rows were left out.

    name | units
    lamp | 3
    desk | NULL

    With no rows, add a "(no rows)" line: an empty result must not look like a failure.
    """
    raise NotImplementedError("Step 2: format rows for the model")


def make_tools(db: sqlite3.Connection, *, max_rows: int = 20) -> list[Tool]:
    """The analyst's tools: list_tables(), describe_table(table) and run_sql(sql)."""
    raise NotImplementedError("Step 3: define the three tools")


def build_analyst(llm: LLM, db: sqlite3.Connection, *, tracer: Tracer | None = None) -> Agent:
    """An Agent with SYSTEM, the tools and a sensible step limit."""
    raise NotImplementedError("Step 4: assemble the agent")


def write_report(llm: LLM, result: AgentResult) -> Report:
    """Turn a finished run into claims that each carry their own evidence.

    Show the model the question, every successful run_sql call with its result, and the answer.
    """
    raise NotImplementedError("Step 5: extract findings")


def verify_report(db: sqlite3.Connection, report: Report, *, tolerance: float = 0.01) -> list[str]:
    """Re-run each finding's query. Return one problem per finding that does not hold up."""
    raise NotImplementedError("Step 6: check the claims against the database")
