"""An HTTP service in front of an agent: JSON and streaming, authenticated and bounded.

    uv run python modules/12-production/labs/lab01_agent_api/solution.py

runs an offline demo. To serve it for real, see the lab README.
"""

import asyncio
import json
import logging
import os
import secrets
import time
import uuid
from collections.abc import AsyncIterable, AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field

from aiprep import (
    LLM,
    AnthropicLLM,
    FakeLLM,
    Message,
    Tool,
    ToolRegistry,
    Usage,
    call,
    get_llm,
    tool,
)

log = logging.getLogger("agent_api")


@dataclass(frozen=True)
class Settings:
    api_keys: dict[str, str]
    """Secret key -> tenant name."""
    max_concurrent: int = 8
    timeout_seconds: float = 120.0
    max_steps: int = 8
    system: str = "You are a concise support assistant. Use tools instead of guessing."


@dataclass(frozen=True)
class Event:
    """Something that happened during a run. `type` is the SSE event name."""

    type: str
    data: dict[str, Any] = field(default_factory=dict)


class RunFailed(Exception):
    """A run ended without an answer. `code` is stable and safe to show to clients."""

    STATUS = {
        "refused": 422,
        "step_limit": 500,
        "truncated": 500,
        "upstream_error": 502,
        "deadline_exceeded": 504,
    }

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class RunRequest(BaseModel):
    task: str = Field(min_length=1, max_length=8_000)


class RunResponse(BaseModel):
    run_id: str
    answer: str
    steps: int
    input_tokens: int
    output_tokens: int


# --- Step 1: the agent loop as a stream of events ---------------------------------------


async def run_events(
    llm: LLM,
    tools: Sequence[Tool],
    task: str,
    *,
    system: str = "",
    max_steps: int = 8,
    timeout_seconds: float = 120.0,
) -> AsyncIterator[Event]:
    """Run the agent, yielding `tool_call`, `tool_result` and finally `answer` events.

    Raises RunFailed when there is no answer. The deadline covers the whole run, not each
    step. Nothing runs between yields, so closing the generator stops the agent.
    """
    deadline = time.monotonic() + timeout_seconds
    registry = ToolRegistry(tools)
    messages = [Message.user(task)]
    usage = Usage()

    async def before_deadline(awaitable: Any) -> Any:
        async with asyncio.timeout(max(0, deadline - time.monotonic())):
            return await awaitable

    try:
        for step in range(1, max_steps + 1):
            try:
                response = await before_deadline(
                    llm.acomplete(messages, system=system, tools=list(registry))
                )
            except TimeoutError:
                raise
            except Exception as e:
                log.exception("model call failed")  # the detail is for us, not the client
                raise RunFailed("upstream_error", "The model provider returned an error.") from e
            usage += response.usage
            messages.append(response.to_message())

            if response.stop_reason == "end_turn":
                yield Event(
                    "answer",
                    {
                        "text": response.text,
                        "steps": step,
                        "input_tokens": usage.input_tokens,
                        "output_tokens": usage.output_tokens,
                    },
                )
                return
            if response.stop_reason == "refusal":
                raise RunFailed("refused", "The model declined this request.")
            if response.stop_reason != "tool_use":
                raise RunFailed("truncated", "The model stopped before finishing.")

            for tool_call in response.tool_calls:
                yield Event("tool_call", {"tool": tool_call.name, "args": tool_call.args})
                result = await before_deadline(asyncio.to_thread(registry.execute, tool_call))
                messages.append(result)
                yield Event("tool_result", {"tool": tool_call.name, "is_error": result.is_error})
    except TimeoutError as e:
        raise RunFailed("deadline_exceeded", f"No answer within {timeout_seconds:g}s.") from e
    raise RunFailed("step_limit", f"No answer within {max_steps} steps.")


# --- Step 2: who is calling -------------------------------------------------------------


def authenticate(authorization: str | None, api_keys: dict[str, str]) -> str:
    """Return the tenant for an `Authorization: Bearer <key>` header, or raise a 401."""
    scheme, _, presented = (authorization or "").partition(" ")
    tenant = None
    if scheme.lower() == "bearer":
        for key, name in api_keys.items():
            # Constant-time, and no early exit: response time must not leak the key.
            if secrets.compare_digest(key.encode(), presented.encode()):
                tenant = name
    if tenant is None:
        raise HTTPException(
            401, "Missing or invalid API key.", headers={"WWW-Authenticate": "Bearer"}
        )
    return tenant


# --- Step 3: how much at once -----------------------------------------------------------


class Admission:
    """Caps concurrent runs. Over the limit we refuse at once instead of queueing."""

    def __init__(self, limit: int):
        self.limit = limit
        self.active = 0

    async def slot(self) -> AsyncIterator[None]:
        """A FastAPI dependency: holds a slot until the response has been fully sent."""
        if self.active >= self.limit:
            raise HTTPException(503, "At capacity. Try again.", headers={"Retry-After": "5"})
        self.active += 1  # no await since the check, so no other request can slip in
        try:
            yield
        finally:
            self.active -= 1


# --- Step 4: the HTTP surface -----------------------------------------------------------


def create_app(
    llm_factory: Callable[[], LLM], tools: Sequence[Tool], settings: Settings
) -> FastAPI:
    admission = Admission(settings.max_concurrent)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.llm = llm_factory()  # a bad configuration fails the deploy, not a user
        app.state.ready = True
        yield
        app.state.ready = False

    app = FastAPI(title="Agent API", lifespan=lifespan)
    app.state.ready = False
    app.state.admission = admission

    def tenant(authorization: Annotated[str | None, Header()] = None) -> str:
        return authenticate(authorization, settings.api_keys)

    # Parameters resolve in order: strangers are turned away before they can take a slot.
    Tenant = Annotated[str, Depends(tenant)]
    Slot = Annotated[None, Depends(admission.slot)]

    async def run(run_id: str, tenant: str, task: str) -> AsyncIterator[Event]:
        """`run_events` plus one structured log line per run, whatever the outcome."""
        started = time.monotonic()
        outcome: dict[str, Any] = {"status": "cancelled"}  # stays so if the client leaves
        events = run_events(
            app.state.llm,
            tools,
            task,
            system=settings.system,
            max_steps=settings.max_steps,
            timeout_seconds=settings.timeout_seconds,
        )
        try:
            async for event in events:
                if event.type == "answer":
                    used = {k: v for k, v in event.data.items() if k != "text"}
                    outcome = {"status": "ok", **used}
                yield event
        except RunFailed as e:
            outcome = {"status": e.code}
            raise
        finally:
            await events.aclose()
            ms = round((time.monotonic() - started) * 1000)
            log.info(json.dumps({"run_id": run_id, "tenant": tenant, "ms": ms, **outcome}))

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz")
    async def readyz(response: Response) -> dict[str, bool]:
        response.status_code = 200 if app.state.ready else 503
        return {"ready": app.state.ready}

    @app.post("/v1/runs")
    async def create_run(body: RunRequest, tenant: Tenant, slot: Slot) -> RunResponse:
        run_id = uuid.uuid4().hex
        try:
            async for event in run(run_id, tenant, body.task):
                if event.type == "answer":
                    answer = event.data
        except RunFailed as e:
            raise HTTPException(
                RunFailed.STATUS[e.code],
                {"code": e.code, "message": e.message, "run_id": run_id},
            ) from e
        return RunResponse(run_id=run_id, answer=answer.pop("text"), **answer)

    @app.post("/v1/runs/stream", response_class=EventSourceResponse)
    async def stream_run(
        body: RunRequest, tenant: Tenant, slot: Slot
    ) -> AsyncIterable[ServerSentEvent]:
        run_id = uuid.uuid4().hex
        yield ServerSentEvent(event="started", data={"run_id": run_id})
        try:
            async for event in run(run_id, tenant, body.task):
                yield ServerSentEvent(event=event.type, data=event.data)
        except RunFailed as e:
            # The 200 is already sent, so failure has to travel inside the stream.
            yield ServerSentEvent(event="error", data={"code": e.code, "message": e.message})

    return app


# --- Wiring: configuration comes from the environment ------------------------------------


@tool
def order_status(order_id: str) -> dict[str, str]:
    """Look up the current status of an order by its id, for example A-17."""
    orders = {"A-17": "shipped", "A-18": "processing"}
    if order_id not in orders:
        raise KeyError(f"no order {order_id}")
    return {"order_id": order_id, "status": orders[order_id]}


def demo_model(messages: list[Message]) -> Any:
    """Stands in for a model offline: look up the order, then answer."""
    if messages[-1].role == "user":
        return call("order_status", order_id="A-17")
    return f"Order A-17: {json.loads(messages[-1].content)['status']}."


def build_llm() -> LLM:
    if os.getenv("OFFLINE_DEMO") == "1":
        return FakeLLM(demo_model)
    if os.getenv("LLM_PROVIDER") == "bedrock":
        import anthropic

        # Credentials come from the container's IAM role and the region from AWS_REGION.
        return AnthropicLLM(os.environ["LLM_MODEL"], anthropic.AnthropicBedrock())
    return get_llm()


def build_app() -> FastAPI:
    """Entry point for `uvicorn --factory`. API_KEYS looks like `acme:key1,globex:key2`."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    pairs = [entry.split(":", 1) for entry in os.environ["API_KEYS"].split(",")]
    settings = Settings(
        api_keys={key: name for name, key in pairs},
        max_concurrent=int(os.getenv("MAX_CONCURRENT", "8")),
        timeout_seconds=float(os.getenv("RUN_TIMEOUT_SECONDS", "120")),
    )
    return create_app(build_llm, [order_status], settings)


def main() -> None:
    from fastapi.testclient import TestClient

    logging.basicConfig(format="log: %(message)s")
    log.setLevel(logging.INFO)
    settings = Settings(api_keys={"demo-key": "acme"})
    app = create_app(lambda: get_llm(fallback=demo_model), [order_status], settings)
    body = {"task": "Where is order A-17?"}
    auth = {"Authorization": "Bearer demo-key"}
    with TestClient(app) as client:
        print("no key ->", client.post("/v1/runs", json=body).status_code)
        print("JSON   ->", client.post("/v1/runs", json=body, headers=auth).json())
        print("stream ->")
        with client.stream("POST", "/v1/runs/stream", json=body, headers=auth) as response:
            for line in response.iter_lines():
                print("  ", line)


if __name__ == "__main__":
    main()
