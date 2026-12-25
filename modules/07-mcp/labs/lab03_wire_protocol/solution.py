"""MCP over stdio from scratch: a server and a client, with no SDK.

Speaks protocol revision 2026-07-28. Covers discovery and tools, which is enough to work
with the official SDK in both directions.

python solution.py           run the client against the server and print the wire traffic
python solution.py --serve   serve over stdio
"""

from __future__ import annotations

import base64
import itertools
import json
import subprocess
import sys
from collections.abc import Callable, Iterable, Mapping
from typing import IO, Any

from pydantic import ValidationError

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
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def error(request_id: str | int | None, code: int, message: str, data: Any = None) -> Json:
    """An error response. Leave `id` out when the request's id could not be read."""
    body: Json = {"code": code, "message": message}
    if data is not None:
        body["data"] = data
    response: Json = {"jsonrpc": "2.0", "error": body}
    if request_id is not None:
        response["id"] = request_id
    return response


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
        try:
            message = json.loads(line)
        except json.JSONDecodeError as e:
            response = error(None, PARSE_ERROR, f"Parse error: {e}")
        else:
            response = self.handle(message)
        # json.dumps escapes newlines inside strings, so a message is always one line.
        return None if response is None else json.dumps(response)

    def handle(self, message: Any) -> Json | None:
        """Answer one message. Notifications get no answer, not even an error."""
        if (
            not isinstance(message, dict)
            or message.get("jsonrpc") != "2.0"
            or not isinstance(message.get("method"), str)
        ):
            return error(None, INVALID_REQUEST, "Not a JSON-RPC 2.0 request")
        if "id" not in message:
            return None
        request_id = message["id"]
        if not isinstance(request_id, str | int) or isinstance(request_id, bool):
            return error(None, INVALID_REQUEST, "id must be a string or an integer")
        try:
            params = message.get("params", {})
            check_meta(params)
            method = self.methods.get(message["method"])
            if method is None:
                raise RpcError(METHOD_NOT_FOUND, f"Method not found: {message['method']}")
            result = {"resultType": "complete", **method(params)}
            result["_meta"] = {f"{META}serverInfo": self.info}
            return ok(request_id, result)
        except RpcError as e:
            return error(request_id, e.code, e.message, e.data)

    def discover(self, params: Json) -> Json:
        return {
            "supportedVersions": [VERSION],
            "capabilities": {"tools": {}},
            "ttlMs": 0,
            "cacheScope": "private",
        }

    def list_tools(self, params: Json) -> Json:
        # Same order every time: it keeps the host's prompt cache warm.
        tools = [
            {"name": t.name, "description": t.description, "inputSchema": t.parameters}
            for t in self.tools.values()
        ]
        return {"tools": tools, "ttlMs": 0, "cacheScope": "private"}

    def call_tool(self, params: Json) -> Json:
        name = params.get("name")
        if not isinstance(name, str) or name not in self.tools:
            # The caller got the protocol wrong: a protocol error.
            raise RpcError(INVALID_PARAMS, f"Unknown tool: {name}")
        try:
            text, failed = self.tools[name].run(params.get("arguments") or {}), False
        except ValidationError as e:
            problems = [f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()]
            text, failed = f"Invalid arguments: {'; '.join(problems)}", True
        except Exception as e:  # noqa: BLE001 - the model can react to a failed tool
            text, failed = f"{type(e).__name__}: {e}", True
        return {"content": [{"type": "text", "text": text}], "isError": failed}

    def serve(self, stdin: IO[str], stdout: IO[str]) -> None:
        """Answer messages until the client closes our stdin."""
        for line in stdin:
            if not line.strip():
                continue
            response = self.handle_line(line)
            if response is not None:
                stdout.write(response + "\n")
                stdout.flush()  # without this the client waits forever for buffered output


def check_meta(params: Any) -> None:
    """Every request must state its protocol version and the client's capabilities."""
    meta = params.get("_meta") if isinstance(params, dict) else None
    if not isinstance(meta, dict):
        raise RpcError(INVALID_PARAMS, "params._meta is required")
    for key in (f"{META}protocolVersion", f"{META}clientCapabilities"):
        if key not in meta:
            raise RpcError(INVALID_PARAMS, f"params._meta is missing {key}")
    requested = meta[f"{META}protocolVersion"]
    if requested != VERSION:
        raise RpcError(
            UNSUPPORTED_VERSION,
            "Unsupported protocol version",
            {"supported": [VERSION], "requested": requested},
        )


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
        request_id = next(self._ids)
        params["_meta"] = {
            f"{META}protocolVersion": VERSION,
            f"{META}clientInfo": {"name": "from-scratch", "version": "1.0.0"},
            f"{META}clientCapabilities": {},
        }
        line = json.dumps({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})
        self.log(f"> {line}")
        self.process.stdin.write(line + "\n")
        self.process.stdin.flush()
        for line in self.process.stdout:
            self.log(f"< {line.rstrip()}")
            message = json.loads(line)
            if "method" in message:
                self.notifications.append(message)
            elif message.get("id") == request_id:
                if "error" in message:
                    e = message["error"]
                    raise RpcError(e["code"], e["message"], e.get("data"))
                return message["result"]
        raise ConnectionError("the server closed its output before answering")

    def call_tool(self, name: str, arguments: Json) -> tuple[str, bool]:
        """Call a tool. Returns its text and whether it failed."""
        result = self.request("tools/call", name=name, arguments=arguments)
        if result.get("resultType", "complete") != "complete":
            raise NotImplementedError(f"this client cannot handle {result['resultType']!r}")
        text = "\n".join(b["text"] for b in result["content"] if b["type"] == "text")
        return text, result.get("isError", False)


# Step 6: the same message over HTTP

NAME_FIELDS = {"tools/call": "name", "prompts/get": "name", "resources/read": "uri"}


def encode_header(value: str) -> str:
    """Make a value safe for an HTTP header, using the spec's base64 form when needed."""
    printable = all(" " <= c <= "~" or c == "\t" for c in value)
    looks_encoded = value.startswith("=?base64?") and value.endswith("?=")
    if printable and value == value.strip() and not looks_encoded:
        return value
    return f"=?base64?{base64.b64encode(value.encode()).decode()}?="


def decode_header(value: str) -> str:
    """Undo `encode_header`."""
    if value.startswith("=?base64?") and value.endswith("?="):
        return base64.b64decode(value[len("=?base64?") : -len("?=")]).decode()
    return value


def http_headers(message: Json) -> dict[str, str]:
    """The headers a Streamable HTTP client must send along with this request."""
    params = message["params"]
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": params["_meta"][f"{META}protocolVersion"],
        "Mcp-Method": message["method"],
    }
    if message["method"] in NAME_FIELDS:
        headers["Mcp-Name"] = encode_header(params[NAME_FIELDS[message["method"]]])
    return headers


def header_mismatch(message: Json, received: Mapping[str, str]) -> str | None:
    """The name of the first MCP header that is missing or disagrees with the body, or None."""
    got = {k.lower(): v for k, v in received.items()}
    for name, expected in http_headers(message).items():
        if not name.lower().startswith("mcp-"):
            continue
        value = got.get(name.lower())
        # Compare decoded values: a client may encode a name that did not need it.
        if value is None or decode_header(value) != decode_header(expected):
            return name
    return None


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
