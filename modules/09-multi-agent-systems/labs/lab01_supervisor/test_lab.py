import threading

import pytest

from aiprep import FakeLLM, LLMResponse, StepLimitExceeded, call, tool


def assign(worker, objective="Find it", **extra):
    brief = {
        "worker": worker,
        "objective": objective,
        "output_format": "one line",
        "out_of_scope": "nothing",
    }
    return call("delegate", **(brief | extra))


def make(lab, script, worker=lambda m: "found", names=("a", "b", "c"), **kwargs):
    workers = [lab.Worker(n, f"Does {n} work.", f"You are {n}.") for n in names]
    lead, helper = FakeLLM(script), FakeLLM(worker)
    return lab.Supervisor(lead, workers, worker_llm=helper, **kwargs), lead, helper


def last_results(lead):
    return [m for m in lead.requests[-1]["messages"] if m.role == "tool"]


def test_reports_return_in_order_and_answer_every_call(lab):
    team, lead, _ = make(
        lab,
        [[assign("a", "one"), assign("b", "two")], "done"],
        worker=lambda m: "ONE" if "one\n" in m[0].content else "TWO",
    )
    result = team.run("task")
    calls = lead.requests[1]["messages"][1].tool_calls
    results = last_results(lead)
    assert result.text == "done" and [r.worker for r in result.reports] == ["a", "b"]
    assert [m.content for m in results] == ["ONE", "TWO"]
    assert [m.tool_call_id for m in results] == [c.id for c in calls]


def test_tool_schema_names_the_workers(lab):
    team, _, _ = make(lab, [])
    spec = team.delegate_tool()
    assert spec.parameters["properties"]["worker"]["enum"] == ["a", "b", "c"]
    assert "Does b work." in spec.description


def test_worker_sees_only_its_brief(lab):
    team, _, helper = make(lab, [[assign("a", "Price of X")], "done"])
    team.run("SECRET original request")
    request = helper.requests[0]
    assert request["system"] == "You are a." and len(request["messages"]) == 1
    text = request["messages"][0].content
    assert all(part in text for part in ("Price of X", "one line", "nothing"))
    assert "SECRET" not in text


def test_assignments_in_one_turn_run_at_the_same_time(lab):
    barrier = threading.Barrier(3, timeout=5)  # breaks unless three workers are inside at once

    def worker(messages):
        barrier.wait()
        return "ok"

    team, _, _ = make(lab, [[assign("a"), assign("b"), assign("c")], "done"], worker=worker)
    assert [r.status for r in team.run("task").reports] == ["ok"] * 3


def test_one_failed_worker_does_not_stop_the_others(lab):
    def worker(messages):
        if "bad" in messages[0].content:
            return ConnectionError("provider down")
        return "fine"

    team, lead, _ = make(lab, [[assign("a", "bad"), assign("b")], "partial"], worker=worker)
    result = team.run("task")
    assert [r.status for r in result.reports] == ["failed", "ok"]
    bad, good = last_results(lead)
    assert bad.is_error and "provider down" in bad.content
    assert not good.is_error and result.text == "partial"


def test_failed_worker_still_costs_tokens(lab):
    @tool
    def spin() -> str:
        """Do nothing."""
        return "again"

    worker = lab.Worker("loop", "Loops.", "Loop.", [spin], max_steps=3)
    team = lab.Supervisor(FakeLLM([]), [worker], worker_llm=FakeLLM(lambda m: call("spin")))
    brief = lab.Brief(worker="loop", objective="x", output_format="x", out_of_scope="x")
    report = team.run_worker(brief)
    assert report.status == "failed" and report.usage.input_tokens > 0


def test_budget_covers_one_turn_and_the_whole_run(lab):
    script = [[assign("a"), assign("b"), assign("c")], [assign("a")], "done"]
    team, lead, helper = make(lab, script, max_delegations=2)
    result = team.run("task")
    assert len(result.reports) == len(helper.requests) == 2
    assert [m.is_error for m in last_results(lead)] == [False, False, True, True]
    assert "budget" in last_results(lead)[-1].content.lower()


@pytest.mark.parametrize(
    ("bad", "hint"),
    [(assign("nobody"), "a, b, c"), (call("delegate", worker="a"), "objective")],
)
def test_bad_assignments_are_explained_and_not_run(lab, bad, hint):
    team, lead, helper = make(lab, [[bad], "done"])
    result = team.run("task")
    assert result.reports == [] and helper.requests == []
    assert last_results(lead)[0].is_error and hint in last_results(lead)[0].content


def test_usage_adds_up_across_the_team(lab):
    team, _, _ = make(lab, [[assign("a"), assign("b")], "done"])
    r = team.run("task")
    parts = [r.supervisor_usage, *(x.usage for x in r.reports)]
    assert r.usage.input_tokens == sum(u.input_tokens for u in parts)
    assert r.usage.input_tokens > r.supervisor_usage.input_tokens


def test_supervisor_stops_at_its_round_limit(lab):
    team, _, _ = make(lab, lambda m: assign("a"), max_rounds=3)
    with pytest.raises(StepLimitExceeded):
        team.run("task")


def test_truncated_supervisor_is_an_error(lab):
    team, _, _ = make(lab, [LLMResponse("cut o", stop_reason="max_tokens")])
    with pytest.raises(RuntimeError, match="max_tokens"):
        team.run("task")
