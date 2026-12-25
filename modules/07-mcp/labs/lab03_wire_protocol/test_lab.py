import asyncio
import io
import json
import sys
from pathlib import Path

import pytest

from aiprep import tool

VERSION = "2026-07-28"
SDK_SERVER = [sys.executable, str(Path(__file__).with_name("sdk_server.py"))]


@tool
def shout(text: str) -> str:
    """Upper-case a text."""
    if text == "boom":
        raise ValueError("too loud")
    return text.upper()


@pytest.fixture
def server(lab):
    return lab.Server("test", "1.2.3", [shout])


def request(method, id=1, meta=None, **params):
    meta = {
        "io.modelcontextprotocol/protocolVersion": VERSION,
        "io.modelcontextprotocol/clientCapabilities": {},
    } | (meta or {})
    return {"jsonrpc": "2.0", "id": id, "method": method, "params": params | {"_meta": meta}}


# Step 1


def test_envelopes(lab):
    assert lab.ok(7, {"a": 1}) == {"jsonrpc": "2.0", "id": 7, "result": {"a": 1}}
    assert lab.error("x", -1, "no") == {
        "jsonrpc": "2.0",
        "id": "x",
        "error": {"code": -1, "message": "no"},
    }
    assert lab.error(None, -1, "no", {"d": 1})["error"]["data"] == {"d": 1}
    assert "id" not in lab.error(None, -1, "no")
    assert lab.error(0, -1, "no")["id"] == 0, "0 is a valid id"


def test_bad_json_and_bad_requests(server):
    assert json.loads(server.handle_line("{oops"))["error"]["code"] == -32700
    for bad in ([], {"id": 1, "method": "tools/list"}, {"jsonrpc": "2.0", "id": 1}):
        assert server.handle(bad)["error"]["code"] == -32600
    assert server.handle(request("tools/list", id=None))["error"]["code"] == -32600


def test_notifications_get_no_answer(server):
    note = {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 1}}
    assert server.handle(note) is None
    assert server.handle_line(json.dumps(note)) is None


# Step 2


@pytest.mark.parametrize("missing", ["protocolVersion", "clientCapabilities"])
def test_metadata_is_required(server, missing):
    message = request("tools/list")
    del message["params"]["_meta"][f"io.modelcontextprotocol/{missing}"]
    response = server.handle(message)
    assert response["error"]["code"] == -32602 and response["id"] == 1


def test_no_params_at_all(server):
    response = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert response["error"]["code"] == -32602


def test_unsupported_version_lists_what_is_supported(server):
    old = {"io.modelcontextprotocol/protocolVersion": "1900-01-01"}
    response = server.handle(request("tools/list", meta=old))
    assert response["error"]["code"] == -32022
    assert response["error"]["data"] == {"supported": [VERSION], "requested": "1900-01-01"}


def test_requests_do_not_depend_on_earlier_ones(server):
    # No handshake: the very first message can be a tool call.
    response = server.handle(request("tools/call", name="shout", arguments={"text": "hi"}))
    assert response["result"]["content"][0]["text"] == "HI"


# Step 3


def test_discover_and_list(server):
    found = server.handle(request("server/discover", id="d"))
    assert found["id"] == "d" and found["result"]["supportedVersions"] == [VERSION]
    assert "tools" in found["result"]["capabilities"]
    assert found["result"]["_meta"]["io.modelcontextprotocol/serverInfo"]["version"] == "1.2.3"
    listed = server.handle(request("tools/list"))["result"]
    assert listed["tools"][0]["name"] == "shout"
    assert listed["tools"][0]["inputSchema"]["required"] == ["text"]
    for result in (found["result"], listed):
        assert result["resultType"] == "complete"
        assert {"ttlMs", "cacheScope"} <= set(result)


def test_unknown_method(server):
    assert server.handle(request("tools/explode"))["error"]["code"] == -32601


# Step 4


def test_unknown_tool_is_a_protocol_error(server):
    for name in ("nope", None, ["shout"]):
        assert server.handle(request("tools/call", name=name))["error"]["code"] == -32602


@pytest.mark.parametrize(
    ("arguments", "expected"), [({"text": "boom"}, "too loud"), ({}, "text"), ({"text": 3}, "text")]
)
def test_failed_tools_are_results_not_errors(server, arguments, expected):
    response = server.handle(request("tools/call", name="shout", arguments=arguments))
    assert response["result"]["isError"] is True
    assert expected in response["result"]["content"][0]["text"]


def test_serve_writes_exactly_one_line_per_request(server):
    lines = [
        json.dumps(request("tools/call", id=1, name="shout", arguments={"text": "a\nb"})),
        "",
        json.dumps({"jsonrpc": "2.0", "method": "notifications/cancelled"}),
        "not json",
        json.dumps(request("tools/list", id=2)),
    ]
    out = io.StringIO()
    server.serve(io.StringIO("\n".join(lines) + "\n"), out)
    replies = [json.loads(line) for line in out.getvalue().splitlines()]
    assert [r.get("id") for r in replies] == [1, None, 2]
    assert replies[0]["result"]["content"][0]["text"] == "A\nB"


def test_official_client_can_use_your_server(lab):
    from mcp import Client, StdioServerParameters

    async def go():
        launch = StdioServerParameters(command=sys.executable, args=[lab.__file__, "--serve"])
        async with Client(launch, read_timeout_seconds=10) as client:
            names = [t.name for t in (await client.list_tools()).tools]
            good = await client.call_tool("convert", {"celsius": 100})
            bad = await client.call_tool("convert", {"celsius": -300})
            return client.protocol_version, names, good, bad

    version, names, good, bad = asyncio.run(go())
    assert version == VERSION and names == ["convert"]
    assert good.content[0].text == "212.0" and bad.is_error


# Step 5


def test_your_client_can_use_an_official_server(lab):
    log = []
    with lab.StdioClient(SDK_SERVER, log=log.append) as client:
        assert VERSION in client.request("server/discover")["supportedVersions"]
        assert client.request("tools/list")["tools"][0]["name"] == "count_words"
        assert client.call_tool("count_words", {"text": "one two three"}) == ("3", False)
        text, failed = client.call_tool("count_words", {"text": " "})
        assert failed and "empty" in text
        with pytest.raises(lab.RpcError) as e:
            client.request("no/such")
        assert e.value.code == -32601
    assert client.process.returncode is not None, "the subprocess must not outlive the client"
    ids = [json.loads(line[2:])["id"] for line in log if line.startswith("> ")]
    assert len(set(ids)) == len(ids) == 5


def script(*messages, then=""):
    """A server that reads one line, writes fixed messages, then exits."""
    code = "import sys; sys.stdin.readline()\n"
    code += "".join(f"print({json.dumps(json.dumps(m))}, flush=True)\n" for m in messages)
    return [sys.executable, "-c", code + then]


def test_client_skips_notifications_and_other_answers(lab):
    progress = {"jsonrpc": "2.0", "method": "notifications/progress", "params": {"progress": 1}}
    stale = {"jsonrpc": "2.0", "id": 99, "result": {"content": "wrong"}}
    mine = {"jsonrpc": "2.0", "id": 1, "result": {"content": "right"}}
    with lab.StdioClient(script(progress, stale, mine)) as client:
        assert client.request("x")["content"] == "right"
        assert client.notifications == [progress]


def test_client_reports_a_dead_server_instead_of_hanging(lab):
    with lab.StdioClient(script()) as client:
        with pytest.raises(ConnectionError):
            client.request("x")


# Step 6


def test_encode_header(lab):
    assert lab.encode_header("get_weather") == "get_weather"
    # These pairs come from the specification's own table.
    assert lab.encode_header("Hello, 世界") == "=?base64?SGVsbG8sIOS4lueVjA==?="
    assert lab.encode_header(" padded ") == "=?base64?IHBhZGRlZCA=?="
    assert lab.encode_header("line1\nline2") == "=?base64?bGluZTEKbGluZTI=?="
    assert lab.encode_header("=?base64?literal?=") == "=?base64?PT9iYXNlNjQ/bGl0ZXJhbD89?="


def test_http_headers_mirror_the_body(lab):
    headers = lab.http_headers(request("tools/call", name="shout", arguments={}))
    assert headers["Mcp-Method"] == "tools/call" and headers["Mcp-Name"] == "shout"
    assert headers["MCP-Protocol-Version"] == VERSION
    assert "text/event-stream" in headers["Accept"]
    assert lab.http_headers(request("resources/read", uri="a://b"))["Mcp-Name"] == "a://b"
    assert "Mcp-Name" not in lab.http_headers(request("tools/list"))


def test_header_mismatch(lab):
    message = request("tools/call", name="delete_all", arguments={})
    good = lab.http_headers(message)
    assert lab.header_mismatch(message, good) is None
    assert lab.header_mismatch(message, {k.lower(): v for k, v in good.items()}) is None
    # A gateway that allows "read" by header must not be fooled by a body that says otherwise.
    assert lab.header_mismatch(message, good | {"Mcp-Name": "read"}) == "Mcp-Name"
    encoded = good | {"Mcp-Name": "=?base64?ZGVsZXRlX2FsbA==?="}
    assert lab.header_mismatch(message, encoded) is None, "decode before you compare"
    assert lab.header_mismatch(message, {}) == "MCP-Protocol-Version"
