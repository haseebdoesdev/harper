import pytest
from pydantic_ai import UsageLimitExceeded
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.models.test import TestModel


def refund(order_id, amount):
    return ("issue_refund", {"order_id": order_id, "amount": amount})


def decide(order_id, action, amount=0.0):
    args = {"order_id": order_id, "action": action, "amount": amount, "message": "done"}
    return ("final_result", args)


def run(lab, script, approve=lambda *_: False):
    """Replay `script`, returning the decision, the desk and what the model was sent."""
    turns, sent = iter(script), []

    def respond(messages, info):
        sent.append(messages[-1])
        name, args = next(turns)
        return ModelResponse(parts=[ToolCallPart(name, args)])

    desk = lab.RefundDesk()
    return lab.handle("Refund please", desk, FunctionModel(respond), approve), desk, sent


def test_small_refund_needs_no_approval(lab):
    asked = []
    script = [
        ("get_order", {"order_id": "A-100"}),
        refund("A-100", 59),
        decide("A-100", "refunded", 59),
    ]
    result, desk, sent = run(lab, script, approve=lambda *a: asked.append(a) or True)
    assert isinstance(result, lab.Decision) and result.action == "refunded"
    assert desk.refunds == {"A-100": 59} and asked == []
    assert "headphones" in str(sent[1])


def test_large_refund_waits_for_approval(lab):
    asked = []
    script = [refund("A-200", 1200), decide("A-200", "refunded", 1200)]
    _, desk, _ = run(lab, script, approve=lambda *a: asked.append(a) or True)
    assert asked == [("issue_refund", {"order_id": "A-200", "amount": 1200})]
    assert desk.refunds == {"A-200": 1200}


def test_rejected_refund_moves_no_money_and_tells_the_model(lab):
    result, desk, sent = run(lab, [refund("A-200", 1200), decide("A-200", "denied")])
    assert result.action == "denied" and desk.refunds == {}
    assert "declined" in str(sent[1])


def test_wrong_order_number_can_be_corrected(lab):
    script = [
        ("get_order", {"order_id": "A100"}),
        ("get_order", {"order_id": "A-300"}),
        decide("A-300", "denied"),
    ]
    result, _, sent = run(lab, script)
    assert result.action == "denied" and "no order 'A100'" in str(sent[1])


def test_broken_rule_is_an_answer_not_a_retry(lab):
    script = [refund("A-300", 35), decide("A-300", "denied")]
    _, desk, sent = run(lab, script)
    part = sent[1].parts[0]
    assert desk.refunds == {}
    assert part.part_kind == "tool-return" and "30-day window" in part.content


def test_false_claim_of_a_refund_is_sent_back(lab):
    script = [decide("A-100", "refunded", 59), decide("A-100", "denied")]
    result, desk, sent = run(lab, script)
    assert result.action == "denied" and desk.refunds == {}
    assert "ledger" in str(sent[1])


def test_runaway_agent_hits_the_usage_limit(lab):
    def respond(messages, info):
        return ModelResponse(parts=[ToolCallPart("get_order", {"order_id": "A-100"})])

    with pytest.raises(UsageLimitExceeded):
        lab.handle("x", lab.RefundDesk(), FunctionModel(respond), lambda *_: False)


def test_model_sees_documented_tools(lab):
    model = TestModel(
        call_tools=[],
        custom_output_args={
            "order_id": "A-100",
            "action": "denied",
            "amount": 0,
            "message": "no",
        },
    )
    lab.handle("x", lab.RefundDesk(), model, lambda *_: False)
    tools = {t.name: t for t in model.last_model_request_parameters.function_tools}
    assert set(tools) == {"get_order", "issue_refund"}
    properties = tools["issue_refund"].parameters_json_schema["properties"]
    assert set(properties) == {"order_id", "amount"}  # ctx is not shown to the model
    assert "description" in properties["amount"]
