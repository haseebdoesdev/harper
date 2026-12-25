import asyncio
import threading

import pytest

from aiprep import FakeLLM, LLMError, LLMResponse


def solver(lab, *answers):
    """A fake that gives these answers, one per call."""
    return FakeLLM([lab.Answer(reasoning=f"because {a}", answer=a) for a in answers])


def test_majority_normalizes_and_breaks_ties_by_order(lab):
    assert lab.majority(["42", " 42. ", "7"]) == ("42", {"42": 2, "7": 1})
    assert lab.majority(["1,042", "1042"])[1] == {"1042": 2}
    assert lab.majority(["b", "a"])[0] == "b"
    with pytest.raises(LLMError):
        lab.majority([])


def test_vote_runs_solvers_together_on_the_same_prompt(lab):
    barrier = threading.Barrier(3, timeout=5)

    def reply(messages):
        barrier.wait()
        return lab.Answer(reasoning="r", answer="4")

    solvers = [FakeLLM([reply]) for _ in range(3)]
    result = asyncio.run(lab.vote("2+2?", solvers))
    assert (result.answer, result.calls, result.rounds) == ("4", 3, 1)
    prompts = {s.requests[0]["messages"][0].content for s in solvers}
    assert len(prompts) == 1 and "2+2?" in prompts.pop()
    assert result.usage.output_tokens > 0


def test_unusable_reply_is_dropped_but_still_paid_for(lab):
    broken = [FakeLLM(["not json"]), FakeLLM([LLMResponse("{", stop_reason="max_tokens")])]
    result = asyncio.run(lab.vote("q", [*broken, solver(lab, "4")]))
    alone = asyncio.run(lab.vote("q", [solver(lab, "4")]))
    assert result.votes == {"4": 1} and result.calls == 3
    assert result.usage.input_tokens == 3 * alone.usage.input_tokens


def test_debate_stops_as_soon_as_everyone_agrees(lab):
    solvers = [solver(lab, "4"), solver(lab, "4."), solver(lab, "4")]
    result = asyncio.run(lab.debate("q", solvers, max_rounds=5))
    assert (result.rounds, result.calls) == (1, 3)


def test_debate_shows_each_solver_the_others(lab):
    solvers = [solver(lab, "4", "4"), solver(lab, "4", "4"), solver(lab, "5", "4")]
    result = asyncio.run(lab.debate("q", solvers))
    assert (result.answer, result.rounds, result.calls) == ("4", 2, 6)
    prompt = solvers[2].requests[1]["messages"][0].content
    assert "Your previous answer: 5" in prompt and "because 5" in prompt
    assert prompt.count("Peer answer: 4") == 2 and "Peer answer: 5" not in prompt


def test_debate_gives_up_after_max_rounds(lab):
    solvers = [solver(lab, *"111"), solver(lab, *"222"), solver(lab, *"133")]
    result = asyncio.run(lab.debate("q", solvers, max_rounds=3))
    assert (result.rounds, result.calls) == (3, 9)
    assert result.votes == {"1": 1, "2": 1, "3": 1}


def test_solver_keeps_its_answer_when_a_revision_is_unusable(lab):
    good = lab.Answer(reasoning="r", answer="5")
    solvers = [solver(lab, "4", "4"), FakeLLM([good, "garbage"])]
    result = asyncio.run(lab.debate("q", solvers, max_rounds=2))
    assert result.votes == {"4": 1, "5": 1}


def test_benchmark_reports_cost_per_correct_answer(lab):
    answers = {"q1": "1", "q2": "2", "q3": "3", "q4": "4"}

    async def method(q):
        right = q != "q4"
        usage = lab.Usage(100, 20)
        return lab.Outcome(answers[q] if right else "x", {}, 1, 2, usage)

    score = asyncio.run(lab.benchmark(method, answers))
    assert (score.accuracy, score.calls_per_question) == (0.75, 2)
    assert score.tokens_per_question == 120 and score.tokens_per_correct == 160


def test_voting_helps_with_independent_errors_and_little_with_shared_ones(lab):
    def gain(shared_bias):
        team = [lab.SimulatedSolver(s, shared_bias=shared_bias) for s in range(5)]
        one = asyncio.run(lab.benchmark(lambda q: lab.vote(q, team[:1]), lab.QUESTIONS))
        five = asyncio.run(lab.benchmark(lambda q: lab.vote(q, team), lab.QUESTIONS))
        return five.accuracy - one.accuracy

    assert gain(0.0) > 0.2 and gain(1.0) < 0.12
