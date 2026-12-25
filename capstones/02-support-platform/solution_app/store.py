"""Milestone 1a: the database, where tenant isolation is enforced."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date

from .models import NotFound, Order, Principal, Refund

SCHEMA = """
CREATE TABLE orders (
    tenant_id TEXT NOT NULL,
    id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    item TEXT NOT NULL,
    total_cents INTEGER NOT NULL,
    delivered_on TEXT,
    PRIMARY KEY (tenant_id, id)
);
CREATE TABLE refunds (
    id INTEGER PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    order_id TEXT NOT NULL,
    amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
    reason TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending', 'paid', 'rejected')),
    decided_by TEXT NOT NULL DEFAULT '',
    request_key TEXT NOT NULL,
    UNIQUE (tenant_id, request_key),
    FOREIGN KEY (tenant_id, order_id) REFERENCES orders (tenant_id, id)
);
"""


class Store:
    """SQLite behind a lock, because tools run in worker threads."""

    def __init__(self, path: str = ":memory:"):
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.executescript(SCHEMA)
        self._lock = threading.RLock()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Everything inside happens completely or not at all, with no other writer between."""
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
            self._db.execute("COMMIT")

    def _rows(self, sql: str, *args: object) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    def add_order(self, order: Order) -> None:
        delivered = order.delivered_on.isoformat() if order.delivered_on else None
        self._rows(
            "INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?)",
            order.tenant_id, order.id, order.customer_id, order.item, order.total_cents, delivered,
        )  # fmt: skip

    def list_orders(self, principal: Principal) -> list[Order]:
        """The orders this principal may see, sorted by id.

        A customer sees their own. Staff see every order of their own tenant.
        """
        sql = "SELECT * FROM orders WHERE tenant_id = ?"
        args = [principal.tenant_id]
        if principal.role != "staff":
            sql += " AND customer_id = ?"
            args.append(principal.user_id)
        return [_order(row) for row in self._rows(sql + " ORDER BY id", *args)]

    def get_order(self, principal: Principal, order_id: str) -> Order:
        """One order, under the same visibility rule as `list_orders`.

        Raise `NotFound` with the same message whether the order is missing or belongs to
        someone else. A different message would confirm that the order exists.
        """
        for order in self.list_orders(principal):
            if order.id == order_id:
                return order
        raise NotFound(f"no order {order_id!r} on this account")

    def add_refund(
        self, order: Order, amount_cents: int, reason: str, status: str, by: str, key: str
    ) -> Refund:
        (row,) = self._rows(
            "INSERT INTO refunds (tenant_id, order_id, amount_cents, reason, status, decided_by,"
            " request_key) VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING *",
            order.tenant_id, order.id, amount_cents, reason, status, by, key,
        )  # fmt: skip
        return _refund(row)

    def refunds(self, tenant_id: str, *, order_id: str = "", status: str = "") -> list[Refund]:
        """A tenant's refunds, oldest first, optionally for one order or one status."""
        sql = "SELECT * FROM refunds WHERE tenant_id = ?"
        args = [tenant_id]
        if order_id:
            sql += " AND order_id = ?"
            args.append(order_id)
        if status:
            sql += " AND status = ?"
            args.append(status)
        return [_refund(row) for row in self._rows(sql + " ORDER BY id", *args)]

    def refund_by_key(self, tenant_id: str, key: str) -> Refund | None:
        rows = self._rows(
            "SELECT * FROM refunds WHERE tenant_id = ? AND request_key = ?", tenant_id, key
        )
        return _refund(rows[0]) if rows else None

    def settle(self, tenant_id: str, refund_id: int, status: str, by: str) -> Refund | None:
        """Move a *pending* refund to `status`. Returns None if it was not pending.

        The condition is part of the UPDATE, so if two people click at once only one wins.
        """
        rows = self._rows(
            "UPDATE refunds SET status = ?, decided_by = ?"
            " WHERE tenant_id = ? AND id = ? AND status = 'pending' RETURNING *",
            status, by, tenant_id, refund_id,
        )  # fmt: skip
        return _refund(rows[0]) if rows else None


def _order(row: sqlite3.Row) -> Order:
    delivered = date.fromisoformat(row["delivered_on"]) if row["delivered_on"] else None
    return Order(
        row["id"], row["tenant_id"], row["customer_id"], row["item"], row["total_cents"], delivered
    )


def _refund(row: sqlite3.Row) -> Refund:
    return Refund(**{k: row[k] for k in row.keys() if k != "request_key"})
