# Lab 01: the tool decorator

Every agent framework has something like this:

```python
@tool
def search(query: str, limit: int = 5) -> list:
    """Search the help centre."""
```

One line turns an ordinary function into something a model can call. In this lab you write it, using
only the standard library. By the end you will know where a tool's schema comes from, why the docstring
matters, and what happens when the model sends nonsense.

**Time:** 2 hours. **Read first:** [lesson 2](../../lessons/02-tool-calling-on-the-wire.md).

**Edit:** `starter.py`. **Test:**

```bash
uv run pytest modules/03-tools-and-agent-loop/labs/lab01_tool_decorator
uv run pytest modules/03-tools-and-agent-loop/labs/lab01_tool_decorator -k step1
```

All tests fail at first. Work through the steps in order. Some later tests use the decorator from step 3.

## Step 1: map types to JSON Schema

Write `type_to_schema`. The model never sees Python types, so `list[int]` has to become
`{"type": "array", "items": {"type": "integer"}}`. The docstring lists every case.

Two functions from `typing` take a type apart:

```python
from typing import Literal, get_args, get_origin

print(get_origin(list[int]), get_args(list[int]))
print(get_origin(Literal["a", "b"]), get_args(Literal["a", "b"]))
```

```text
<class 'list'> (<class 'int'>,)
typing.Literal ('a', 'b')
```

Things to notice:

- The function is recursive: `list[list[str]]` is a list of whatever `list[str]` is.
- `int | None` and `Optional[int]` can have different origins depending on your Python version:
  `types.UnionType` and `typing.Union`. Handle both.
- Raise `TypeError` for anything you cannot describe. Failing when the tool is *defined* is far better
  than sending the model a vague schema.

**It works when** `-k step1` passes.

## Step 2: describe a whole signature

Write `function_schema`. Use `inspect.signature(fn).parameters` for names and defaults, and
`get_type_hints(fn, include_extras=True)` for types. Without `include_extras`, Python strips the
`Annotated` descriptions. Reading `fn.__annotations__` directly is a trap: in files that use
`from __future__ import annotations`, it holds strings.

A parameter without a default is required. A parameter with one gets a `"default"` entry, so that the
model knows what happens if it leaves the argument out. Set `additionalProperties` to `False`, to say
that made-up arguments are not allowed.

**It works when** `-k step2` passes.

## Step 3: the decorator

Write `tool`. It takes a function and returns a `Tool`. Use `inspect.cleandoc` on the docstring to
remove the indentation. Refuse functions with no docstring: the model would have only the name to go on.

**It works when** `-k step3` passes. Try it on a function of your own and print `.parameters`.

## Step 4: validate what the model sends

The schema is a request, and the model may not follow it. Write:

- `matches(schema, value)`, which checks one value against one schema.
- `validate_args(schema, args)`, which returns *all* problems as readable sentences. If you report only
  the first, the model needs one more step for each remaining mistake.

Watch out for `True`. In Python, `isinstance(True, int)` is true. In JSON, `true` is not a number. And a
whole number such as `3` is a perfectly good `float`.

**It works when** `-k step4` passes.

## Step 5: run a call safely

Write `execute`. It must return a result for *every* call and never raise, because the API requires one
result per call and the model can often recover from an error it can read. Handle, in this order: an
unknown tool (list the real ones), invalid arguments (do not run the function), an exception in the
function, success.

Return strings unchanged. Passing them through `json.dumps` would wrap them in quotes and escape every
newline. Encode everything else as JSON, with `default=str` so that dates do not crash it.

**It works when** all tests pass.

## See it run

```bash
uv run python modules/03-tools-and-agent-loop/labs/lab01_tool_decorator/solution.py
```

The end of the output shows three calls: a good one, one with two bad arguments, and an unknown tool.

```text
ok    90.00 EUR
ERROR Invalid arguments: 'amount' is '100', expected {"type": "number"}; 'to' is 'YEN', expected {"type": "string", "enum": ["EUR", "GBP"]}
ERROR Unknown tool 'exchange'. Available: convert
```

Now read [`aiprep/tools.py`](../../../../aiprep/tools.py). It does the same job, but lets Pydantic
generate the schema and validate. Which cases does Pydantic handle that yours does not?

## Stretch goals

1. **Nested objects.** Support `TypedDict` or dataclass parameters, for example a list of line items.
2. **Coercion.** Models sometimes send `"3"` for `3`. Accept it when the conversion is exact. Then argue
   the other side: when does being lenient hide a real mistake?
3. **Async tools.** Let `@tool` accept `async def` functions, and write `aexecute`.
4. **Strict mode.** Add a method that converts your schema to OpenAI's strict form, where every property
   is required and optional ones also accept null.
