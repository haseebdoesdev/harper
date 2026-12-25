"""One small interface over several model providers, plus a scripted fake for offline work."""

from __future__ import annotations

import asyncio
import itertools
import json
import os
from collections.abc import Callable, Iterable, Iterator, Sequence
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from aiprep.tools import Tool
from aiprep.types import LLMError, LLMResponse, Message, StopReason, ToolCall, Usage

M = TypeVar("M", bound=BaseModel)
Messages = str | Sequence[Message]

DEFAULT_MODELS = {
    "anthropic": "claude-opus-5-6",
    "openai": "gpt-5.4-mini",
    "ollama": "qwen3",
}


def as_messages(messages: Messages) -> list[Message]:
    return [Message.user(messages)] if isinstance(messages, str) else list(messages)


# Limits that some providers reject in a schema. pydantic still enforces them on the reply.
_LIMITS = {
    "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf",
    "minLength", "maxLength", "minItems", "maxItems",
}  # fmt: skip


def strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    """JSON Schema in the form structured-output APIs need: closed, all fields required.

    Limits such as `Field(ge=1)` move into the description, where the model can read them.
    Raises TypeError for `dict[...]` fields: closed schemas cannot express open-ended keys.
    """

    def close(node: Any) -> Any:
        if isinstance(node, list):
            return [close(item) for item in node]
        if not isinstance(node, dict):
            return node
        limits = [f"{k}: {v}" for k, v in node.items() if k in _LIMITS]
        out = {}
        for key, value in node.items():
            if key in ("properties", "$defs"):  # keys here are names, not schema keywords
                out[key] = {name: close(child) for name, child in value.items()}
            elif key != "default" and key not in _LIMITS:
                out[key] = close(value)
        if limits:
            out["description"] = f"{out.get('description', '')} ({', '.join(limits)})".strip()
        if out.get("type") == "object":
            if "properties" not in out and out.get("additionalProperties", True) is not False:
                raise TypeError(
                    f"{model.__name__} has a dict field, which structured output does not "
                    "support: use a list of objects with named fields instead"
                )
            out["additionalProperties"] = False
            out["required"] = list(out.get("properties", {}))
        return out

    return close(model.model_json_schema())


class LLM:
    """Base class. Subclasses implement `complete`; everything else builds on it."""

    model: str = ""

    def complete(
        self,
        messages: Messages,
        *,
        system: str = "",
        tools: Sequence[Tool] = (),
        schema: type[BaseModel] | None = None,
        max_tokens: int = 16_000,
    ) -> LLMResponse:
        raise NotImplementedError

    def stream(
        self, messages: Messages, *, system: str = "", max_tokens: int = 16_000
    ) -> Iterator[str]:
        """Yield text as it is generated. Default: one chunk, for providers without streaming."""
        yield self.complete(messages, system=system, max_tokens=max_tokens).text

    async def acomplete(self, messages: Messages, **kwargs: Any) -> LLMResponse:
        """Async `complete`, so independent calls can run together with `asyncio.gather`."""
        return await asyncio.to_thread(self.complete, messages, **kwargs)

    def parse(self, messages: Messages, schema: type[M], **kwargs: Any) -> M:
        """Return a validated instance of `schema`, or raise `LLMError`."""
        response = self.complete(messages, schema=schema, **kwargs)
        if response.stop_reason != "end_turn":
            raise LLMError(f"no usable output: stopped with {response.stop_reason!r}")
        try:
            return schema.model_validate_json(response.text)
        except ValidationError as e:
            raise LLMError(f"output does not match {schema.__name__}: {e}") from e

    async def aparse(self, messages: Messages, schema: type[M], **kwargs: Any) -> M:
        return await asyncio.to_thread(self.parse, messages, schema, **kwargs)


class AnthropicLLM(LLM):
    """Claude through the Messages API."""

    _STOPS: dict[str, StopReason] = {
        "end_turn": "end_turn",
        "stop_sequence": "end_turn",
        "tool_use": "tool_use",
        "max_tokens": "max_tokens",
        "refusal": "refusal",
    }

    def __init__(self, model: str = "", client: Any = None):
        import anthropic

        self.model = model or DEFAULT_MODELS["anthropic"]
        self.client = client or anthropic.Anthropic()

    def _request(self, messages: Messages, system: str, max_tokens: int) -> dict[str, Any]:
        turns: list[dict[str, Any]] = []
        for m in as_messages(messages):
            if m.role == "tool":
                block = {
                    "type": "tool_result",
                    "tool_use_id": m.tool_call_id,
                    "content": m.content,
                    "is_error": m.is_error,
                }
                # Parallel results must all go back in a single user turn.
                if turns and turns[-1]["role"] == "user" and isinstance(turns[-1]["content"], list):
                    turns[-1]["content"].append(block)
                else:
                    turns.append({"role": "user", "content": [block]})
            elif m.role == "assistant" and m.native and m.native[0] == "anthropic":
                turns.append({"role": "assistant", "content": m.native[1]})
            elif m.role == "assistant" and m.tool_calls:
                text = [{"type": "text", "text": m.content}] if m.content else []
                calls = [
                    {"type": "tool_use", "id": c.id, "name": c.name, "input": c.args}
                    for c in m.tool_calls
                ]
                turns.append({"role": "assistant", "content": text + calls})
            else:
                turns.append({"role": m.role, "content": m.content})
        request: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "messages": turns,
            # Caches the longest stable prefix: repeated agent turns get much cheaper.
            "cache_control": {"type": "ephemeral"},
        }
        if system:
            request["system"] = system
        return request

    def complete(
        self, messages, *, system="", tools=(), schema=None, max_tokens=16_000
    ) -> LLMResponse:
        request = self._request(messages, system, max_tokens)
        if tools:
            request["tools"] = [
                {"name": t.name, "description": t.description, "input_schema": t.parameters}
                for t in tools
            ]
        if schema:
            request["output_config"] = {
                "format": {"type": "json_schema", "schema": strict_schema(schema)}
            }
        r = self.client.messages.create(**request)
        cached = r.usage.cache_read_input_tokens or 0
        written = r.usage.cache_creation_input_tokens or 0
        stop = self._STOPS.get(r.stop_reason or "", "other")
        return LLMResponse(
            text="".join(b.text for b in r.content if b.type == "text"),
            # Tool input is only complete and valid when the model stopped to use a tool.
            tool_calls=[
                ToolCall(b.name, dict(b.input), b.id) for b in r.content if b.type == "tool_use"
            ]
            if stop == "tool_use"
            else [],
            stop_reason=stop,
            usage=Usage(r.usage.input_tokens + cached + written, r.usage.output_tokens, cached),
            model=r.model,
            native=("anthropic", r.content),
        )

    def stream(self, messages, *, system="", max_tokens=16_000) -> Iterator[str]:
        with self.client.messages.stream(**self._request(messages, system, max_tokens)) as s:
            yield from s.text_stream


class OpenAILLM(LLM):
    """OpenAI, or any server that speaks Chat Completions (Ollama, vLLM, DeepSeek, ...)."""

    _STOPS: dict[str, StopReason] = {
        "stop": "end_turn",
        "tool_calls": "tool_use",
        "length": "max_tokens",
        "content_filter": "refusal",
    }

    def __init__(
        self, model: str = "", client: Any = None, *, base_url: str = "", api_key: str = ""
    ):
        import openai

        self.model = model or DEFAULT_MODELS["openai"]
        self.client = client or openai.OpenAI(base_url=base_url or None, api_key=api_key or None)
        # OpenAI renamed this parameter; most compatible servers still use the old name.
        self._max_tokens_key = "max_tokens" if base_url else "max_completion_tokens"

    def _request(self, messages: Messages, system: str, max_tokens: int) -> dict[str, Any]:
        turns: list[dict[str, Any]] = [{"role": "system", "content": system}] if system else []
        for m in as_messages(messages):
            if m.role == "tool":
                content = f"ERROR: {m.content}" if m.is_error else m.content
                turns.append({"role": "tool", "tool_call_id": m.tool_call_id, "content": content})
            elif m.tool_calls:
                calls = [
                    {
                        "id": c.id,
                        "type": "function",
                        "function": {"name": c.name, "arguments": json.dumps(c.args)},
                    }
                    for c in m.tool_calls
                ]
                turns.append(
                    {"role": "assistant", "content": m.content or None, "tool_calls": calls}
                )
            else:
                turns.append({"role": m.role, "content": m.content})
        return {"model": self.model, "messages": turns, self._max_tokens_key: max_tokens}

    def complete(
        self, messages, *, system="", tools=(), schema=None, max_tokens=16_000
    ) -> LLMResponse:
        request = self._request(messages, system, max_tokens)
        if tools:
            request["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.parameters,
                    },
                }
                for t in tools
            ]
        if schema:
            request["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": schema.__name__,
                    "schema": strict_schema(schema),
                    "strict": True,
                },
            }
        r = self.client.chat.completions.create(**request)
        choice = r.choices[0]
        stop = self._STOPS.get(choice.finish_reason, "other")
        if getattr(choice.message, "refusal", None):
            stop = "refusal"
        calls = []
        if stop == "tool_use":
            for c in choice.message.tool_calls or []:
                try:
                    calls.append(ToolCall(c.function.name, json.loads(c.function.arguments), c.id))
                except json.JSONDecodeError as e:
                    raise LLMError(f"tool call {c.function.name} has invalid JSON: {e}") from e
        details = getattr(r.usage, "prompt_tokens_details", None)
        return LLMResponse(
            text=choice.message.content or "",
            tool_calls=calls,
            stop_reason=stop,
            usage=Usage(
                r.usage.prompt_tokens,
                r.usage.completion_tokens,
                getattr(details, "cached_tokens", None) or 0,
            )
            if r.usage
            else Usage(),
            model=r.model,
        )

    def stream(self, messages, *, system="", max_tokens=16_000) -> Iterator[str]:
        request = self._request(messages, system, max_tokens)
        for chunk in self.client.chat.completions.create(**request, stream=True):
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content


Scripted = str | BaseModel | ToolCall | list[ToolCall] | LLMResponse | Exception
Script = Scripted | Callable[[list[Message]], Scripted]


def call(name: str, /, **args: Any) -> ToolCall:
    """Shorthand for scripting a tool call: `call("add", a=1, b=2)`."""
    return ToolCall(name, args)


class FakeLLM(LLM):
    """A model that replays a script. Makes agent code testable: fast, free, deterministic.

    Pass a list with one entry per expected call, or a function of the messages that
    decides what to say every time. An entry can be:

    - a string (a text reply) or a pydantic object (a structured reply)
    - a ToolCall or list of ToolCalls (see `call`)
    - an LLMResponse, for full control
    - an Exception, which is raised (use it to test retries)
    - a function of the messages that returns any of the above

    Every request is recorded in `requests` so tests can assert what the model was sent.
    """

    model = "fake"

    def __init__(self, script: Iterable[Script] | Callable[[list[Message]], Scripted]):
        self._script = itertools.repeat(script) if callable(script) else iter(script)
        self._ids = itertools.count(1)
        self.requests: list[dict[str, Any]] = []

    def complete(
        self, messages, *, system="", tools=(), schema=None, max_tokens=16_000
    ) -> LLMResponse:
        history = as_messages(messages)
        self.requests.append(
            {"messages": history, "system": system, "tools": list(tools), "schema": schema}
        )
        try:
            item = next(self._script)
        except StopIteration:
            raise LLMError(f"FakeLLM script ran out at call {len(self.requests)}") from None
        if callable(item):
            item = item(history)
        if isinstance(item, Exception):
            raise item
        if isinstance(item, LLMResponse):
            response = item
        elif isinstance(item, ToolCall):
            response = LLMResponse(tool_calls=[item], stop_reason="tool_use")
        elif isinstance(item, list):
            response = LLMResponse(tool_calls=item, stop_reason="tool_use")
        elif isinstance(item, BaseModel):
            response = LLMResponse(text=item.model_dump_json())
        else:
            response = LLMResponse(text=item)
        for c in response.tool_calls:
            c.id = c.id or f"call_{next(self._ids)}"
        response.model = response.model or self.model
        if response.usage == Usage():
            # About four characters per token: rough, but it moves the way real usage does.
            sent = system + "".join(m.content for m in history)
            said = response.text + "".join(json.dumps(c.args) for c in response.tool_calls)
            response.usage = Usage(len(sent) // 4 + 1, len(said) // 4 + 1)
        return response

    def stream(self, messages, *, system="", max_tokens=16_000) -> Iterator[str]:
        text = self.complete(messages, system=system, max_tokens=max_tokens).text
        for i, word in enumerate(text.split(" ")):
            yield word if i == 0 else f" {word}"


def get_llm(
    model: str = "", *, fallback: Iterable[Script] | Callable[..., Scripted] | None = None
) -> LLM:
    """The provider configured in the environment or `.env`.

    With no provider configured, returns `FakeLLM(fallback)` so demos run offline.
    """
    from dotenv import find_dotenv, load_dotenv

    load_dotenv(find_dotenv(usecwd=True))
    provider = os.getenv("LLM_PROVIDER", "").lower()
    if not provider:
        provider = next(
            (p for p in ("anthropic", "openai") if os.getenv(f"{p.upper()}_API_KEY")), ""
        )
    model = model or os.getenv("LLM_MODEL", "")
    if provider == "anthropic":
        return AnthropicLLM(model)
    if provider == "openai":
        return OpenAILLM(model)
    if provider == "ollama":
        return OpenAILLM(
            model or DEFAULT_MODELS["ollama"],
            base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
            api_key="ollama",
        )
    if provider:
        raise ValueError(f"unknown LLM_PROVIDER {provider!r}: use anthropic, openai or ollama")
    if fallback is None:
        raise RuntimeError("No model configured. Copy .env.example to .env and add a key.")
    print("[offline] no model configured, replaying a scripted one\n")
    return FakeLLM(fallback)
