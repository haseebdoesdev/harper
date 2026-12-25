import json
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace as NS

import pytest
from pydantic import BaseModel, Field

from aiprep import (
    Agent,
    AnthropicLLM,
    FakeLLM,
    LLMError,
    LLMResponse,
    Message,
    OpenAILLM,
    StepLimitExceeded,
    ToolCall,
    ToolRegistry,
    Tracer,
    Usage,
    VectorStore,
    call,
    get_llm,
    tool,
)
from aiprep.cost import cost_usd
from aiprep.llm import strict_schema


@tool
def add(a: int, b: int = 1) -> int:
    """Add two numbers."""
    return a + b


class City(BaseModel):
    name: str
    country: str | None = None


def test_agent_runs_tools_and_feeds_results_back():
    llm = FakeLLM([[call("add", a=2, b=3), call("add", a="x")], "5"])
    agent = Agent(llm, tools=[add])
    result = agent.run("2+3?")
    ok, bad = result.messages[2:4]
    assert (result.text, result.steps) == ("5", 2)
    assert (ok.content, ok.is_error, ok.tool_call_id) == ("5", False, "call_1")
    assert bad.is_error and "a:" in bad.content
    assert [s.name for s in agent.tracer.spans] == ["agent", "llm", "tool", "tool", "llm"]
    assert {s.parent_id for s in agent.tracer.spans[1:]} == {1}


def test_agent_limits_denials_and_early_stops():
    looping = Agent(FakeLLM(lambda _: call("add", a=1)), tools=[add], max_steps=3)
    with pytest.raises(StepLimitExceeded):
        looping.run("loop")
    assert "StepLimitExceeded" in looping.tracer.spans[0].error
    denied = Agent(FakeLLM([call("add", a=1), "ok"]), tools=[add], approve=lambda c: "no math")
    assert denied.run("x").messages[2].content == "Denied: no math"
    with pytest.raises(LLMError, match="max_tokens"):
        Agent(FakeLLM([LLMResponse("cut", stop_reason="max_tokens")])).run("x")


def test_registry_reports_unknown_tool_and_exceptions():
    @tool
    def boom() -> str:
        """Fail."""
        raise RuntimeError("disk full")

    registry = ToolRegistry([add, boom])
    assert "Available: add, boom" in registry.execute(ToolCall("nope", {})).content
    assert registry.execute(ToolCall("boom", {})).content == "RuntimeError: disk full"


def test_call_allows_an_argument_called_name():
    assert call("greet", name="Ada") == ToolCall("greet", {"name": "Ada"})


def test_parse_validates():
    assert FakeLLM([City(name="Oslo")]).parse("x", City).name == "Oslo"
    with pytest.raises(LLMError):
        FakeLLM(["not json"]).parse("x", City)
    with pytest.raises(LLMError, match="ran out"):
        FakeLLM([]).complete("x")


def test_strict_schema_moves_limits_and_rejects_dicts():
    class Rated(BaseModel):
        stars: int = Field(ge=1, le=5, description="Rating")
        default: str = "x"  # a field whose name is also a schema keyword

    class Empty(BaseModel):
        pass

    class Open(BaseModel):
        scores: dict[str, float]

    schema = strict_schema(Rated)
    assert schema["required"] == ["stars", "default"]
    assert "minimum" not in schema["properties"]["stars"]
    assert schema["properties"]["stars"]["description"] == "Rating (maximum: 5, minimum: 1)"
    assert strict_schema(Empty)["additionalProperties"] is False
    with pytest.raises(TypeError, match="dict field"):
        strict_schema(Open)


def test_anthropic_request_and_response_mapping():
    sent = {}
    blocks = [
        NS(type="thinking", thinking="", signature="sig"),
        NS(type="tool_use", name="add", input={"a": 1}, id="t1"),
        NS(type="tool_use", name="add", input={"a": 2}, id="t2"),
    ]
    usage = NS(
        input_tokens=10, output_tokens=5, cache_read_input_tokens=90, cache_creation_input_tokens=0
    )

    def create(**kwargs):
        sent.update(kwargs)
        return NS(content=blocks, usage=usage, stop_reason="tool_use", model="m")

    llm = AnthropicLLM("m", NS(messages=NS(create=create)))
    r = llm.complete("hi", system="s", tools=[add], schema=City)
    assert r.usage == Usage(100, 5, 90) and [c.id for c in r.tool_calls] == ["t1", "t2"]
    assert sent["tools"][0]["input_schema"]["required"] == ["a"]
    schema = sent["output_config"]["format"]["schema"]
    assert schema["additionalProperties"] is False and schema["required"] == ["name", "country"]

    results = [Message.tool_result(c, "1") for c in r.tool_calls]
    llm.complete([Message.user("hi"), r.to_message(), *results])
    assert sent["messages"][1]["content"] is blocks  # reasoning blocks go back untouched
    assert len(sent["messages"]) == 3 and len(sent["messages"][2]["content"]) == 2


def test_openai_request_and_response_mapping():
    sent = {}
    tc = NS(id="c1", function=NS(name="add", arguments='{"a": 1}'))

    def create(**kwargs):
        sent.update(kwargs)
        message = NS(content=None, tool_calls=[tc], refusal=None)
        usage = NS(prompt_tokens=7, completion_tokens=3, prompt_tokens_details=NS(cached_tokens=2))
        return NS(choices=[NS(message=message, finish_reason="tool_calls")], usage=usage, model="m")

    llm = OpenAILLM("m", NS(chat=NS(completions=NS(create=create))))
    r = llm.complete("hi", system="s", tools=[add], schema=City)
    assert r.tool_calls == [ToolCall("add", {"a": 1}, "c1")] and r.usage == Usage(7, 3, 2)
    llm.complete(
        [Message.user("hi"), r.to_message(), Message.tool_result(r.tool_calls[0], "x", True)]
    )
    assert json.loads(sent["messages"][1]["tool_calls"][0]["function"]["arguments"]) == {"a": 1}
    assert sent["messages"][2]["content"] == "ERROR: x"


def test_vector_store_ranks_and_filters():
    store = VectorStore()
    assert store.search("x") == []
    store.add(["refund policy", "shipping times"], [{"t": 1}, {"t": 2}])
    assert store.search("refunds", k=1)[0].text == "refund policy"
    assert store.search("refunds", where=lambda m: m["t"] == 2)[0].text == "shipping times"


def test_cost_stream_and_get_llm():
    assert cost_usd("claude-opus-5-6", Usage(1_000_000, 1_000_000, 500_000)) == pytest.approx(22.1)
    assert "".join(FakeLLM(["a b  c"]).stream("x")) == "a b  c"
    assert get_llm(fallback=["hi"]).complete("x").text == "hi"
    with pytest.raises(RuntimeError):
        get_llm()


def test_tracer_ids_are_unique_across_threads_and_tracers_do_not_mix():
    shared, other = Tracer(), Tracer()

    def work(_):
        for _ in range(500):
            with shared.span("x"):
                pass

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(work, range(8)))
    assert sorted(s.id for s in shared.spans) == list(range(1, 4001))

    with shared.span("outer"), other.span("inner") as inner:
        assert inner.parent_id is None
