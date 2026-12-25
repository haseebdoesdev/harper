import pytest

from aiprep import FakeLLM, LLMError, LLMResponse


@pytest.fixture
def criteria(lab):
    return [lab.Criterion("clear", "Is it clear?"), lab.Criterion("useful", "Is it useful?", 3)]


@pytest.fixture
def review(lab):
    def build(clear, useful, fix="fix it"):
        return lab.Critique(
            findings=[
                lab.Finding(criterion="clear", evidence="quote", score=clear, fix=fix),
                lab.Finding(criterion="useful", evidence="quote", score=useful, fix=fix),
            ]
        )

    return build


def test_checks(lab):
    assert lab.max_words(2)("one two") is None
    assert "3" in lab.max_words(2)("one two three")
    assert lab.must_mention("CSV")("a csv file") is None
    assert "2 GB" in lab.must_mention("CSV", "2 GB")("a csv file")
    assert lab.no_phrases("art")("a smart start") is None
    assert "art" in lab.no_phrases("art")("Art is long")


def test_failed_checks_cost_no_model_call(lab, criteria):
    e = lab.evaluate(FakeLLM([]), "t", "a b c", criteria, [lab.max_words(2), lab.must_mention("z")])
    assert (e.score, e.passed, len(e.problems)) == (0.0, False, 2)


def test_score_is_weighted_and_verdict_computed_in_code(lab, criteria, review):
    e = lab.evaluate(FakeLLM([review(5, 3, "add numbers")]), "t", "d", criteria)
    assert e.score == pytest.approx(3.5)
    assert not e.passed and e.problems == ["useful: add numbers"]
    assert lab.evaluate(FakeLLM([review(4, 4)]), "t", "d", criteria).passed


def test_malformed_critiques_are_rejected(lab, criteria, review):
    missing = lab.Critique(findings=review(5, 5).findings[:1])
    twice = lab.Critique(findings=[review(5, 5).findings[0]] * 2)
    for bad in (missing, twice, review(5, 9), review(0, 5)):
        with pytest.raises(LLMError):
            lab.judge(FakeLLM([bad]), "t", "d", criteria)


def test_first_good_draft_stops_the_loop(lab, criteria, review):
    result = lab.refine(FakeLLM(["good"]), FakeLLM([review(5, 5)]), "t", criteria)
    assert (result.draft, result.stopped, len(result.attempts)) == ("good", "passed", 1)


def test_feedback_reaches_the_writer(lab, criteria, review):
    writer = FakeLLM(["v1", "v2"])
    evaluator = FakeLLM([review(5, 2, "add a date"), review(5, 5)])
    assert lab.refine(writer, evaluator, "the task", criteria).draft == "v2"
    prompt = writer.requests[1]["messages"][-1].content
    assert all(s in prompt for s in ("the task", "v1", "add a date"))


def test_best_draft_wins_not_the_last(lab, criteria, review):
    writer = FakeLLM(["v1", "v2", "v3"])
    evaluator = FakeLLM([review(3, 2), review(4, 3), review(1, 1)])
    result = lab.refine(writer, evaluator, "t", criteria, max_rounds=3)
    assert (result.draft, result.stopped) == ("v2", "max_rounds")
    assert len(result.attempts) == 3


def test_revision_starts_from_the_best_draft(lab, criteria, review):
    writer = FakeLLM(["first", "worse", "better"])
    evaluator = FakeLLM([review(3, 3), review(1, 1), review(5, 5)])
    lab.refine(writer, evaluator, "t", criteria)
    prompt = writer.requests[2]["messages"][-1].content
    assert "first" in prompt and "worse" not in prompt


def test_stops_when_nothing_improves(lab, criteria, review):
    writer = FakeLLM(lambda _: "same")
    evaluator = FakeLLM(lambda _: review(3, 3))
    result = lab.refine(writer, evaluator, "t", criteria, max_rounds=10, patience=2)
    assert result.stopped == "no_progress" and len(writer.requests) == 3


def test_truncated_draft_raises(lab, criteria):
    writer = FakeLLM([LLMResponse("half", stop_reason="max_tokens")])
    with pytest.raises(LLMError):
        lab.refine(writer, FakeLLM([]), "t", criteria)
