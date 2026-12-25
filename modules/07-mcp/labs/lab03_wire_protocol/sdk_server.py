"""The official SDK's server, so you can check that your client speaks real MCP."""

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

mcp = MCPServer("sdk-server", version="1.0.0")


@mcp.tool()
async def count_words(text: str, ctx: Context) -> int:
    """Count the words in a text."""
    if not text.strip():
        raise ToolError("text is empty")
    await ctx.report_progress(1, 1, "counted")  # arrives before the response
    return len(text.split())


if __name__ == "__main__":
    mcp.run()
