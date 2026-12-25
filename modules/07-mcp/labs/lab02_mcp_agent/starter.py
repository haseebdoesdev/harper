"""An MCP host: connects to several servers and gives one agent all their tools.

The model never talks to a server. It asks for a tool, and this host decides whether the
call happens, sends it, and passes back the result.
"""

from __future__ import annotations

import asyncio
import sys
from collections.abc import Awaitable, Callable, Mapping
from contextlib import AsyncExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mcp import Client, StdioServerParameters
from mcp.types import CallToolResult
from mcp.types import Tool as McpTool

from aiprep import LLM, Message, Tool, ToolCall, call, get_llm

MAX_RESULT_CHARS = 8_000


@dataclass
class ServerConfig:
    """What *you* decide about a server. None of it comes from the server itself."""

    target: Any  # anything mcp.Client accepts: a URL, StdioServerParameters, an MCPServer
    allow: set[str] | None = None  # tool names to expose; None exposes them all
    auto_approve: frozenset[str] = frozenset()  # tool names that may run without asking
    pins: Mapping[str, str] | None = None  # tool name -> fingerprint reviewed earlier


@dataclass
class RemoteTool:
    """Where an exposed tool name leads."""

    server: str
    name: str  # the server's own name for it
    spec: Tool  # what the model is shown


# Called with (server, tool, arguments). Return True to let the call through.
Approver = Callable[[str, str, dict[str, Any]], Awaitable[bool]]


async def deny_all(server: str, tool: str, args: dict[str, Any]) -> bool:
    return False


def exposed_name(server: str, tool: str) -> str:
    """The name the model sees: `server__tool`, using only characters model APIs accept."""
    raise NotImplementedError("Step 1: prefix, replace illegal characters, keep it under 64")


def fingerprint(tool: McpTool) -> str:
    """A hash of everything about the tool that the model reads."""
    raise NotImplementedError("Step 4: hash the name, description and input schema")


def result_to_text(result: CallToolResult, limit: int = MAX_RESULT_CHARS) -> str:
    """Flatten a tool result into text for the model, and keep it from flooding the context."""
    raise NotImplementedError(
        "Step 1: flatten the content blocks, truncate, never return an empty string"
    )


class Host:
    """Use as `async with Host(llm, servers) as host: await host.run(task)`."""

    def __init__(
        self,
        llm: LLM,
        servers: Mapping[str, ServerConfig],
        *,
        system: str = "",
        approve: Approver = deny_all,
        max_steps: int = 10,
        tool_timeout: float = 30,
    ):
        self.llm = llm
        self.servers = servers
        self.system = system
        self.approve = approve
        self.max_steps = max_steps
        self.tool_timeout = tool_timeout
        self.tools: dict[str, RemoteTool] = {}
        self.problems: list[str] = []  # servers and tools left out, and why
        self._clients: dict[str, Client] = {}
        self._stack = AsyncExitStack()

    async def __aenter__(self) -> Host:
        raise NotImplementedError(
            "Step 2: connect to every server, collect tools, survive failures"
        )

    async def __aexit__(self, *exc_info: Any) -> None:
        raise NotImplementedError("Step 2: close every client")

    async def _add_tools(self, server: str, config: ServerConfig, client: Client) -> None:
        raise NotImplementedError("Step 2: list all pages, then filter, then register")

    async def call_tool(self, tool_call: ToolCall) -> Message:
        """Run one tool call. Every failure becomes a result the model can read."""
        raise NotImplementedError("Step 3: look up, approve, call, translate errors")

    async def run(self, task: str) -> str:
        """The agent loop from module 03, with tool calls that go over MCP."""
        raise NotImplementedError("Step 5: the agent loop, awaiting the model and the tools")


def _not_local(**_: Any) -> None:
    raise RuntimeError("this tool lives on an MCP server: call it through Host.call_tool")


SYSTEM = "You are a shop assistant. Look things up before you answer. Be brief."

DEMO_SCRIPT = [
    call("inventory__search", product="mouse"),
    call("orders__search", sku="MS-200"),
    call("orders__cancel", order_id="A-1"),
    "The wireless mouse is out of stock, so I cancelled delayed order A-1 and refunded it.",
]


async def demo() -> None:
    from servers import inventory_server

    async def approve(server: str, tool: str, args: dict[str, Any]) -> bool:
        print(f"[approval] {server}.{tool}({args}) -> yes")
        return True

    servers_file = str(Path(__file__).with_name("servers.py"))
    servers = {
        "inventory": ServerConfig(inventory_server(), auto_approve=frozenset({"search"})),
        "orders": ServerConfig(
            StdioServerParameters(command=sys.executable, args=[servers_file, "orders"]),
            auto_approve=frozenset({"search"}),
        ),
        "payments": ServerConfig(StdioServerParameters(command="not-installed")),
    }
    async with Host(get_llm(fallback=DEMO_SCRIPT), servers, system=SYSTEM, approve=approve) as host:
        print("tools:", list(host.tools))
        print("problems:", host.problems)
        print(await host.run("A customer's wireless mouse is late. If it is sold out, cancel it."))


if __name__ == "__main__":
    asyncio.run(demo())
