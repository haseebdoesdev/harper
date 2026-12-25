"""MCP over stdio from scratch: a server and a client, with no SDK.

Speaks protocol revision 2026-07-28. Covers discovery and tools, which is enough to work
with the official SDK in both directions.

python starter.py           run the client against the server and print the wire traffic
python starter.py --serve   serve over stdio
"""

from __future__ import annotations

import itertools
import subprocess
import sys
from collections.abc import Callable, Iterable, Mapping
from typing import IO, Any

from aiprep import Tool, tool

VERSION = "2026-07-28"
META = "io.modelcontextprotocol/"

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
UNSUPPORTED_VERSION = -32022

Json = dict[str, Any]


class RpcError(Exception):
    """A JSON-RPC error: raised by the server's handlers, and by the client on receipt."""

    def __init__(self, code: int, message: str, data: Any = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


# Step 1: the envelope


def ok(request_id: str | int, result: Json) -> Json:
    """A success response."""
    raise NotImplementedError("Step 1: a success response")


def error(request_id: str | int | None, code: int, message: str, data: Any = None) -> Json:
    """An error response. Leave `id` out when the request's id could not be read."""
    raise NotImplementedError("Step 1: an error response")


# Steps 2 to 4: the server


class Server:
    def __init__(self, name: str, version: str, tools: Iterable[Tool]):
        self.info = {"name": name, "version": version}
        self.tools = {t.name: t for t in tools}
        self.methods: dict[str, Callable[[Json], Json]] = {
            "server/discover": self.discover,
            "tools/list": self.list_tools,
            "tools/call": self.call_tool,
        }

    def handle_line(self, line: str) -> str | None:
        """One line in, one line out, or None when there is nothing to answer."""
        raise NotImplementedError("Step 1: parse the line, call handle, serialize the answer")

    def handle(self, message: Any) -> Json | None:
        """Answer one message. Notifications get no answer, not even an error."""
        raise NotImplementedError(
            "Step 1: validate the envelope and answer. Step 2 adds check_meta"
        )

    def discover(self, params: Json) -> Json:
        raise NotImplementedError("Step 3: versions, capabilities, ttlMs and cacheScope")

    def list_tools(self, params: Json) -> Json:
        raise NotImplementedError("Step 3: name, description and inputSchema for each tool")

    def call_tool(self, params: Json) -> Json:
        raise NotImplementedError("Step 4: protocol errors raise, tool failures return isError")

    def serve(self, stdin: IO[str], stdout: IO[str]) -> None:
        """Answer messages until the client closes our stdin."""
        raise NotImplementedError(
            "Step 4: read lines until EOF, write and flush one line per answer"
        )


def check_meta(params: Any) -> None:
    """Every request must state its protocol version and the client's capabilities."""
    raise NotImplementedError("Step 2: require the version and capabilities, reject other versions")


# Step 5: the client


class StdioClient:
    """Launches a server as a subprocess and talks to it. Use as a context manager."""

    def __init__(self, command: list[str], log: Callable[[str], None] = lambda line: None):
        self.command = command
        self.log = log
        self.notifications: list[Json] = []
        self._ids = itertools.count(1)

    def __enter__(self) -> StdioClient:
        self.process = subprocess.Popen(
            self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8"
        )
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.process.stdin.close()  # the polite way to ask a stdio server to stop
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        self.process.stdout.close()

    def request(self, method: str, **params: Any) -> Json:
        """Send a request and return its result, or raise RpcError."""
        raise NotImplementedError("Step 5: add _meta, send, read until your id comes back")

    def call_tool(self, name: str, arguments: Json) -> tuple[str, bool]:
        """Call a tool. Returns its text and whether it failed."""
        raise NotImplementedError("Step 5: send tools/call, check resultType, join the text blocks")


# Step 6: the same message over HTTP

NAME_FIELDS = {"tools/call": "name", "prompts/get": "name", "resources/read": "uri"}


def encode_header(value: str) -> str:
    """Make a value safe for an HTTP header, using the spec's base64 form when needed."""
    raise NotImplementedError("Step 6: plain if safe, base64 form otherwise")


def decode_header(value: str) -> str:
    """Undo `encode_header`."""
    raise NotImplementedError("Step 6: the inverse of encode_header")


def http_headers(message: Json) -> dict[str, str]:
    """The headers a Streamable HTTP client must send along with this request."""
    raise NotImplementedError("Step 6: mirror version, method and name")


def header_mismatch(message: Json, received: Mapping[str, str]) -> str | None:
    """The name of the first MCP header that is missing or disagrees with the body, or None."""
    raise NotImplementedError("Step 6: compare case-insensitive names and decoded values")


@tool
def convert(celsius: float) -> str:
    """Convert a temperature from Celsius to Fahrenheit."""
    if celsius < -273.15:
        raise ValueError("below absolute zero")
    return f"{celsius * 9 / 5 + 32:.1f}"


def main() -> None:
    if "--serve" in sys.argv:
        Server("from-scratch", "1.0.0", [convert]).serve(sys.stdin, sys.stdout)
        return
    with StdioClient([sys.executable, __file__, "--serve"], log=print) as client:
        client.request("server/discover")
        client.request("tools/list")
        client.call_tool("convert", {"celsius": 21})
        client.call_tool("convert", {"celsius": -300})


if __name__ == "__main__":
    main()
