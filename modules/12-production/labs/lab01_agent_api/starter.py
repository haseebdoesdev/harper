# ruff: noqa: F401 - the unused imports are ones you will need
"""Lab 01 starter: put an agent behind HTTP. The brief is in README.md.

uv run pytest modules/12-production/labs/lab01_agent_api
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
    raise NotImplementedError("Step 1: loop, yielding an Event for everything that happens")
    yield Event("never")  # keeps this an async generator until you write yours


# --- Step 2: who is calling -------------------------------------------------------------


def authenticate(authorization: str | None, api_keys: dict[str, str]) -> str:
    """Return the tenant for an `Authorization: Bearer <key>` header, or raise a 401."""
    raise NotImplementedError("Step 2: parse the header and compare keys in constant time")


# --- Step 3: how much at once -----------------------------------------------------------


class Admission:
    """Caps concurrent runs. Over the limit we refuse at once instead of queueing."""

    def __init__(self, limit: int):
        self.limit = limit
        self.active = 0

    async def slot(self) -> AsyncIterator[None]:
        """A FastAPI dependency: holds a slot until the response has been fully sent."""
        raise NotImplementedError("Step 3: refuse when full, otherwise hold a slot")
        yield  # keeps this an async generator until you write yours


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
        raise NotImplementedError("Step 4: run to completion, return JSON or the right status")

    @app.post("/v1/runs/stream", response_class=EventSourceResponse)
    async def stream_run(
        body: RunRequest, tenant: Tenant, slot: Slot
    ) -> AsyncIterable[ServerSentEvent]:
        raise NotImplementedError("Step 4: yield one ServerSentEvent per Event")
        yield ServerSentEvent()  # keeps this an async generator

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
