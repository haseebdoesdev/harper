import asyncio
import json

from agents import SQLiteSession

HANDOFF = ("transfer_to_refunds", {})


def decision(lab, order_id, action, amount=0.0):
    return lab.Decision(order_id=order_id, action=action, amount=amount, message="done")


def refund(order_id, amount):
    return ("issue_refund", {"order_id": order_id, "amount": amount})


def run(lab, script, message="Refund A-100", approve=lambda *_: False, **kwargs):
    model, desk = lab.ScriptedModel(script), lab.RefundDesk()
    return asyncio.run(lab.handle(message, desk, model, approve, **kwargs)), desk, model


def outputs(model):
    """Tool results the model was shown on its last turn."""
    return [str(i["output"]) for i in model.requests[-1]["input"] if "output" in i]


def test_small_refund_needs_no_approval(lab):
    asked = []
    script = [
        HANDOFF,
        ("get_order", {"order_id": "A-100"}),
        refund("A-100", 59),
        decision(lab, "A-100", "refunded", 59),
    ]
    result, desk, model = run(lab, script, approve=lambda *a: asked.append(a) or True)
    assert result == decision(lab, "A-100", "refunded", 59)
    assert desk.refunds == {"A-100": 59} and asked == []
    assert "headphones" in "".join(outputs(model))


def test_handoff_switches_instructions_and_tools(lab):
    _, _, model = run(lab, [HANDOFF, decision(lab, "A-300", "denied")])
    triage, refunds = model.requests
    assert triage["tools"] == ["transfer_to_refunds"]
    assert refunds["tools"] == ["get_order", "issue_refund"]
    assert "refund desk" in refunds["system"] and "refund desk" not in triage["system"]


def test_large_refund_waits_for_approval(lab):
    seen = []

    def approve(tool, arguments):
        seen.append((tool, json.loads(arguments)))
        return True

    script = [HANDOFF, refund("A-200", 1200), decision(lab, "A-200", "refunded", 1200)]
    _, desk, _ = run(lab, script, approve=approve)
    assert seen == [("issue_refund", {"order_id": "A-200", "amount": 1200})]
    assert desk.refunds == {"A-200": 1200}


def test_rejected_refund_moves_no_money_and_tells_the_model(lab):
    script = [HANDOFF, refund("A-200", 1200), decision(lab, "A-200", "denied")]
    result, desk, model = run(lab, script)
    assert result.action == "denied" and desk.refunds == {}
    assert "declined" in outputs(model)[-1]


def test_business_rule_errors_go_back_to_the_model(lab):
    script = [HANDOFF, refund("A-300", 35), decision(lab, "A-300", "denied")]
    _, desk, model = run(lab, script)
    assert desk.refunds == {} and "30-day window" in outputs(model)[-1]


def test_guardrail_blocks_before_any_model_call(lab):
    result, _, model = run(lab, [], message="Refund to 4111 1111 1111 1111 please")
    assert "card number" in result and model.requests == []


def test_session_remembers_earlier_messages(lab):
    async def chat():
        model, desk = lab.ScriptedModel(["Hello Sam", "You are Sam"]), lab.RefundDesk()
        session = SQLiteSession("s1")
        for text in ("I am Sam", "Who am I?"):
            await lab.handle(text, desk, model, lambda *_: False, session=session)
        session.close()
        return model

    model = asyncio.run(chat())
    assert "I am Sam" in str(model.requests[1]["input"])
