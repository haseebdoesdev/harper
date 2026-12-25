"""A fake model for the OpenAI Agents SDK: `FakeLLM`, but speaking the SDK's `Model` interface."""

import itertools
import json
from collections.abc import Iterable
from typing import Any

from agents import Model, ModelResponse, Usage
from openai.types.responses import (
    ResponseFunctionToolCall,
    ResponseOutputMessage,
    ResponseOutputText,
)
from pydantic import BaseModel

Turn = str | BaseModel | tuple[str, dict[str, Any]]


class ScriptedModel(Model):
    """Replays turns: a string, a pydantic object, or `("tool_name", {"arg": 1})`."""

    def __init__(self, script: Iterable[Turn]):
        self._script = iter(script)
        self._ids = itertools.count(1)
        self.requests: list[dict[str, Any]] = []

    async def get_response(
        self, system_instructions, input, model_settings, tools, output_schema, handoffs,
        tracing, *, previous_response_id, conversation_id, prompt,
    ) -> ModelResponse:  # fmt: skip
        self.requests.append(
            {
                "system": system_instructions,
                # The SDK reuses this list between turns, so keep a copy.
                "input": input if isinstance(input, str) else list(input),
                "tools": [t.name for t in tools] + [h.tool_name for h in handoffs],
            }
        )
        turn = next(self._script, None)
        if turn is None:
            raise RuntimeError(f"script ran out at call {len(self.requests)}")
        n = next(self._ids)
        if isinstance(turn, tuple):
            name, args = turn
            item: Any = ResponseFunctionToolCall(
                type="function_call", call_id=f"call_{n}", name=name, arguments=json.dumps(args)
            )
        else:
            text = turn.model_dump_json() if isinstance(turn, BaseModel) else turn
            item = ResponseOutputMessage(
                id=f"msg_{n}",
                type="message",
                role="assistant",
                status="completed",
                content=[ResponseOutputText(type="output_text", text=text, annotations=[])],
            )
        return ModelResponse(output=[item], usage=Usage(requests=1), response_id=None)

    def stream_response(self, *args, **kwargs):
        raise NotImplementedError("this fake does not stream")
