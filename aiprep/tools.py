"""Turn typed Python functions into tools a model can call."""

from __future__ import annotations

import inspect
import json
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import Any, get_type_hints

from pydantic import BaseModel, ConfigDict, ValidationError, create_model

from aiprep.types import Message, ToolCall


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    fn: Callable[..., Any]
    args_model: type[BaseModel] | None = None

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return self.fn(*args, **kwargs)

    def run(self, args: dict[str, Any]) -> str:
        """Validate the model's arguments, run the function, return text for the model."""
        if self.args_model:
            parsed = self.args_model.model_validate(args)
            args = {k: getattr(parsed, k) for k in type(parsed).model_fields}
        result = self.fn(**args)
        if isinstance(result, str):
            return result
        if isinstance(result, BaseModel):
            return result.model_dump_json()
        return json.dumps(result, default=str)


def tool(fn: Callable[..., Any]) -> Tool:
    """Decorator. The signature becomes the schema and the docstring the description.

    Use `Annotated[str, Field(description="...")]` to describe a parameter.
    """
    if not fn.__doc__:
        raise ValueError(f"tool {fn.__name__!r} needs a docstring: the model reads it")
    hints = get_type_hints(fn, include_extras=True)
    fields: dict[str, Any] = {
        name: (hints.get(name, Any), ... if p.default is inspect.Parameter.empty else p.default)
        for name, p in inspect.signature(fn).parameters.items()
    }
    args_model = create_model(
        f"{fn.__name__}_args", __config__=ConfigDict(extra="forbid"), **fields
    )
    return Tool(
        fn.__name__, inspect.cleandoc(fn.__doc__), args_model.model_json_schema(), fn, args_model
    )


class ToolRegistry:
    """Looks tools up by name and turns every failure into a result the model can read."""

    def __init__(self, tools: Iterable[Tool] = ()):
        self._tools: dict[str, Tool] = {}
        for t in tools:
            if t.name in self._tools:
                raise ValueError(f"duplicate tool name {t.name!r}")
            self._tools[t.name] = t

    def __iter__(self) -> Iterator[Tool]:
        return iter(self._tools.values())

    def __len__(self) -> int:
        return len(self._tools)

    def execute(self, tool_call: ToolCall) -> Message:
        found = self._tools.get(tool_call.name)
        if not found:
            names = ", ".join(self._tools) or "none"
            return Message.tool_result(
                tool_call, f"Unknown tool {tool_call.name!r}. Available: {names}", True
            )
        try:
            return Message.tool_result(tool_call, found.run(tool_call.args))
        except ValidationError as e:
            problems = "; ".join(
                f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors(include_url=False)
            )
            return Message.tool_result(tool_call, f"Invalid arguments: {problems}", True)
        except Exception as e:  # noqa: BLE001 - the model must see the failure to recover
            return Message.tool_result(tool_call, f"{type(e).__name__}: {e}", True)
