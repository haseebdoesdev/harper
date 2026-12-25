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
    server = MCPServer("support")

    @server.tool()
    def search_help(
        query: Annotated[str, Field(description="What the customer wants to know")],
    ) -> dict:
        """Search the shop's help pages. Use it for any question about policy or products."""
        passages = knowledge.search(principal.tenant_id, query)
        return {"passages": [{"page": p.page, "text": p.text} for p in passages]}

    @server.tool()
    def list_orders() -> dict:
        """List the customer's orders. Use it when they do not give an order id."""
        return {"orders": [describe(o) for o in store.list_orders(principal)]}

    @server.tool()
    def get_order(order_id: OrderId) -> dict:
        """Look up one of the customer's orders."""
        with explain_errors():
            return describe(store.get_order(principal, order_id))

    @server.tool()
    def request_refund(
        order_id: OrderId,
        amount_cents: Annotated[int, Field(description="In cents: 49.99 dollars is 4999")],
        reason: Annotated[str, Field(description="The customer's reason, in a few words")],
    ) -> dict:
        """Request a refund. Call it only after the customer has asked for one.

        The status is "paid" if the money is on its way, or "pending" if a person has to
        approve it first. Tell the customer which.
        """
        with explain_errors():
            key = f"{conversation_id}:{order_id}:{amount_cents}"
            refund = refunds.request(principal, order_id, amount_cents, reason, key)
        return {
            "refund_id": refund.id,
            "status": refund.status,
            "amount_cents": refund.amount_cents,
        }

    return server
