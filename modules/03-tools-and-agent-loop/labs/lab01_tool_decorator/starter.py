"""Lab 01: turn Python functions into tools, using only the standard library."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from aiprep.types import Message, ToolCall

SCALARS = {str: "string", int: "integer", float: "number", bool: "boolean"}


@dataclass
class Tool:
    """A function plus everything the model needs to know to call it."""

    name: str
    description: str
    parameters: dict[str, Any]
    fn: Callable[..., Any]

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        """Still usable as a normal function from your own code and tests."""
        return self.fn(*args, **kwargs)


def type_to_schema(tp: Any) -> dict[str, Any]:
    """Translate one Python type into JSON Schema. Raise TypeError if it is not supported.

    str, int, float, bool     {"type": ...} (see SCALARS)
    None (type(None))         {"type": "null"}
    list[T]                   {"type": "array", "items": <schema of T>}
    Literal["a", "b"]         {"type": "string", "enum": ["a", "b"]}
    A | B, Optional[A]        {"anyOf": [<schema of A>, <schema of B>]}
    Annotated[T, "note"]      <schema of T> plus {"description": "note"}
    """
    raise NotImplementedError("Step 1: map types to JSON Schema")


def function_schema(fn: Callable[..., Any]) -> dict[str, Any]:
    """The JSON Schema object describing a function's parameters.

    Keys: type, properties, required, additionalProperties (always False). A parameter with a
    default is not required, and its property carries that default. Raise TypeError when a
    parameter has no type hint.
    """
    raise NotImplementedError("Step 2: describe a whole signature")


def tool(fn: Callable[..., Any]) -> Tool:
    """Decorator that turns a typed, documented function into a Tool.

    Raise ValueError when the function has no docstring.
    """
    raise NotImplementedError("Step 3: write the decorator")


def matches(schema: dict[str, Any], value: Any) -> bool:
    """Whether a JSON value fits a schema produced by `type_to_schema`."""
    raise NotImplementedError("Step 4: check one value")


def validate_args(schema: dict[str, Any], args: dict[str, Any]) -> list[str]:
    """Every problem with the model's arguments, in words the model can act on.

    Report missing arguments, unknown arguments and values of the wrong type. Each message
    names the argument. An empty list means the arguments are valid.
    """
    raise NotImplementedError("Step 4: check all arguments")


def execute(tools: Sequence[Tool], call: ToolCall) -> Message:
    """Run one tool call. Never raises: every failure becomes an error result.

    Returns `Message.tool_result(call, text, is_error)`. Strings go back as they are; anything
    else is encoded as JSON.
    """
    raise NotImplementedError("Step 5: run a call safely")
