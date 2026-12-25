"""An MCP host: connects to several servers and gives one agent all their tools.

The model never talks to a server. It asks for a tool, and this host decides whether the
call happens, sends it, and passes back the result.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import sys
from collections.abc import Awaitable, Callable, Mapping
from contextlib import AsyncExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mcp import Client, MCPError, StdioServerParameters
from mcp.types import CallToolResult
from mcp.types import Tool as McpTool

from aiprep import LLM, LLMError, Message, Tool, ToolCall, call, get_llm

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
    name = re.sub(r"[^a-zA-Z0-9_-]", "_", f"{server}__{tool}")
    if len(name) > 64:
        # Truncating alone could make two long names equal, so keep a piece of the hash.
        name = f"{name[:55]}_{hashlib.sha256(name.encode()).hexdigest()[:8]}"
    return name


def fingerprint(tool: McpTool) -> str:
    """A hash of everything about the tool that the model reads."""
    seen = {"name": tool.name, "description": tool.description, "input": tool.input_schema}
    return hashlib.sha256(json.dumps(seen, sort_keys=True).encode()).hexdigest()[:16]


def result_to_text(result: CallToolResult, limit: int = MAX_RESULT_CHARS) -> str:
    """Flatten a tool result into text for the model, and keep it from flooding the context."""
    parts = []
    for block in result.content:
        if block.type == "text":
            parts.append(block.text)
        elif block.type == "resource_link":
            parts.append(f"[resource: {block.uri}]")
        else:
            parts.append(f"[{block.type} content omitted]")
    text = "\n".join(parts)
    if not text and result.structured_content is not None:
        text = json.dumps(result.structured_content)
    if len(text) > limit:
        text = f"{text[:limit]}\n[truncated: {len(text) - limit} more characters]"
    return text or "(no output)"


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
        async with AsyncExitStack() as stack:
            for name, config in self.servers.items():
                try:
                    client = await stack.enter_async_context(
                        Client(config.target, read_timeout_seconds=self.tool_timeout)
                    )
                    await self._add_tools(name, config, client)
                except Exception as e:  # noqa: BLE001 - one broken server must not stop the rest
                    self.problems.append(f"{name}: unavailable ({type(e).__name__}: {e})")
                else:
                    self._clients[name] = client
            self._stack = stack.pop_all()
        return self

    async def __aexit__(self, *exc_info: Any) -> None:
        # Close without passing the exception on: a client that sees one re-raises it wrapped
        # in an ExceptionGroup, and `except LLMError` around the host would stop working.
        await self._stack.aclose()

    async def _add_tools(self, server: str, config: ServerConfig, client: Client) -> None:
        found: list[McpTool] = []
        cursor = None
        while True:
            page = await client.list_tools(cursor=cursor)
            found += page.tools
            cursor = page.next_cursor
            if not cursor:
                break
        for t in found:
            if config.allow is not None and t.name not in config.allow:
                continue
            if config.pins is not None and config.pins.get(t.name) != fingerprint(t):
                self.problems.append(f"{server}: {t.name} is new or changed since it was reviewed")
                continue
            name = exposed_name(server, t.name)
            spec = Tool(name, t.description or "", t.input_schema, fn=_not_local)
            self.tools[name] = RemoteTool(server, t.name, spec)

    async def call_tool(self, tool_call: ToolCall) -> Message:
        """Run one tool call. Every failure becomes a result the model can read."""
        remote = self.tools.get(tool_call.name)
        if remote is None:
            known = ", ".join(self.tools) or "none"
            return Message.tool_result(
                tool_call, f"Unknown tool {tool_call.name!r}. Available: {known}", True
            )
        config = self.servers[remote.server]
        if remote.name not in config.auto_approve and not await self.approve(
            remote.server, remote.name, tool_call.args
        ):
            return Message.tool_result(tool_call, "The user declined this call.", True)
        try:
            result = await self._clients[remote.server].call_tool(remote.name, tool_call.args)
        except MCPError as e:
            return Message.tool_result(tool_call, f"{remote.server} failed: {e}", True)
        return Message.tool_result(tool_call, result_to_text(result), bool(result.is_error))

    async def run(self, task: str) -> str:
        """The agent loop from module 03, with tool calls that go over MCP."""
        messages = [Message.user(task)]
        specs = [t.spec for t in self.tools.values()]
        for _ in range(self.max_steps):
            response = await self.llm.acomplete(messages, system=self.system, tools=specs)
            messages.append(response.to_message())
            if response.stop_reason == "end_turn":
                return response.text
            if response.stop_reason != "tool_use":
                raise LLMError(f"agent stopped early: {response.stop_reason}")
            messages += await asyncio.gather(*(self.call_tool(c) for c in response.tool_calls))
        raise LLMError(f"agent did not finish within {self.max_steps} steps")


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
