import sqlite3

import pytest
from anthropic.types import ThinkingBlock

from aiprep import FakeLLM, LLMError, LLMResponse, Message, StepLimitExceeded, ToolCall, call, tool


class Crash(BaseException):
    """The process dies. Not an Exception, so nothing may swallow it."""


@pytest.fixture
def log():
    return []


@pytest.fixture
def note(log):
    @tool
    def note(text: str) -> str:
        """Record text."""
        log.append(text)
        if text == "boom" and log.count("boom") == 1:
            raise Crash
        return f"noted {text}"

    return note


def test_messages_round_trip_with_native_blocks(lab):
    block = ThinkingBlock(type="thinking", thinking="", signature="sig")
    m = Message(
        "assistant",
        "hi",
        [ToolCall("f", {"a": [1, None]}, "c1")],
        native=("anthropic", [block]),
    )
    back = lab.message_from_json(lab.message_to_json(m))
    assert back.tool_calls == m.tool_calls and back.content == "hi"
    assert back.native == ("anthropic", [{"type": "thinking", "thinking": "", "signature": "sig"}])
    result = Message.tool_result(m.tool_calls[0], "x", True)
    assert lab.message_from_json(lab.message_to_json(result)) == result


def test_store_persists_in_order_and_rejects_a_second_writer(lab, tmp_path):
    path = str(tmp_path / "runs.db")
    store = lab.RunStore(path)
    for i in range(11):
        store.append("r", i, Message.user(str(i)))
    assert [m.content for m in lab.RunStore(path).load("r")] == [str(i) for i in range(11)]
    with pytest.raises(sqlite3.IntegrityError):
        lab.RunStore(path).append("r", 10, Message.user("other worker"))
    assert store.load("missing") == []


def test_plain_run_and_rerun_of_a_finished_run(lab, note, log):
    store = lab.RunStore()
    agent = lab.DurableAgent(FakeLLM([call("note", text="a"), "done"]), store, [note])
    assert agent.run("r", "go").text == "done"
    # The script is used up, so a second run must be served entirely from the log.
    again = agent.run("r", "go")
    assert (again.status, again.text) == ("done", "done")
    assert log == ["a"]
    assert [m.role for m in store.load("r")] == ["user", "assistant", "tool", "assistant"]


def test_crash_in_the_model_call_loses_nothing(lab, note, log, tmp_path):
    path = str(tmp_path / "runs.db")
    first = FakeLLM([call("note", text="a"), ConnectionError("network")])
    with pytest.raises(ConnectionError):
        lab.DurableAgent(first, lab.RunStore(path), [note]).run("r", "go")
    second = FakeLLM(["done"])
    assert lab.DurableAgent(second, lab.RunStore(path), [note]).run("r", "go").text == "done"
    assert log == ["a"]
    assert second.requests[0]["messages"][2].content == "noted a"


def test_finished_calls_in_a_parallel_batch_are_not_repeated(lab, note, log):
    store = lab.RunStore()
    calls = [call("note", text="a"), call("note", text="boom"), call("note", text="c")]
    agent = lab.DurableAgent(FakeLLM([calls, "done"]), store, [note], retry_safe=["note"])
    with pytest.raises(Crash):
        agent.run("r", "go")
    assert agent.run("r", "go").text == "done"
    assert log == ["a", "boom", "boom", "c"]


def test_unsafe_call_with_unknown_outcome_is_reported_not_repeated(lab, note, log):
    store = lab.RunStore()
    llm = FakeLLM([call("note", text="boom"), "I will check first"])
    agent = lab.DurableAgent(llm, store, [note])
    with pytest.raises(Crash):
        agent.run("r", "go")
    agent.run("r", "go")
    assert log == ["boom"]
    result = llm.requests[1]["messages"][-1]
    assert result.is_error and "unknown" in result.content


def test_retry_reuses_the_idempotency_key_and_new_calls_get_new_ones(lab):
    keys = []

    @tool
    def pay() -> str:
        """Pay."""
        keys.append(lab.idempotency_key.get())
        if len(keys) == 1:
            raise Crash
        return "paid"

    store = lab.RunStore()
    # Each FakeLLM numbers its calls from call_1, so keys must not rely on call ids alone.
    with pytest.raises(Crash):
        lab.DurableAgent(FakeLLM([call("pay")]), store, [pay], retry_safe=["pay"]).run("r", "go")
    llm = FakeLLM([call("pay"), "done"])
    lab.DurableAgent(llm, store, [pay], retry_safe=["pay"]).run("r", "go")
    lab.DurableAgent(FakeLLM([call("pay"), "done"]), store, [pay]).run("other", "go")
    assert keys[0] == keys[1]
    assert len(set(keys)) == 3


def test_approval_pauses_across_processes(lab, note, log, tmp_path):
    path = str(tmp_path / "runs.db")
    llm = FakeLLM([[call("note", text="a"), call("note", text="b")], "done"])

    def agent():
        return lab.DurableAgent(llm, lab.RunStore(path), [note], needs_approval=["note"])

    state = agent().run("r", "go")
    assert state.status == "waiting" and log == []
    assert [c.args["text"] for c in state.pending.values()] == ["a", "b"]
    assert agent().run("r", "go").pending.keys() == state.pending.keys()

    yes, no = state.pending
    lab.RunStore(path).decide(yes, True)
    assert list(agent().run("r", "go").pending) == [no]
    lab.RunStore(path).decide(no, False)
    lab.RunStore(path).decide(no, True)  # too late: the first decision stands
    assert agent().run("r", "go").text == "done"
    assert log == ["a"]
    denied = llm.requests[-1]["messages"][-1]
    assert denied.is_error and "Denied" in denied.content


def test_step_limit_counts_steps_from_before_the_restart(lab, note):
    store = lab.RunStore()
    llm = FakeLLM(lambda _: call("note", text="again"))
    for _ in range(2):
        with pytest.raises(StepLimitExceeded):
            lab.DurableAgent(llm, store, [note], max_steps=3).run("r", "go")
    assert len(llm.requests) == 3


def test_truncated_reply_is_not_committed(lab, note):
    store = lab.RunStore()
    llm = FakeLLM([LLMResponse("cut o", stop_reason="max_tokens"), "done"])
    agent = lab.DurableAgent(llm, store, [note])
    with pytest.raises(LLMError):
        agent.run("r", "go")
    assert agent.run("r", "go").text == "done"
