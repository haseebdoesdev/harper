import json
from typing import Annotated, Literal, Optional

import pytest

from aiprep.types import ToolCall


def make_search(lab):
    @lab.tool
    def search(
        query: Annotated[str, "Words to look for"],
        sort: Literal["newest", "best"] = "best",
        limit: int = 5,
        tags: list[str] | None = None,
    ) -> dict:
        """Search the help centre.

        Use this before answering any product question.
        """
        return {"query": query, "sort": sort, "limit": limit, "tags": tags}

    return search


@pytest.mark.parametrize(
    ("tp", "schema"),
    [
        (str, {"type": "string"}),
        (int, {"type": "integer"}),
        (float, {"type": "number"}),
        (bool, {"type": "boolean"}),
        (list[int], {"type": "array", "items": {"type": "integer"}}),
        (
            list[list[str]],
            {"type": "array", "items": {"type": "array", "items": {"type": "string"}}},
        ),
        (Literal["a", "b"], {"type": "string", "enum": ["a", "b"]}),
        (Literal[1, 2], {"type": "integer", "enum": [1, 2]}),
        (int | None, {"anyOf": [{"type": "integer"}, {"type": "null"}]}),
        (Optional[str], {"anyOf": [{"type": "string"}, {"type": "null"}]}),  # noqa: UP045
        (Annotated[int, "Page number"], {"type": "integer", "description": "Page number"}),
    ],
)
def test_step1_types(lab, tp, schema):
    assert lab.type_to_schema(tp) == schema


def test_step1_rejects_types_it_cannot_describe(lab):
    with pytest.raises(TypeError):
        lab.type_to_schema(object)


def test_step2_signature(lab):
    search = make_search(lab)
    schema = lab.function_schema(search.fn)
    assert schema["type"] == "object"
    assert schema["required"] == ["query"]
    assert schema["additionalProperties"] is False
    assert schema["properties"]["query"]["description"] == "Words to look for"
    assert schema["properties"]["limit"] == {"type": "integer", "default": 5}
    json.dumps(schema)  # it has to survive the trip to the API


def test_step2_missing_hint_is_an_error(lab):
    def f(x):
        """Doc."""

    with pytest.raises(TypeError, match="x"):
        lab.function_schema(f)


def test_step3_decorator(lab):
    search = make_search(lab)
    assert search.name == "search"
    assert search.description == (
        "Search the help centre.\n\nUse this before answering any product question."
    ), "clean up the docstring's indentation: every space costs tokens"
    assert search("x")["limit"] == 5, "a tool should still be callable as a function"


def test_step3_requires_docstring(lab):
    def undocumented(x: int) -> int:
        return x

    with pytest.raises(ValueError, match="undocumented"):
        lab.tool(undocumented)


@pytest.mark.parametrize(
    ("tp", "value", "ok"),
    [
        (str, "a", True),
        (str, 1, False),
        (int, 3, True),
        (int, "3", False),
        (int, True, False),  # bool is an int in Python, but not in JSON
        (float, 3, True),
        (float, True, False),
        (bool, True, True),
        (bool, 1, False),
        (list[int], [1, 2], True),
        (list[int], [1, "2"], False),
        (Literal["a"], "b", False),
        (int | None, None, True),
        (int | None, "x", False),
    ],
)
def test_step4_matches(lab, tp, value, ok):
    assert lab.matches(lab.type_to_schema(tp), value) is ok


def test_step4_reports_every_problem(lab):
    search = make_search(lab)
    problems = lab.validate_args(search.parameters, {"limit": "ten", "colour": "red"})
    assert len(problems) == 3
    for name in ("query", "limit", "colour"):
        assert any(name in p for p in problems)
    assert lab.validate_args(search.parameters, {"query": "x", "tags": None}) == []


def test_step5_success(lab):
    search = make_search(lab)
    result = lab.execute([search], ToolCall("search", {"query": "refund"}, "id_7"))
    assert (result.role, result.tool_call_id, result.is_error) == ("tool", "id_7", False)
    assert json.loads(result.content)["query"] == "refund"


def test_step5_strings_are_not_double_encoded(lab):
    @lab.tool
    def hello() -> str:
        """Say hello."""
        return "hello"

    assert lab.execute([hello], ToolCall("hello", {}, "1")).content == "hello"


def test_step5_failures_become_results(lab):
    search = make_search(lab)
    ran = []

    @lab.tool
    def pay(amount: int) -> str:
        """Pay someone."""
        ran.append(amount)
        raise ConnectionError("bank is down")

    unknown = lab.execute([search, pay], ToolCall("find", {}, "1"))
    assert unknown.is_error and "search" in unknown.content and "pay" in unknown.content

    invalid = lab.execute([pay], ToolCall("pay", {"amount": "all of it"}, "2"))
    assert invalid.is_error and "amount" in invalid.content
    assert ran == [], "a tool must not run with invalid arguments"

    raised = lab.execute([pay], ToolCall("pay", {"amount": 5}, "3"))
    assert raised.is_error and "bank is down" in raised.content
    assert raised.tool_call_id == "3"
