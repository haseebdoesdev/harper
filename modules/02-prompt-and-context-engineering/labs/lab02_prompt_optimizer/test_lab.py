import json
import re
from collections import Counter

import pytest

from aiprep import FakeLLM, LLMError, LLMResponse


def says(label):
    return json.dumps({"label": label})


def proposal(text):
    return json.dumps({"diagnosis": "d", "prompt": text})


def keyword_model(history):
    """Gives the ticket's own first word as the label, if the prompt says GOOD."""
    prompt = history[0].content
    word = re.search(r"\[(\w+)", prompt).group(1)
    return says(word if "GOOD" in prompt else "wrong")


@pytest.fixture
def examples(lab):
    return [lab.Example(str(i), f"[{w}] text {i}", w) for i, w in enumerate("abab")]


# Step 1


def test_1_template_renders(lab):
    t = lab.PromptTemplate("Hi {{name}}, {{name}}! {{day}}")
    assert t.variables == {"name", "day"}
    assert t.render(name="Bo", day="Mon") == "Hi Bo, Bo! Mon"


@pytest.mark.parametrize("values", [{}, {"a": "1"}, {"a": "1", "b": "2", "c": "3"}])
def test_1_template_rejects_missing_and_unexpected_values(lab, values):
    with pytest.raises(ValueError):
        lab.PromptTemplate("{{a}} {{b}}").render(**values)


def test_1_template_does_not_expand_values(lab):
    t = lab.PromptTemplate("{{a}} | {{b}}")
    assert t.render(a="{{b}} \\1 {x}", b="secret") == "{{b}} \\1 {x} | secret"


def test_1_version_depends_only_on_the_text(lab):
    one, same, other = (lab.PromptTemplate(x) for x in ("x", "x", "x "))
    assert one.version == same.version == "2d711642"
    assert one.version != other.version


# Step 2


def test_2_evaluate_reports_failures(lab, examples):
    llm = FakeLLM(lambda _: says(" A\n"))
    report = lab.evaluate(llm, lab.PromptTemplate("{{ticket}}"), examples)
    assert report.accuracy == 0.5
    assert [(f.example.id, f.got) for f in report.failures] == [("1", "a"), ("3", "a")]


def test_2_evaluate_counts_unusable_replies_as_failures(lab, examples):
    llm = FakeLLM(lambda _: LLMResponse(stop_reason="refusal"))
    report = lab.evaluate(llm, lab.PromptTemplate("{{ticket}}"), examples)
    assert report.accuracy == 0 and "refusal" in report.failures[0].got


def test_2_evaluate_does_not_hide_bugs(lab, examples):
    with pytest.raises(TypeError):
        lab.evaluate(FakeLLM([TypeError("bug")]), lab.PromptTemplate("{{ticket}}"), examples)


def test_2_evaluate_needs_examples(lab):
    with pytest.raises(ValueError):
        lab.evaluate(FakeLLM([]), lab.PromptTemplate("{{ticket}}"), [])


# Step 3


def test_3_split_is_disjoint_complete_and_stratified(lab):
    data = lab.load_examples()
    parts = lab.split(data)
    assert sorted(e.id for part in parts for e in part) == sorted(e.id for e in data)
    assert [set(Counter(e.label for e in part).values()) for part in parts] == [{5}, {2}, {3}]


def test_3_split_is_repeatable_whatever_the_input_order(lab):
    data = lab.load_examples()
    assert lab.split(data) == lab.split(data[::-1])
    assert lab.split(data, seed=0) != lab.split(data, seed=1)


# Step 4


def test_4_optimizer_sees_the_prompt_the_failures_and_rejected_attempts(lab, examples):
    template = lab.PromptTemplate("CURRENT {{ticket}}")
    report = lab.Report(4, [lab.Failure(examples[0], "zzz")])
    empty = lab.Report(4, [])
    history = [
        lab.Attempt(lab.PromptTemplate("REJECTED {{ticket}}"), report, report, False),
        lab.Attempt(lab.PromptTemplate("ACCEPTED {{ticket}}"), empty, empty, True),
    ]
    prompt = lab.build_optimizer_prompt(template, report, history)
    for expected in ("CURRENT {{ticket}}", "text 0", "zzz", "REJECTED {{ticket}}"):
        assert expected in prompt
    assert "ACCEPTED" not in prompt


def test_4_optimizer_prompt_limits_failures(lab):
    failures = [lab.Failure(lab.Example(str(i), f"ticket-{i};", "a"), "b") for i in range(50)]
    prompt = lab.build_optimizer_prompt(
        lab.PromptTemplate("{{ticket}}"), lab.Report(50, failures), [], max_failures=3
    )
    assert len(re.findall(r"ticket-\d+;", prompt)) == 3


def test_4_propose_returns_a_template(lab):
    llm = FakeLLM([proposal("new {{ticket}}")])
    template = lab.PromptTemplate("{{ticket}}")
    assert lab.propose(llm, template, lab.Report(1, [])).text == "new {{ticket}}"
    assert lab.OPTIMIZER_SYSTEM and llm.requests[0]["system"] == lab.OPTIMIZER_SYSTEM


@pytest.mark.parametrize("text", ["no placeholder", "{{ticket}} {{extra}}", "{{Ticket}}"])
def test_4_propose_rejects_changed_placeholders(lab, text):
    with pytest.raises(LLMError):
        lab.propose(FakeLLM([proposal(text)]), lab.PromptTemplate("{{ticket}}"), lab.Report(1, []))


# Step 5


def test_5_optimize_keeps_only_improvements(lab, examples):
    start = lab.PromptTemplate("start {{ticket}}")
    optimizer = FakeLLM([proposal("worse {{ticket}}"), proposal("GOOD {{ticket}}")])
    result = lab.optimize(FakeLLM(keyword_model), optimizer, start, examples[:2], examples[2:])
    assert result.best.text == "GOOD {{ticket}}" and result.val_accuracy == 1
    assert [a.accepted for a in result.history] == [False, True]
    # It stopped once training failures ran out: a third proposal would exhaust the script.
    assert "worse {{ticket}}" in optimizer.requests[1]["messages"][0].content


def test_5_ties_are_rejected(lab, examples):
    start = lab.PromptTemplate("start {{ticket}}")
    optimizer = FakeLLM([proposal("longer, no better {{ticket}}")])
    model = FakeLLM(keyword_model)
    result = lab.optimize(model, optimizer, start, examples[:2], examples[2:], rounds=1)
    assert result.best is start


def test_5_validation_data_never_reaches_the_optimizer(lab, examples):
    optimizer = FakeLLM(lambda _: proposal("still bad {{ticket}}"))
    start = lab.PromptTemplate("start {{ticket}}")
    lab.optimize(FakeLLM(keyword_model), optimizer, start, examples[:2], examples[2:], rounds=3)
    sent = "".join(m.content for r in optimizer.requests for m in r["messages"])
    assert "text 0" in sent and "text 2" not in sent and "text 3" not in sent


def test_5_a_gain_on_training_data_alone_is_rejected(lab, examples):
    def memoriser(history):
        prompt = history[0].content
        return says("a" if "MEMORISED" in prompt and "text 0" in prompt else "wrong")

    start = lab.PromptTemplate("start {{ticket}}")
    optimizer = FakeLLM([proposal("MEMORISED {{ticket}}")])
    model = FakeLLM(memoriser)
    result = lab.optimize(model, optimizer, start, examples[:2], examples[2:], rounds=1)
    assert result.history[0].train.accuracy == 0.5
    assert result.best is start


def test_5_an_unusable_proposal_costs_a_round_not_the_run(lab, examples):
    start = lab.PromptTemplate("start {{ticket}}")
    optimizer = FakeLLM([proposal("lost it"), proposal("GOOD {{ticket}}")])
    model = FakeLLM(keyword_model)
    result = lab.optimize(model, optimizer, start, examples[:2], examples[2:], rounds=2)
    assert result.best.text == "GOOD {{ticket}}"


def test_5_on_the_real_data(lab):
    train, val, test = lab.split(lab.load_examples())
    task, optimizer = lab.simulated_classifier(), lab.simulated_optimizer()
    start = lab.PromptTemplate("What kind of ticket?\n<ticket>{{ticket}}</ticket>")
    result = lab.optimize(task, optimizer, start, train, val)
    assert lab.evaluate(task, result.best, test).accuracy == 1


# Step 6


def test_6_registry_round_trip_and_rollback(lab, tmp_path):
    registry = lab.PromptRegistry(tmp_path / "prompts")
    old, new = lab.PromptTemplate("old {{x}}"), lab.PromptTemplate("new {{x}}")
    for t in (old, new):
        assert registry.save("greeting", t, {"val": 0.9}) == t.version
    registry.promote("greeting", new.version)
    assert registry.load("greeting") == new
    registry.promote("greeting", old.version)
    assert registry.load("greeting") == old
    assert registry.load("greeting", new.version) == new


def test_6_saved_versions_never_change(lab, tmp_path):
    registry = lab.PromptRegistry(tmp_path)
    t = lab.PromptTemplate("x")
    version = registry.save("p", t, {"val": 0.9})
    registry.save("p", t, {"val": 0.1})
    path = tmp_path / "p" / f"{version}.json"
    assert json.loads(path.read_text(encoding="utf-8"))["metrics"] == {"val": 0.9}
    path.write_text(json.dumps({"text": "edited", "metrics": {}}), encoding="utf-8")
    with pytest.raises(ValueError):
        registry.load("p", version)


def test_6_cannot_promote_what_was_never_saved(lab, tmp_path):
    registry = lab.PromptRegistry(tmp_path)
    t = lab.PromptTemplate("x")
    registry.promote("p", registry.save("p", t, {}))
    with pytest.raises(FileNotFoundError):
        registry.promote("p", "deadbeef")
    assert registry.load("p") == t  # production is untouched
