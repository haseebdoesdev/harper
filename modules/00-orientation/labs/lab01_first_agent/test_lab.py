import pytest

from aiprep import FakeLLM, call


def test_step1_ask_returns_the_text(lab):
    llm = FakeLLM(["Hello!"])
    assert lab.ask(llm, "Hi") == "Hello!"
    assert llm.requests[0]["messages"][0].content == "Hi"


def test_step2_module_hours_ignores_case_and_spaces(lab):
    assert lab.module_hours("rag") == 12
    assert lab.module_hours("  Agents ") == 11


def test_step2_unknown_topic_lists_the_choices(lab):
    # The model reads this message, so it has to say what would have worked.
    with pytest.raises(ValueError, match="rag"):
        lab.module_hours("cooking")


@pytest.mark.parametrize(("hours", "pace", "weeks"), [(24, 6, 4), (25, 6, 5), (1, 10, 1)])
def test_step2_weeks_round_up(lab, hours, pace, weeks):
    assert lab.weeks_needed(hours, pace) == weeks


def test_step2_weeks_rejects_zero_pace(lab):
    with pytest.raises(ValueError):
        lab.weeks_needed(10, 0)


def test_step3_run_tool_reports_success_and_failure(lab):
    tools = [lab.module_hours, lab.weeks_needed]
    assert lab.run_tool(tools, "module_hours", {"topic": "rag"}) == ("12", False)

    text, failed = lab.run_tool(tools, "module_hours", {"topic": "cooking"})
    assert failed and "cooking" in text

    text, failed = lab.run_tool(tools, "no_such_tool", {})
    assert failed and "module_hours" in text


def test_step4_agent_answers_without_tools(lab):
    llm = FakeLLM(["Good luck!"])
    assert lab.run_agent(llm, [lab.module_hours], "Wish me luck") == "Good luck!"
    assert llm.requests[0]["system"] == lab.SYSTEM
    assert [t.name for t in llm.requests[0]["tools"]] == ["module_hours"]


def test_step4_agent_sends_every_result_back(lab):
    llm = FakeLLM(
        [[call("module_hours", topic="rag"), call("module_hours", topic="agents")], "23 hours"]
    )
    assert lab.run_agent(llm, [lab.module_hours], "RAG and agents?") == "23 hours"

    question, request, first, second = llm.requests[1]["messages"]
    assert question.role == "user"
    assert request.role == "assistant" and len(request.tool_calls) == 2
    assert (first.content, second.content) == ("12", "11")
    # Each result must name the call it answers.
    assert [first.tool_call_id, second.tool_call_id] == [c.id for c in request.tool_calls]


def test_step4_agent_can_recover_from_a_tool_error(lab):
    llm = FakeLLM(
        [call("module_hours", topic="cooking"), call("module_hours", topic="rag"), "12 hours"]
    )
    assert lab.run_agent(llm, [lab.module_hours], "How long?") == "12 hours"
    assert llm.requests[1]["messages"][-1].is_error
    assert not llm.requests[2]["messages"][-1].is_error


def test_step4_agent_gives_up_at_the_step_limit(lab):
    llm = FakeLLM(lambda _: call("module_hours", topic="rag"))
    with pytest.raises(RuntimeError) as error:
        lab.run_agent(llm, [lab.module_hours], "loop forever", max_steps=3)
    assert not isinstance(error.value, NotImplementedError)
    assert len(llm.requests) == 3
