import asyncio
from pathlib import Path

import pytest

from aiprep import FakeLLM, LLMResponse

ADRS = [p.read_text(encoding="utf-8") for p in sorted(Path(__file__).parent.glob("adrs/*.md"))]
GOOD = """# ADR 7: Use a queue

## Status

Accepted

## Context

Runs take 40 seconds.

## Options considered

- A queue
- Synchronous calls

## Decision

We will use a queue.

## Consequences

Clients must poll.
"""


def finding(lab, quote="We will use a queue.", severity="major", issue="i"):
    return lab.Finding(severity=severity, issue=issue, quote=quote, recommendation="r")


def run(lab, script, document=GOOD, lenses=None):
    lenses = lenses or {"security": "q1", "cost": "q2"}
    return asyncio.run(lab.review(FakeLLM(script), document, lenses))


def test_step1_parse(lab):
    adr = lab.parse_adr(GOOD)
    assert (adr.number, adr.title, adr.status) == (7, "Use a queue", "accepted")
    assert adr.superseded_by is None
    assert adr.sections["Context"] == "Runs take 40 seconds."
    old = lab.parse_adr(ADRS[0])
    assert (old.status, old.superseded_by) == ("superseded", 3)


def test_step1_rejects_other_documents(lab):
    with pytest.raises(ValueError):
        lab.parse_adr("# Meeting notes\n\nWe talked.")


def test_step2_good_records_are_clean(lab):
    assert lab.lint_adr(lab.parse_adr(GOOD)) == []
    assert all(lab.lint_adr(lab.parse_adr(t)) == [] for t in ADRS)


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("Clients must poll.", "", "Consequences"),
        ("Accepted", "Maybe", "status"),
        ("- Synchronous calls\n", "", "option"),
        ("We will use a queue.", "A queue was discussed.", "We will"),
        ("40", "many", "numbers"),
    ],
)
def test_step2_finds_one_problem_each(lab, old, new, expected):
    problems = lab.lint_adr(lab.parse_adr(GOOD.replace(old, new, 1)))
    assert len(problems) == 1 and expected in problems[0]


def test_step2_missing_section_does_not_crash(lab):
    adr = lab.parse_adr("# ADR 1: Empty\n")
    assert len([p for p in lab.lint_adr(adr) if "missing" in p]) == 5


def test_step2_log(lab):
    def adr(number, status):
        return lab.parse_adr(GOOD.replace("ADR 7", f"ADR {number}").replace("Accepted", status))

    assert lab.lint_log([lab.parse_adr(t) for t in ADRS]) == []
    assert len(lab.lint_log([adr(1, "Accepted"), adr(1, "Accepted")])) == 1
    assert "not exist" in lab.lint_log([adr(1, "Superseded by ADR 9")])[0]
    assert len(lab.lint_log([adr(1, "Accepted"), adr(2, "Superseded by ADR 1")])) == 1
    assert len(lab.lint_log([adr(1, "Superseded by ADR 2"), adr(2, "Proposed")])) == 1


def test_step3_grounding(lab):
    document = "We will\nuse a Queue for\n  everything."
    assert lab.is_grounded(finding(lab, "use a queue for everything"), document)
    assert not lab.is_grounded(finding(lab, "use a topic"), document)
    assert not lab.is_grounded(finding(lab, "  "), document)  # "" is in every string


def test_step4_groups_by_passage_and_loses_nothing(lab):
    small = finding(lab, "a b", "minor", "small")
    other = finding(lab, "other", "major")
    big = finding(lab, "A  b", "blocker", "big")
    groups = lab.group_by_quote([("cost", small), ("cost", other), ("security", big)])
    assert [g.severity for g in groups] == ["blocker", "major"]
    assert groups[0].findings == [("security", big), ("cost", small)]
    assert groups[1].findings == [("cost", other)]


def test_step5_review_drops_invented_quotes(lab):
    real, fake = finding(lab), finding(lab, "Fraud stays below 1%")
    result = run(lab, lambda _: lab.Findings(findings=[real, fake]))
    assert [g.findings for g in result.groups] == [[("security", real), ("cost", real)]]
    assert (result.dropped, result.failed_lenses) == (2, [])


def test_step5_every_lens_sees_the_document(lab):
    llm = FakeLLM(lambda _: lab.Findings(findings=[]))
    asyncio.run(lab.review(llm, GOOD, {"security": "q1", "cost": "q2"}))
    prompts = sorted(r["messages"][0].content for r in llm.requests)
    assert len(prompts) == 2 and all("Clients must poll." in p for p in prompts)
    assert "q2" in prompts[0] and "q1" in prompts[1]


def test_step5_a_failed_lens_is_reported(lab):
    def script(messages):
        if "for cost only" in messages[0].content:
            return LLMResponse(stop_reason="refusal")
        return lab.Findings(findings=[finding(lab)])

    result = run(lab, script)
    assert result.failed_lenses == ["cost"] and len(result.groups) == 1


def test_step5_bugs_are_not_hidden(lab):
    with pytest.raises(ZeroDivisionError):
        run(lab, lambda _: ZeroDivisionError("a bug, not a bad answer"))


@pytest.mark.parametrize(
    ("severities", "failed", "lint", "expected"),
    [
        ([], [], [], "ready for people"),
        (["minor"], [], [], "ready for people"),
        (["minor", "major"], [], [], "revise"),
        ([], [], ["missing section: Context"], "revise"),
        ([], ["security"], [], "incomplete"),
        (["blocker"], ["security"], [], "blocked"),
    ],
)
def test_step6_verdict(lab, severities, failed, lint, expected):
    groups = [lab.Group(s, [("security", finding(lab, severity=s))]) for s in severities]
    assert lab.verdict(lab.Review(groups, 0, failed), lint) == expected
