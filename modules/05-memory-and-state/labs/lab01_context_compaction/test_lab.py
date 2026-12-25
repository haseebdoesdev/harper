import pytest

from aiprep import FakeLLM, LLMError, Message, ToolCall


def tool_round(i, result="r" * 400, n=1, native=("anthropic", ["signed"])):
    calls = [ToolCall("look", {"i": i}, id=f"c{i}_{j}") for j in range(n)]
    return [
        Message("assistant", tool_calls=calls, native=native),
        *(Message.tool_result(c, result) for c in calls),
    ]


def history(rounds=4, n=1):
    out = [Message.user("Fix order A-7")]
    for i in range(rounds):
        out += tool_round(i, n=n)
    return out


@pytest.fixture
def summary(lab):
    return lab.Summary(
        goal="fix it", facts=["order A-7"], decisions=["replace: user asked"], open_items=["ship"]
    )


def test_estimate_counts_text_and_tool_arguments(lab):
    assert lab.estimate_tokens([Message.user("a" * 400)]) == 100
    with_args = [Message("assistant", tool_calls=[ToolCall("write", {"body": "b" * 4000})])]
    assert lab.estimate_tokens(with_args) > 1000


def test_clearing_keeps_recent_results_and_structure(lab):
    before = history(4)
    after = lab.clear_tool_results(before, keep=1)
    results = [m for m in after if m.role == "tool"]
    assert [m.content == lab.CLEARED for m in results] == [True, True, True, False]
    assert [m.tool_call_id for m in results] == ["c0_0", "c1_0", "c2_0", "c3_0"]
    assert len(after) == len(before)


def test_clearing_can_keep_none(lab):
    after = lab.clear_tool_results(history(2), keep=0)
    assert all(m.content == lab.CLEARED for m in after if m.role == "tool")


def test_clearing_does_not_mutate_the_stored_history(lab):
    before = history(4)
    lab.clear_tool_results(before, keep=1)
    assert lab.CLEARED not in [m.content for m in before]
    assert before[1].native is not None


def test_clearing_drops_native_only_when_it_edits(lab):
    edited = lab.clear_tool_results(history(4), keep=1)
    assert all(m.native is None for m in edited)
    untouched = lab.clear_tool_results(history(2), keep=5)
    assert untouched[1].native is not None


def test_cut_never_orphans_tool_results(lab):
    messages = history(3, n=2)  # user, then (call, result, result) x 3
    assert lab.find_cut(messages, keep_recent=3) == 7
    assert lab.find_cut(messages, keep_recent=2) == 7
    assert lab.find_cut(messages, keep_recent=1) == 7
    assert lab.find_cut(messages, keep_recent=99) == 0


def test_compact_replaces_old_messages_with_a_summary(lab, summary):
    llm = FakeLLM([summary])
    messages = [*history(3), Message.assistant("done"), Message.user("thanks, now ship")]
    out = lab.compact(llm, messages, keep_recent=2)
    assert [m.role for m in out] == ["user", "assistant", "user"]
    for text in ("fix it", "order A-7", "replace: user asked", "ship"):
        assert text in out[0].content
    assert out[-1].content == "thanks, now ship"
    sent = llm.requests[0]["messages"][0].content
    assert "Fix order A-7" in sent and "look" in sent
    assert "thanks, now ship" not in sent


def test_compact_mid_task_keeps_the_request_verbatim(lab, summary):
    out = lab.compact(FakeLLM([summary]), history(4), keep_recent=2)
    assert "Fix order A-7" in out[0].content


def test_compact_strips_native_from_kept_turns(lab, summary):
    out = lab.compact(FakeLLM([summary]), history(4), keep_recent=2)
    assert out[1].tool_calls and all(m.native is None for m in out)


def test_compact_with_nothing_old_makes_no_model_call(lab):
    llm = FakeLLM([])
    messages = history(1)
    assert lab.compact(llm, messages, keep_recent=10) == messages


def test_manager_escalates_one_step_at_a_time(lab, summary):
    messages = history(4)  # about 400 tokens of tool results
    idle = FakeLLM([])
    assert lab.ContextManager(idle, budget=1000).fit(messages) == messages
    cleared = lab.ContextManager(idle, budget=250, keep_results=1).fit(messages)
    assert len(cleared) == len(messages) and lab.CLEARED in [m.content for m in cleared]

    llm = FakeLLM([summary])
    out = lab.ContextManager(llm, budget=170, keep_results=2, keep_recent=2).fit(messages)
    assert len(out) == 3
    assert lab.CLEARED not in llm.requests[0]["messages"][0].content


def test_manager_fails_loudly_when_nothing_fits(lab, summary):
    huge = [Message.user("go"), *tool_round(0), *tool_round(1, result="x" * 8000)]
    with pytest.raises(LLMError):
        lab.ContextManager(FakeLLM([summary]), budget=300, keep_results=1, keep_recent=2).fit(huge)
