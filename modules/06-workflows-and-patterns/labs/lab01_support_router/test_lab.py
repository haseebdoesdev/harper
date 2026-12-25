import pytest

from aiprep import FakeLLM, LLMResponse


@pytest.fixture
def refund_llm(lab):
    def build(order_id, *drafts):
        return FakeLLM(
            [
                lab.Triage(category="refund", confident=True),
                lab.RefundRequest(order_id=order_id, reason="broken"),
                *drafts,
            ]
        )

    return build


def test_triage_uses_the_model(lab):
    llm = FakeLLM([lab.Triage(category="account", confident=True)])
    assert lab.triage(llm, "I can't log in") == "account"
    assert "I can't log in" in llm.requests[0]["messages"][0].content


@pytest.mark.parametrize(
    "ticket", ["The lamp caught FIRE", "I am calling my lawyer", "She was injured"]
)
def test_urgent_tickets_skip_the_model(lab, ticket):
    assert lab.triage(FakeLLM([]), ticket) == "human"


def test_doubt_and_failure_go_to_a_human(lab):
    llm = FakeLLM(
        [
            lab.Triage(category="refund", confident=False),
            lab.Triage(category="other", confident=True),
            "not json",
            LLMResponse(stop_reason="refusal"),
        ]
    )
    assert [lab.triage(llm, "hm") for _ in range(4)] == ["human"] * 4


@pytest.mark.parametrize(
    ("order_id", "decision"),
    [("A-1042", "approve"), ("A-2077", "deny"), ("Z-1", "ask"), (None, "ask")],
)
def test_policy_is_code(lab, order_id, decision):
    assert lab.refund_decision(order_id)[0] == decision


def test_refund_happy_path(lab, refund_llm):
    out = lab.handle(refund_llm("A-1042", "We will refund 30.00 for A-1042."), "money back")
    assert (out.route, out.note) == ("refund", "approve")
    assert "30.00" in out.reply


def test_wrong_amount_is_retried_with_feedback(lab, refund_llm):
    llm = refund_llm("A-1042", "We refund 300.00 for A-1042.", "We refund 30.00 for A-1042.")
    assert "30.00" in lab.handle(llm, "money back").reply
    assert "30.0" in llm.requests[-1]["messages"][-1].content.split("rejected")[1]


def test_two_bad_drafts_go_to_a_human(lab, refund_llm):
    out = lab.handle(refund_llm("A-1042", "We refund 300.00.", "We refund 3.00."), "money back")
    assert out.route == "human" and out.reply == ""


def test_denied_refund_cannot_be_promised(lab, refund_llm):
    bad = "Good news, your refund was approved!"
    good = "Sorry, order A-2077 is past the 30-day window."
    out = lab.handle(refund_llm("A-2077", bad, good), "money back")
    assert (out.note, out.reply) == ("deny", good)


def test_truncated_answer_is_not_sent(lab):
    llm = FakeLLM(
        [
            lab.Triage(category="technical", confident=True),
            LLMResponse("1. Turn the", stop_reason="max_tokens"),
        ]
    )
    assert lab.handle(llm, "screen is blank").route == "human"


def test_each_route_gets_its_own_prompt(lab):
    systems = []
    for category in ("technical", "account"):
        llm = FakeLLM([lab.Triage(category=category, confident=True), "ok"])
        assert lab.handle(llm, "help").route == category
        systems.append(llm.requests[1]["system"])
    assert len(set(systems)) == 2


def test_score_router_separates_accuracy_from_coverage(lab):
    llm = FakeLLM(
        [
            lab.Triage(category="refund", confident=True),
            lab.Triage(category="technical", confident=True),
            lab.Triage(category="account", confident=False),
        ]
    )
    cases = [("a", "refund"), ("b", "account"), ("c", "account"), ("fire!", "human")]
    report = lab.score_router(llm, cases)
    assert (report.accuracy, report.automated) == (0.5, 0.5)
    assert report.confusion["account", "technical"] == 1
    assert lab.score_router(FakeLLM([]), []).accuracy == 0.0
