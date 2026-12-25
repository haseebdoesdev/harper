"""Lab 01 solution: turn Python functions into tools, using only the standard library."""

from __future__ import annotations

import inspect
import json
import types
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Annotated, Any, Literal, Union, get_args, get_origin, get_type_hints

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
    """Translate one Python type into JSON Schema. Raise TypeError if it is not supported."""
    if tp in SCALARS:
        return {"type": SCALARS[tp]}
    if tp is type(None):
        return {"type": "null"}
    origin, args = get_origin(tp), get_args(tp)
    if origin is Annotated:
        note = next((a for a in args[1:] if isinstance(a, str)), None)
        return type_to_schema(args[0]) | ({"description": note} if note else {})
    if origin is Literal:
        kinds = {type(a) for a in args}
        if len(kinds) != 1:
            raise TypeError(f"Literal values must share one type: {tp}")
        return type_to_schema(kinds.pop()) | {"enum": list(args)}
    if origin is list:
        return {"type": "array", "items": type_to_schema(args[0])}
    if origin in (Union, types.UnionType):
        return {"anyOf": [type_to_schema(a) for a in args]}
    raise TypeError(
        f"no JSON Schema for {tp!r}: use str, int, float, bool, list, Literal or a union"
    )


def function_schema(fn: Callable[..., Any]) -> dict[str, Any]:
    """The JSON Schema object describing a function's parameters."""
    hints = get_type_hints(fn, include_extras=True)
    properties: dict[str, Any] = {}
    required: list[str] = []
    for name, parameter in inspect.signature(fn).parameters.items():
        if name not in hints:
            raise TypeError(f"{fn.__name__}: parameter {name!r} needs a type hint")
        properties[name] = type_to_schema(hints[name])
        if parameter.default is inspect.Parameter.empty:
            required.append(name)
        else:
            properties[name]["default"] = parameter.default
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }


def tool(fn: Callable[..., Any]) -> Tool:
    """Decorator that turns a typed, documented function into a Tool."""
    if not fn.__doc__:
        raise ValueError(f"tool {fn.__name__!r} needs a docstring: the model reads it")
    return Tool(fn.__name__, inspect.cleandoc(fn.__doc__), function_schema(fn), fn)


def matches(schema: dict[str, Any], value: Any) -> bool:
    """Whether a JSON value fits a schema produced by `type_to_schema`."""
    if "anyOf" in schema:
        return any(matches(option, value) for option in schema["anyOf"])
    if "enum" in schema and value not in schema["enum"]:
        return False
    kind = schema["type"]
    if kind == "array":
        return isinstance(value, list) and all(matches(schema["items"], v) for v in value)
    # bool is a subclass of int in Python, but JSON true is not a number.
    if isinstance(value, bool):
        return kind == "boolean"
    if kind == "number":
        return isinstance(value, int | float)
    expected = {"string": str, "integer": int, "null": type(None)}
    return kind in expected and isinstance(value, expected[kind])


def validate_args(schema: dict[str, Any], args: dict[str, Any]) -> list[str]:
    """Every problem with the model's arguments, in words the model can act on."""
    properties = schema["properties"]
    problems = [f"missing required argument {n!r}" for n in schema["required"] if n not in args]
    for name, value in args.items():
        if name not in properties:
            problems.append(f"unknown argument {name!r}, expected one of {list(properties)}")
        elif not matches(properties[name], value):
            expected = {
                k: v for k, v in properties[name].items() if k not in ("description", "default")
            }
            problems.append(f"{name!r} is {value!r}, expected {json.dumps(expected)}")
    return problems


def execute(tools: Sequence[Tool], call: ToolCall) -> Message:
    """Run one tool call. Never raises: every failure becomes an error result."""
    by_name = {t.name: t for t in tools}
    if call.name not in by_name:
        return Message.tool_result(
            call, f"Unknown tool {call.name!r}. Available: {', '.join(by_name) or 'none'}", True
        )
    found = by_name[call.name]
    if problems := validate_args(found.parameters, call.args):
        return Message.tool_result(call, "Invalid arguments: " + "; ".join(problems), True)
    try:
        result = found.fn(**call.args)
        text = result if isinstance(result, str) else json.dumps(result, default=str)
    except Exception as e:  # noqa: BLE001 - the model must see the failure to recover
        return Message.tool_result(call, f"{type(e).__name__}: {e}", True)
    return Message.tool_result(call, text)


def main() -> None:
    @tool
    def convert(
        amount: Annotated[float, "Amount in the source currency"],
        to: Annotated[Literal["EUR", "GBP"], "Target currency"],
        decimals: int = 2,
    ) -> str:
        """Convert US dollars to another currency at a fixed demo rate."""
        return f"{amount * {'EUR': 0.9, 'GBP': 0.8}[to]:.{decimals}f} {to}"

    print(json.dumps(convert.parameters, indent=2))
    for call in (
        ToolCall("convert", {"amount": 100, "to": "EUR"}, "1"),
        ToolCall("convert", {"amount": "100", "to": "YEN"}, "2"),
        ToolCall("exchange", {}, "3"),
    ):
        result = execute([convert], call)
        print(f"{'ERROR' if result.is_error else 'ok':5} {result.content}")


if __name__ == "__main__":
    main()
