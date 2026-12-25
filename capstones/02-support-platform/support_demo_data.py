"""Tenants, orders and a scripted model for tests and demos. Provided."""

from __future__ import annotations

import json
import re
from datetime import date

from aiprep import Message, ToolCall, call

TODAY = date(2026, 6, 15)

# id, name, refund window in days, automatic refund limit in cents
TENANTS = [("aurora", "Aurora Bikes", 30, 5_000), ("nimbus", "Nimbus Audio", 14, 10_000)]

# id, tenant, customer, item, total in cents, delivered on
ORDERS = [
    ("A-1001", "aurora", "maya", "City bike", 64_900, date(2026, 6, 1)),
    ("A-1002", "aurora", "maya", "Bike bell", 1_900, date(2026, 6, 10)),
    ("A-1003", "aurora", "tomas", "Helmet", 7_900, date(2026, 6, 5)),
    ("A-1004", "aurora", "maya", "Rain cape", 4_500, date(2026, 4, 1)),
    ("A-1005", "aurora", "maya", "Pannier bags", 8_900, None),
    ("N-2001", "nimbus", "maya", "Headphones", 19_900, date(2026, 6, 8)),
    ("N-2002", "nimbus", "ines", "Ear tips", 1_200, date(2026, 6, 9)),
]

# Demo tokens only. Real ones come from your identity provider and never live in code.
TOKENS = {
    "maya-aurora-token": ("aurora", "maya", "customer"),
    "tomas-aurora-token": ("aurora", "tomas", "customer"),
    "maya-nimbus-token": ("nimbus", "maya", "customer"),
    "aurora-staff-token": ("aurora", "sam", "staff"),
    "nimbus-staff-token": ("nimbus", "kai", "staff"),
}


def dollars(cents: int) -> str:
    return f"${cents / 100:,.2f}"


def offline_model(messages: list[Message]) -> str | ToolCall:
    """A rule-based stand-in for a model. It understands refunds, orders and questions."""
    start = max(i for i, m in enumerate(messages) if m.role == "user")
    text, results = messages[start].content, messages[start + 1 :]
    results = [m for m in results if m.role == "tool"]
    order_id = re.search(r"\b[A-Z]-\d{4}\b", text)
    if results and results[-1].is_error:
        reason = results[-1].content.rsplit(": ", 1)[-1]
        return f"Sorry, I can't do that: {reason}."
    data = json.loads(results[-1].content) if results else {}

    if "refund" in text.lower() and order_id:
        if not results:
            return call("get_order", order_id=order_id[0])
        if "status" not in data:
            asked = re.search(r"\$(\d+)", text)
            cents = int(asked[1]) * 100 if asked else data["total_cents"]
            return call(
                "request_refund", order_id=order_id[0], amount_cents=cents, reason="asked to"
            )
        amount = dollars(data["amount_cents"])
        if data["status"] == "paid":
            return f"Done. Your {amount} refund is on its way."
        return f"I have asked for a {amount} refund. A person will review it and get back to you."
    if order_id or "my orders" in text.lower():
        if not results:
            return call("get_order", order_id=order_id[0]) if order_id else call("list_orders")
        orders = data.get("orders", [data])
        return "\n".join(
            f"{o['order_id']}: {o['item']}, {dollars(o['total_cents'])}" for o in orders
        )
    if not results:
        return call("search_help", query=text)
    if not data["passages"]:
        return "I don't have an answer to that. Shall I pass it to a colleague?"
    return data["passages"][0]["text"].partition("\n")[2]
