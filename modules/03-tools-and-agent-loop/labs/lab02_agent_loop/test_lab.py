import threading

import pytest

from aiprep import FakeLLM, LLMResponse, Message, ToolCall, ToolRegistry, Usage, call, tool


@tool
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b


@tool
def dump() -> str:
    """Return far too much text."""
    return "x" * 50_000


def results(run):
    return [m for m in run.messages if m.role == "tool"]


def test_step1_answers_without_tools(lab):
    run = lab.run_agent(FakeLLM(["Paris"]), "Capital of France?")
    assert (run.text, run.stopped, run.steps) == ("Paris", "done", 1)
    assert [m.role for m in run.messages] == ["user", "assistant"]


def test_step1_feeds_results_back_until_done(lab):
    llm = FakeLLM([call("add", a=2, b=3), call("add", a=5, b=4), "9"])
    run = lab.run_agent(llm, "2+3+4?", [add], system="Be brief.")
    assert (run.text, run.steps) == ("9", 3)
    assert [m.role for m in run.messages] == [
        "user", "assistant", "tool", "assistant", "tool", "assistant",
    ]  # fmt: skip
    assert [m.content for m in results(run)] == ["5", "9"]
    assert results(run)[0].tool_call_id == run.messages[1].tool_calls[0].id
    assert all(r["system"] == "Be brief." and r["tools"] for r in llm.requests), (
        "the API is stateless: send system prompt and tools on every call"
    )


def test_step1_keeps_the_providers_native_content(lab):
    native = ("anthropic", ["signed reasoning"])
    first = LLMResponse(
        tool_calls=[ToolCall("add", {"a": 1, "b": 1}, "t1")], stop_reason="tool_use", native=native
    )
    run = lab.run_agent(FakeLLM([first, "2"]), "1+1?", [add])
    assert run.messages[1].native == native, "append response.to_message(), do not rebuild it"


def test_step2_truncate(lab):
    assert lab.truncate("short", 10) == "short"
    text = "A" * 500 + "B" * 500
    cut = lab.truncate(text, 100)
    assert cut.startswith("A" * 50) and cut.endswith("B" * 50)
    assert "900" in cut, "say how many characters were removed"
    assert len(cut) < 200


def test_step3_parallel_in_order(lab):
    barrier = threading.Barrier(2, timeout=2)
    second_done = threading.Event()

    @tool
    def wait(n: int) -> int:
        """Finish only if both calls run at once, second call first."""
        barrier.wait()
        if n == 1:
            assert second_done.wait(2)
        else:
            second_done.set()
        return n

    calls = [ToolCall("wait", {"n": 1}, "a"), ToolCall("wait", {"n": 2}, "b")]
    out = lab.execute_all(ToolRegistry([wait]), calls)
    assert [(m.tool_call_id, m.content) for m in out] == [("a", "1"), ("b", "2")]
    assert lab.execute_all(ToolRegistry([]), []) == []


def test_step3_large_results_are_cut_before_the_model_sees_them(lab):
    llm = FakeLLM([call("dump"), "done"])
    lab.run_agent(llm, "dump it", [dump])
    assert len(llm.requests[1]["messages"][-1].content) < 5_000


def test_step4_repeat_guard(lab):
    guard = lab.RepeatGuard(limit=2)
    assert guard.check(ToolCall("f", {"a": 1, "b": 2})) is None
    assert guard.check(ToolCall("f", {"b": 2, "a": 1})) is None
    assert "f" in guard.check(ToolCall("f", {"a": 1, "b": 2}))
    assert guard.check(ToolCall("f", {"a": 9, "b": 2})) is None
    assert guard.check(ToolCall("g", {"a": 1, "b": 2})) is None


def test_step4_repeats_are_refused_but_still_answered(lab):
    ran = []

    @tool
    def poll() -> str:
        """Check a job."""
        ran.append(1)
        return "pending"

    script = [call("poll"), call("poll"), [call("poll"), call("add", a=1, b=1)], "gave up"]
    run = lab.run_agent(FakeLLM(script), "wait", [poll, add])
    assert len(ran) == 2
    refused, allowed = results(run)[-2:]
    assert refused.is_error and not allowed.is_error and allowed.content == "2"
    asked = [c.id for m in run.messages for c in m.tool_calls]
    assert [m.tool_call_id for m in results(run)] == asked, "every call needs one result, in order"


def test_step5_max_steps(lab):
    llm = FakeLLM(lambda ms: call("add", a=len(ms), b=1))
    run = lab.run_agent(llm, "loop", [add], max_steps=4)
    assert (run.stopped, run.steps, len(llm.requests)) == ("max_steps", 4, 4)
    assert run.messages[-1].role == "tool", "leave a valid transcript that can be resumed"


def test_step5_token_budget(lab):
    def expensive(ms):
        return LLMResponse(
            tool_calls=[ToolCall("add", {"a": len(ms), "b": 1})],
            stop_reason="tool_use",
            usage=Usage(900, 100),
        )

    run = lab.run_agent(FakeLLM(expensive), "loop", [add], max_tokens_total=2_500)
    assert (run.stopped, run.steps) == ("token_budget", 3)
    assert run.usage == Usage(2_700, 300)


@pytest.mark.parametrize("reason", ["max_tokens", "refusal", "other"])
def test_step5_early_stop_is_not_success(lab, reason):
    cut = LLMResponse("The answer is", stop_reason=reason)
    run = lab.run_agent(FakeLLM([cut]), "x", [add])
    assert run.stopped == "model_stopped"


def test_step5_events(lab):
    events = []
    llm = FakeLLM([[call("add", a=1, b=2), call("nope")], "3"])
    lab.run_agent(llm, "x", [add], on_event=lambda kind, detail: events.append((kind, detail)))
    kinds = [k for k, _ in events]
    assert kinds.count("call") == 2 and kinds.count("result") == 1 and kinds.count("error") == 1
    assert events[-1] == ("text", "3")


def test_step6_chat_remembers(lab):
    llm = FakeLLM(["Hi Ana", "Ana"])
    chat = lab.Chat(llm, max_steps=3)
    chat.send("I am Ana")
    assert chat.send("Who am I?").text == "Ana"
    assert [m.content for m in llm.requests[1]["messages"]] == ["I am Ana", "Hi Ana", "Who am I?"]


def test_step6_history_is_not_modified(lab):
    history = [Message.user("a"), Message.assistant("b")]
    lab.run_agent(FakeLLM(["d"]), "c", history=history)
    assert len(history) == 2
