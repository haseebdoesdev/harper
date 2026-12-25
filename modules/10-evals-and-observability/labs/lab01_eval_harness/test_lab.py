import json
import threading
from pathlib import Path

import pytest

DATA = Path(__file__).parent / "data" / "tickets.jsonl"


def case(lab, id="a", expected=None, tags=()):
    return lab.Case(id, f"input {id}", expected or {"x": 1}, tuple(tags))


def report(lab, **results):
    """report(lab, a=[True, False]) builds a Report without running anything."""
    trials = {
        k: [lab.Trial(k, "", {"g": lab.Grade(ok)}) for ok in oks] for k, oks in results.items()
    }
    return lab.Report([case(lab, k) for k in results], trials)


def test_step1_loads_the_dataset(lab):
    cases = lab.load_cases(DATA)
    assert len(cases) == 12
    assert cases[0].id == "bill-01" and cases[0].tags == ("billing", "plain")


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ('{"id": "a", "input": "x", "expected": 1}\nnot json', "line 2"),
        ('{"id": "a", "input": "x"}', "expected"),
        ('{"id": "a", "input": "x", "expected": 1}\n\n' * 2, "line 3.*duplicate"),
        ("\n", "no cases"),
    ],
)
def test_step1_rejects_bad_datasets(lab, tmp_path, text, message):
    path = tmp_path / "bad.jsonl"
    path.write_text(text)
    with pytest.raises(ValueError, match=message):
        lab.load_cases(path)


def test_step2_json_field(lab):
    grade = lab.json_field("x")
    c = case(lab)
    assert grade(c, '{"x": 1}').passed
    wrong = grade(c, '{"x": 2}')
    assert not wrong.passed and "2" in wrong.reason
    for junk in ("not json", "[1]", "{}", "null"):
        assert not grade(c, junk).passed


def test_step3_runs_every_case_and_survives_crashes(lab):
    def system(text):
        if text == "input b":
            raise TimeoutError("too slow")
        return '{"x": 1}'

    r = lab.run_eval(system, [case(lab, "a"), case(lab, "b")], {"x": lab.json_field("x")}, trials=3)
    assert [len(r.trials[i]) for i in "ab"] == [3, 3]
    assert r.case_rate("a") == 1 and r.case_rate("b") == 0
    assert "TimeoutError" in r.trials["b"][0].error


def test_step3_runs_in_parallel(lab):
    barrier = threading.Barrier(4, timeout=5)  # passes only if four calls overlap

    def system(_):
        barrier.wait()
        return '{"x": 1}'

    cases = [case(lab, str(i)) for i in range(4)]
    assert lab.run_eval(system, cases, {"x": lab.json_field("x")}, workers=4).pass_rate == 1


def test_step3_broken_grader_is_not_a_failed_case(lab):
    def broken(case, output):
        raise KeyError("typo in the grader")

    with pytest.raises(KeyError):
        lab.run_eval(lambda _: "", [case(lab)], {"broken": broken})


def test_step4_summaries(lab):
    r = report(lab, a=[True, True], b=[True, False], c=[False, False])
    assert r.pass_rate == pytest.approx(0.5)
    assert r.pass_at_k() == pytest.approx(2 / 3)
    assert r.pass_all_k() == pytest.approx(1 / 3)


def test_step4_by_tag(lab):
    cases = [case(lab, "a", tags=["easy"]), case(lab, "b", tags=["easy", "hard"])]
    r = lab.run_eval(
        lambda text: json.dumps({"x": 1 if text == "input a" else 0}),
        cases,
        {"x": lab.json_field("x")},
    )
    assert r.by_tag() == {"easy": 0.5, "hard": 0.0}


def test_step5_wilson_interval(lab):
    assert lab.wilson_interval(8, 10) == pytest.approx((0.490, 0.943), abs=0.001)
    low, high = lab.wilson_interval(20, 20)
    assert low == pytest.approx(0.839, abs=0.001) and high <= 1
    with pytest.raises(ValueError):
        lab.wilson_interval(0, 0)


def test_step6_compare_is_paired(lab):
    old = report(lab, a=[True], b=[False], c=[False], d=[True])
    new = report(lab, a=[False], b=[True], c=[True], d=[True])
    c = lab.compare(old, new)
    assert c.delta == pytest.approx(0.25)
    assert c.regressions == ["a"] and c.improvements == ["b", "c"]
    assert (c.low, c.high) == pytest.approx((-0.688, 1.188), abs=0.001)
    same = lab.compare(old, old)
    assert (same.delta, same.low, same.high) == (0, 0, 0)


def test_step6_refuses_mismatched_reports(lab):
    with pytest.raises(ValueError):
        lab.compare(report(lab, a=[True]), report(lab, b=[True]))


def test_step7_gate(lab):
    better_but_risky = lab.Comparison(0.1, 0.0, 0.2, ["pay"], ["x", "y"])
    assert lab.gate(better_but_risky) == []
    assert "pay" in lab.gate(better_but_risky, must_pass=["pay"])[0]
    worse = lab.Comparison(-0.05, -0.1, 0.0, ["x"], [])
    assert len(lab.gate(worse)) == 1
    assert lab.gate(worse, max_drop=0.10) == []
