import sqlite3
import time

import pytest

from aiprep import FakeLLM, ToolRegistry, call
from aiprep.types import ToolCall

FURNITURE = """SELECT SUM(o.quantity * p.price_cents) / 100.0 FROM orders o
JOIN products p ON p.id = o.product_id WHERE o.status = 'shipped' AND p.category = 'furniture'"""
ENDLESS = "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n) SELECT MAX(i) FROM n"


@pytest.fixture
def open_shop(lab, tmp_path):
    """A function, so that an unfinished `connect` fails the test and not its setup."""
    from shop import build_shop  # the lab fixture puts this folder on the path

    opened = []

    def open_shop():
        opened.append(lab.connect(build_shop(tmp_path / "shop.db")))
        return opened[-1]

    yield open_shop
    for connection in opened:
        connection.close()


def tool_runner(lab, db):
    registry = ToolRegistry(lab.make_tools(db, max_rows=5))
    return lambda name, **args: registry.execute(ToolCall(name, args, "1"))


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM orders",
        "DROP TABLE orders",
        "UPDATE products SET price_cents = 1",
        "WITH x AS (SELECT 1) INSERT INTO customers VALUES (999, 'x', 'DE')",
    ],
)
def test_step1_writes_are_impossible(open_shop, sql):
    db = open_shop()
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        db.execute(sql)


def test_step1_missing_file_is_an_error(lab, tmp_path):
    with pytest.raises(sqlite3.OperationalError):
        lab.connect(tmp_path / "nope.db").execute("SELECT 1 FROM sqlite_master")
    assert not (tmp_path / "nope.db").exists(), "opening must not create an empty database"


def test_step2_caps_rows(lab, open_shop):
    db = open_shop()
    columns, rows, more = lab.query(db, "SELECT id, status FROM orders ORDER BY id", max_rows=5)
    assert columns == ["id", "status"] and len(rows) == 5 and more is True
    assert lab.query(db, "SELECT id FROM products", max_rows=5)[2] is False


def test_step2_stops_runaway_queries(lab, open_shop):
    db = open_shop()
    start = time.monotonic()
    with pytest.raises(TimeoutError):
        lab.query(db, ENDLESS, max_rows=5, timeout=0.2)
    assert time.monotonic() - start < 2
    assert lab.query(db, "SELECT 1", max_rows=5)[1] == [(1,)], "connection must stay usable"


def test_step2_format(lab):
    assert lab.format_table(["name", "units"], [("lamp", 3), ("desk", None)]) == (
        "name | units\nlamp | 3\ndesk | NULL"
    )
    assert "(no rows)" in lab.format_table(["a"], [])
    assert "2" in lab.format_table(["a"], [(8,), (9,)], more=True).splitlines()[-1]


def test_step3_explore(lab, open_shop):
    run_tool = tool_runner(lab, open_shop())
    tables = run_tool("list_tables")
    assert "orders | 300" in tables.content
    described = run_tool("describe_table", table="orders").content
    assert "status" in described and "TEXT" in described and "2026-" in described


def test_step3_errors_teach(lab, open_shop):
    run_tool = tool_runner(lab, open_shop())
    missing = run_tool("describe_table", table="sales")
    assert missing.is_error and "orders" in missing.content, "list the tables that do exist"
    bad_column = run_tool("run_sql", sql="SELECT total FROM orders")
    assert bad_column.is_error and "total" in bad_column.content
    injected = run_tool("describe_table", table='orders"; DROP TABLE orders; --')
    assert injected.is_error


def test_step3_run_sql_tells_the_model_rows_are_missing(lab, open_shop):
    run_tool = tool_runner(lab, open_shop())
    out = run_tool("run_sql", sql="SELECT id FROM orders").content.splitlines()
    assert len(out) == 7 and "5" in out[-1]


def test_step4_agent_explores_recovers_and_answers(lab, open_shop):
    db = open_shop()
    llm = FakeLLM(
        [
            call("list_tables"),
            call("run_sql", sql="SELECT total FROM orders"),
            call("run_sql", sql=FURNITURE),
            "Furniture did best.",
        ]
    )
    result = lab.build_analyst(llm, db).run("Best category?")
    assert result.text == "Furniture did best."
    assert [m.is_error for m in result.messages if m.role == "tool"] == [False, True, False]
    assert "TODO" not in llm.requests[0]["system"] and len(llm.requests[0]["system"]) > 200


def test_step5_report_sees_only_real_evidence(lab, open_shop):
    db = open_shop()
    report = lab.Report(answer="x", findings=[])
    llm = FakeLLM(
        [
            [call("run_sql", sql="SELECT broken"), call("run_sql", sql="SELECT 41 + 1 AS n")],
            "It is 42.",
            report,
        ]
    )
    assert lab.write_report(llm, lab.build_analyst(llm, db).run("How many?")) == report
    prompt = llm.requests[-1]["messages"][0].content
    for expected in ("How many?", "SELECT 41 + 1 AS n", "n\n42", "It is 42."):
        assert expected in prompt
    assert "SELECT broken" not in prompt


def test_step6_verification(lab, open_shop):
    db = open_shop()
    truth = db.execute(FURNITURE).fetchone()[0]

    def problems(value, sql):
        finding = lab.Finding(claim="Furniture revenue", value=value, sql=sql)
        return lab.verify_report(db, lab.Report(answer="", findings=[finding]))

    assert problems(truth, FURNITURE) == []
    assert "Furniture revenue" in problems(truth + 100, FURNITURE)[0]
    assert problems(1, "SELECT id FROM orders"), "many rows cannot support one number"
    assert problems(1, "SELECT id, status FROM orders LIMIT 1")
    assert problems(1, "SELECT nope")
    assert problems(1, "SELECT SUM(quantity) FROM orders WHERE status = 'lost'"), "NULL result"
