import pytest

from aiprep import FakeLLM, LLMResponse, StepLimitExceeded, ToolCall, call, tool


def to(target, **changes):
    return call(f"transfer_to_{target}", **({"reason": "Because.", "summary": "Acct 9."} | changes))


@tool
def lookup(account: str) -> str:
    """Look up."""
    return f"record {account}"


def make(lab, script, **kwargs):
    team = [
        lab.Specialist("triage", "Front desk.", "SYSTEM triage", can_transfer_to=["billing"]),
        lab.Specialist("billing", "Money.", "SYSTEM billing", [lookup], ["tech"]),
        lab.Specialist("tech", "Faults.", "SYSTEM tech", [], ["billing"]),
    ]
    llm = FakeLLM(script)
    return lab.Desk(llm, {s.name: s for s in team}, "triage", **kwargs), llm


def tool_names(request):
    return [t.name for t in request["tools"]]


def test_handoff_changes_instructions_and_tools(lab):
    desk, llm = make(lab, [to("billing"), "Hi from billing"])
    reply = desk.send("charge question")
    assert (reply.text, reply.agent) == ("Hi from billing", "billing")
    assert reply.path == ["triage", "billing"]
    first, second = llm.requests
    assert first["system"] == "SYSTEM triage" and tool_names(first) == ["transfer_to_billing"]
    assert second["system"] == "SYSTEM billing"
    assert tool_names(second) == ["lookup", "transfer_to_tech"]


def test_active_specialist_persists_between_messages(lab):
    desk, llm = make(lab, [to("billing"), "One", "Two"])
    desk.send("first")
    reply = desk.send("second")
    assert reply.agent == "billing" and reply.path == ["billing"]
    assert llm.requests[2]["system"] == "SYSTEM billing"


def test_full_context_keeps_the_conversation(lab):
    desk, llm = make(lab, ["Hello!", to("billing"), "ok"])
    desk.send("I am Sam")
    desk.send("charge question")
    contents = [m.content for m in llm.requests[-1]["messages"]]
    assert "I am Sam" in contents and "Hello!" in contents


def test_brief_context_starts_fresh_with_the_summary(lab):
    desk, llm = make(lab, ["Hello!", to("billing"), "ok"], context="brief")
    desk.send("I am Sam")
    desk.send("charge question")
    sent = llm.requests[-1]["messages"]
    assert len(sent) == 1 and "I am Sam" not in sent[0].content
    assert "Acct 9." in sent[0].content and "charge question" in sent[0].content


def test_provider_reasoning_is_not_replayed_to_another_specialist(lab):
    signed = LLMResponse(
        tool_calls=[ToolCall("transfer_to_billing", {"reason": "r", "summary": "s"}, "t1")],
        stop_reason="tool_use",
        native=("anthropic", ["signed reasoning"]),
    )
    desk, llm = make(lab, [signed, "ok"])
    desk.send("hi")
    assert all(m.native is None for m in llm.requests[1]["messages"])


def test_every_call_in_a_turn_gets_exactly_one_result(lab):
    turn = [call("lookup", account="9"), to("tech"), to("tech"), call("lookup", account="8")]
    desk, llm = make(lab, [to("billing"), turn, "ok"])
    reply = desk.send("hi")
    history = llm.requests[-1]["messages"]
    ids = [c.id for m in history for c in m.tool_calls]
    results = [m for m in history if m.role == "tool"]
    assert [m.tool_call_id for m in results] == ids
    assert reply.path == ["triage", "billing", "tech"]
    assert [m.is_error for m in results[1:]] == [False, False, True, False]
    assert results[1].content == "record 9"


def test_transfer_outside_the_graph_is_refused(lab):
    desk, llm = make(lab, [to("tech"), "I will help"])
    reply = desk.send("hi")
    assert reply.agent == "triage"
    assert llm.requests[1]["messages"][-1].is_error


def test_transfer_without_a_summary_is_refused(lab):
    desk, llm = make(lab, [call("transfer_to_billing", reason="x"), "ok"])
    assert desk.send("hi").agent == "triage"
    assert "summary" in llm.requests[1]["messages"][-1].content


def test_ping_pong_is_stopped_and_the_limit_resets(lab):
    bounce = [to("billing"), to("tech"), to("billing"), to("tech"), "Settled", to("tech"), "Next"]
    desk, llm = make(lab, bounce, max_handoffs=3)
    reply = desk.send("hi")
    assert reply.path == ["triage", "billing", "tech", "billing"] and reply.text == "Settled"
    assert "limit" in llm.requests[4]["messages"][-1].content.lower()
    assert desk.send("more").path == ["billing", "tech"]


def test_step_limit_and_bad_graphs(lab):
    desk, _ = make(lab, lambda m: to("nowhere"), max_steps=4)
    with pytest.raises(StepLimitExceeded):
        desk.send("hi")
    broken = lab.Specialist("a", "A", "A", can_transfer_to=["ghost"])
    with pytest.raises(ValueError, match="ghost"):
        lab.Desk(FakeLLM([]), {"a": broken}, "a")
