import asyncio
import json
import time

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from aiprep import FakeLLM, LLMResponse, call, tool

AUTH = {"Authorization": "Bearer k-acme"}
BODY = {"task": "Where is A-17?"}


@tool
def lookup(order_id: str) -> str:
    """Look up an order."""
    return f"{order_id} shipped"


SCRIPT = [call("lookup", order_id="A-17"), "It shipped."]


def make_app(lab, script=None, llm=None, **settings):
    settings = lab.Settings(api_keys={"k-acme": "acme", "k-globex": "globex"}, **settings)
    return lab.create_app(lambda: llm or FakeLLM(script or SCRIPT), [lookup], settings)


async def collect(events):
    return [e async for e in events]


def sse(text):
    """Parse an SSE body into (event, data) pairs."""
    out = []
    for block in text.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        if "event" in fields:
            out.append((fields["event"], json.loads(fields["data"])))
    return out


# Step 1


def test_events_come_in_order_and_usage_adds_up(lab):
    llm = FakeLLM(SCRIPT)
    events = asyncio.run(collect(lab.run_events(llm, [lookup], "Where is A-17?")))
    assert [e.type for e in events] == ["tool_call", "tool_result", "answer"]
    assert events[0].data == {"tool": "lookup", "args": {"order_id": "A-17"}}
    assert events[-1].data["text"] == "It shipped."
    assert events[-1].data["steps"] == 2
    assert events[-1].data["input_tokens"] > 0
    assert llm.requests[1]["messages"][-1].content == "A-17 shipped"


def test_closing_the_stream_stops_the_agent(lab):
    llm = FakeLLM(lambda _: call("lookup", order_id="A-17"))

    async def leave_after_first_event():
        events = lab.run_events(llm, [lookup], "x", max_steps=50)
        await anext(events)
        await events.aclose()

    asyncio.run(leave_after_first_event())
    assert len(llm.requests) == 1


@pytest.mark.parametrize(
    ("script", "code"),
    [
        ([LLMResponse(stop_reason="refusal")], "refused"),
        ([LLMResponse("half an ans", stop_reason="max_tokens")], "truncated"),
        ([ConnectionError("secret-host:443 refused")], "upstream_error"),
        ([call("lookup", order_id="1")] * 3, "step_limit"),
    ],
)
def test_failures_have_stable_codes(lab, script, code):
    with pytest.raises(lab.RunFailed) as e:
        asyncio.run(collect(lab.run_events(FakeLLM(script), [lookup], "x", max_steps=3)))
    assert e.value.code == code
    assert "secret-host" not in e.value.message


def test_deadline_covers_the_whole_run(lab):
    """Each step is well inside the timeout; together they are not."""

    @tool
    def slow() -> str:
        """Take a while."""
        time.sleep(0.08)
        return "ok"

    llm = FakeLLM(lambda _: call("slow"))
    with pytest.raises(lab.RunFailed) as e:
        asyncio.run(collect(lab.run_events(llm, [slow], "x", max_steps=50, timeout_seconds=0.2)))
    assert e.value.code == "deadline_exceeded"
    assert len(llm.requests) < 5


# Step 2


def test_authenticate(lab):
    keys = {"k-acme": "acme", "k-globex": "globex"}
    assert lab.authenticate("Bearer k-globex", keys) == "globex"
    assert lab.authenticate("bearer k-acme", keys) == "acme"
    for bad in (None, "", "Bearer", "Bearer nope", "Basic k-acme", "k-acme", "Bearer k-acmé"):
        with pytest.raises(HTTPException) as e:
            lab.authenticate(bad, keys)
        assert e.value.status_code == 401


# Step 3


def test_admission_refuses_when_full_and_frees_slots(lab):
    async def scenario():
        admission = lab.Admission(1)
        held = admission.slot()
        await anext(held)
        with pytest.raises(HTTPException) as e:
            await anext(admission.slot())
        assert e.value.status_code == 503
        assert "Retry-After" in e.value.headers
        assert admission.active == 1, "a refused request must not change the count"
        await held.aclose()
        assert admission.active == 0

    asyncio.run(scenario())


# Step 4


def test_health_and_readiness_differ(lab):
    app = make_app(lab)
    cold = TestClient(app)  # without `with`, startup has not run
    assert cold.get("/healthz").status_code == 200
    assert cold.get("/readyz").status_code == 503
    with TestClient(app) as client:
        assert client.get("/readyz").status_code == 200


def test_json_run(lab):
    with TestClient(make_app(lab)) as client:
        r = client.post("/v1/runs", json=BODY, headers=AUTH)
        assert r.status_code == 200
        assert (r.json()["answer"], r.json()["steps"]) == ("It shipped.", 2)
        assert r.json()["run_id"]


def test_bad_requests_never_reach_the_model(lab):
    llm = FakeLLM([])
    app = make_app(lab, llm=llm)
    with TestClient(app) as client:
        assert client.post("/v1/runs", json=BODY).status_code == 401
        assert client.post("/v1/runs/stream", json=BODY).status_code == 401
        assert client.post("/v1/runs", json={"task": ""}, headers=AUTH).status_code == 422
        huge = {"task": "x" * 100_000}
        assert client.post("/v1/runs", json=huge, headers=AUTH).status_code == 422
    assert llm.requests == []
    assert app.state.admission.active == 0


def test_json_failure_maps_to_status(lab):
    with TestClient(make_app(lab, [RuntimeError("boom")])) as client:
        r = client.post("/v1/runs", json=BODY, headers=AUTH)
        assert r.status_code == 502
        assert r.json()["detail"]["code"] == "upstream_error"
        assert "boom" not in r.text


def test_stream_sends_each_event(lab):
    app = make_app(lab)
    with TestClient(app) as client:
        r = client.post("/v1/runs/stream", json=BODY, headers=AUTH)
    assert r.headers["content-type"].startswith("text/event-stream")
    events = sse(r.text)
    assert [name for name, _ in events] == ["started", "tool_call", "tool_result", "answer"]
    assert events[-1][1]["text"] == "It shipped."
    assert app.state.admission.active == 0


def test_stream_reports_failure_in_band(lab):
    app = make_app(lab, [RuntimeError("boom")])
    with TestClient(app) as client:
        r = client.post("/v1/runs/stream", json=BODY, headers=AUTH)
    assert r.status_code == 200
    assert sse(r.text)[-1][0] == "error"
    assert sse(r.text)[-1][1]["code"] == "upstream_error"
    assert app.state.admission.active == 0, "a failed run must give its slot back"


def test_slot_is_held_while_the_agent_runs(lab):
    """The model looks at the counter in the middle of a run, on both endpoints."""
    seen = []
    app = None

    def observe(_):
        seen.append(app.state.admission.active)
        return "done"

    app = make_app(lab, llm=FakeLLM(observe), max_concurrent=1)
    with TestClient(app) as client:
        client.post("/v1/runs", json=BODY, headers=AUTH)
        client.post("/v1/runs/stream", json=BODY, headers=AUTH)
        app.state.admission.active = 1
        assert client.post("/v1/runs/stream", json=BODY, headers=AUTH).status_code == 503
    assert seen == [1, 1]
