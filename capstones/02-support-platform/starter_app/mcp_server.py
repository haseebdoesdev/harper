"""Milestone 3: the platform's capabilities as an MCP server."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from .knowledge import KnowledgeBase
from .models import Order, Principal, SupportError
from .refunds import RefundService
from .store import Store

OrderId = Annotated[str, Field(description="Order id, such as A-1001")]


@contextmanager
def explain_errors() -> Iterator[None]:
    """Turn a `SupportError` into a `ToolError`, whose message the model gets to read.

    The MCP SDK hides the text of any other exception, which is what we want: a stack trace
    or an SQL error helps an attacker more than it helps the model.
    """
    try:
        yield
    except SupportError as e:
        raise ToolError(str(e)) from e


def describe(order: Order) -> dict[str, object]:
    """The fields of an order that the model needs, and no others."""
    return {
        "order_id": order.id,
        "item": order.item,
        "total_cents": order.total_cents,
        "delivered_on": order.delivered_on.isoformat() if order.delivered_on else None,
    }


def build_server(
    principal: Principal,
    conversation_id: str,
    store: Store,
    refunds: RefundService,
    knowledge: KnowledgeBase,
) -> MCPServer:
    """A server that acts for one principal in one conversation.

    Tools: `search_help(query)`, `list_orders()`, `get_order(order_id)` and
    `request_refund(order_id, amount_cents, reason)`.

    No tool takes a tenant or customer id. The principal is fixed here, so the model has no
    way to ask for someone else's data, however it is persuaded.

    `search_help` returns `{"passages": [{"page", "text"}, ...]}`, `list_orders` returns
    `{"orders": [...]}`, `get_order` returns `describe(order)`, and `request_refund` returns
    `{"refund_id", "status", "amount_cents"}`. Build the refund's request key from the
    conversation, order and amount, so a repeated call cannot pay twice.
    """
    raise NotImplementedError("Milestone 3: build the MCP server")
