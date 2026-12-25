"""Two small MCP servers from two different "teams". Both have a tool called `search`.

python servers.py orders      serve one of them over stdio
"""

import sys

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel

STOCK = {"KB-100": ("Mechanical keyboard", 4), "MS-200": ("Wireless mouse", 0)}


class Item(BaseModel):
    sku: str
    name: str
    in_stock: int


class Order(BaseModel):
    id: str
    sku: str
    status: str


def inventory_server() -> MCPServer:
    mcp = MCPServer("inventory", version="1.0.0")

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
    def search(product: str) -> list[Item]:
        """Search the catalogue by product name. Returns SKUs and stock levels."""
        return [
            Item(sku=sku, name=n, in_stock=count)
            for sku, (n, count) in STOCK.items()
            if product.lower() in n.lower()
        ]

    return mcp


def orders_server() -> MCPServer:
    mcp = MCPServer("orders", version="1.0.0")
    orders = {"A-1": Order(id="A-1", sku="MS-200", status="delayed")}

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
    def search(sku: str) -> list[Order]:
        """Find orders that contain a SKU."""
        return [o for o in orders.values() if o.sku == sku]

    @mcp.tool()
    def cancel(order_id: str) -> Order:
        """Cancel an order and refund the customer. Cannot be undone."""
        if order_id not in orders:
            raise ToolError(f"No order {order_id!r}. Search by SKU to find order ids.")
        orders[order_id].status = "cancelled"
        return orders[order_id]

    return mcp


if __name__ == "__main__":
    {"inventory": inventory_server, "orders": orders_server}[sys.argv[1]]().run()
