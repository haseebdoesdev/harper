import asyncio
import threading
import time

import pytest

from aiprep import FakeLLM, LLMError, LLMResponse


@pytest.fixture
def plan(lab):
    def build(**deps):
        return lab.Plan(
            tasks=[lab.Task(id=k, instructions=f"do {k}", depends_on=v) for k, v in deps.items()]
        )

    return build


def test_plan_problems(lab, plan):
    assert lab.plan_problem(plan(a=[], b=["a"], c=["a", "b"]), 5) is None
    assert lab.plan_problem(plan(c=["b"], b=["a"], a=[]), 5) is None
    assert "unknown" in lab.plan_problem(plan(a=["zz"]), 5)
    assert "cycle" in lab.plan_problem(plan(a=["b"], b=["a"]), 5)
    assert "cycle" in lab.plan_problem(plan(a=["a"]), 5)
    assert lab.plan_problem(plan(a=[], b=[]), 1)
    assert lab.plan_problem(lab.Plan(tasks=[]), 5)
    twice = lab.Plan(tasks=[lab.Task(id="a", instructions="x", depends_on=[])] * 2)
    assert "unique" in lab.plan_problem(twice, 5)


def test_invalid_plan_is_repaired_with_the_reason(lab, plan):
    llm = FakeLLM([plan(a=["b"], b=["a"]), plan(a=[])])
    assert asyncio.run(lab.make_plan(llm, "g")) == plan(a=[])
    assert "cycle" in llm.requests[1]["messages"][-1].content
    with pytest.raises(LLMError, match="cycle"):
        asyncio.run(lab.make_plan(FakeLLM([plan(a=["a"])] * 2), "g"))


def test_independent_tasks_really_run_together(lab, plan):
    barrier = threading.Barrier(3, timeout=5)

    def worker(messages):
        barrier.wait()  # passes only if three workers are inside at once
        return "ok"

    results = asyncio.run(lab.run_plan(FakeLLM(worker), plan(a=[], b=[], c=[]), 3))
    assert [r.status for r in results.values()] == ["ok"] * 3


def test_concurrency_limit(lab, plan):
    lock, active, peak = threading.Lock(), 0, 0

    def worker(messages):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        time.sleep(0.02)
        with lock:
            active -= 1
        return "ok"

    asyncio.run(lab.run_plan(FakeLLM(worker), plan(a=[], b=[], c=[], d=[], e=[]), 2))
    assert peak == 2


@pytest.mark.parametrize("order", [("a", "b", "c"), ("c", "b", "a")])
def test_dependencies_run_first_and_pass_results(lab, order):
    async def run():
        deps = {"a": [], "b": ["a"], "c": ["b"]}
        plan = lab.Plan(
            tasks=[lab.Task(id=i, instructions=f"do {i}", depends_on=deps[i]) for i in order]
        )
        # One slot: a task that holds it while waiting on a dependency would deadlock.
        return await asyncio.wait_for(lab.run_plan(llm, plan, 1), timeout=5)

    llm = FakeLLM(lambda m: f"result of {m[-1].content[:4]}")
    results = asyncio.run(run())
    assert list(results) == list(order)
    prompts = [r["messages"][-1].content for r in llm.requests]
    assert [p[:4] for p in prompts] == ["do a", "do b", "do c"]
    assert "result of do b" in prompts[2] and "result of do a" not in prompts[2]


def test_failure_skips_dependents_only(lab, plan):
    def worker(messages):
        if messages[-1].content.startswith("do a"):
            raise TimeoutError("slow")
        return "ok"

    llm = FakeLLM(worker)
    results = asyncio.run(lab.run_plan(llm, plan(a=[], b=["a"], c=["b"], d=[])))
    assert [r.status for r in results.values()] == ["failed", "skipped", "skipped", "ok"]
    assert "slow" in results["a"].output
    assert len(llm.requests) == 2


def test_truncated_worker_counts_as_failed(lab, plan):
    llm = FakeLLM([LLMResponse("half", stop_reason="max_tokens")])
    assert asyncio.run(lab.run_plan(llm, plan(a=[])))["a"].status == "failed"


def test_orchestrate_reports_gaps_to_the_synthesizer(lab, plan):
    def worker(messages):
        if messages[-1].content.startswith("do a"):
            raise TimeoutError("slow")
        return "found it"

    boss = FakeLLM([plan(a=[], b=[]), "final"])
    report = asyncio.run(lab.orchestrate(boss, "g", worker_llm=FakeLLM(worker)))
    assert report.text == "final"
    sent = boss.requests[1]["messages"][0].content
    assert "failed" in sent and "found it" in sent


def test_orchestrate_refuses_to_synthesize_nothing(lab, plan):
    boss = FakeLLM([plan(a=[])])
    with pytest.raises(LLMError, match="every task failed"):
        asyncio.run(lab.orchestrate(boss, "g", worker_llm=FakeLLM([RuntimeError("x")])))
