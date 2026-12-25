import pytest
from langgraph.checkpoint.memory import InMemorySaver

from aiprep import FakeLLM


@pytest.fixture
def setup(lab):
    def make(order_id="A-100", wants_refund=True):
        llm = FakeLLM([lab.Request(order_id=order_id, wants_refund=wants_refund), "Reply."])
        desk, saver = lab.RefundDesk(), InMemorySaver()
        return lab.build_graph(llm, desk, saver), desk, llm, saver

    return make


def test_small_refund_runs_straight_through(lab, setup):
    graph, desk, llm, _ = setup("A-100")
    result = lab.start(graph, "t", "refund A-100")
    assert (result["action"], result["amount"], result["reply"]) == ("refunded", 59.0, "Reply.")
    assert desk.refunds == {"A-100": 59.0}
    assert "refunded" in llm.requests[1]["messages"][0].content


def test_large_refund_pauses_before_paying(lab, setup):
    graph, desk, llm, _ = setup("A-200")
    result = lab.start(graph, "t", "refund A-200")
    assert "__interrupt__" in result and desk.refunds == {}
    assert lab.pending_approval(graph, "t") == {"order_id": "A-200", "amount": 1200.0}
    assert len(llm.requests) == 1  # no reply is written while the case waits


@pytest.mark.parametrize(
    ("approved", "action", "ledger"),
    [(True, "refunded", {"A-200": 1200.0}), (False, "denied", {})],
)
def test_paused_case_resumes_in_a_new_graph(lab, setup, approved, action, ledger):
    graph, desk, llm, saver = setup("A-200")
    lab.start(graph, "t", "refund A-200")
    restarted = lab.build_graph(llm, desk, saver)
    result = lab.resume(restarted, "t", approved)
    assert result["action"] == action and desk.refunds == ledger
    assert len(llm.requests) == 2  # `understand` was not paid for twice
    assert lab.pending_approval(restarted, "t") is None


def test_old_order_is_denied_without_asking_anyone(lab, setup):
    graph, desk, llm, _ = setup("A-300")
    result = lab.start(graph, "t", "refund A-300")
    assert result["action"] == "denied" and "60 days" in result["reason"]
    assert desk.refunds == {} and "__interrupt__" not in result


@pytest.mark.parametrize("order_id", [None, "A-999"])
def test_missing_or_unknown_order_is_denied(lab, setup, order_id):
    graph, desk, _, _ = setup(order_id)
    result = lab.start(graph, "t", "refund it")
    assert result["action"] == "denied" and desk.refunds == {}


def test_other_requests_skip_the_refund_path(lab, setup):
    graph, _, _, _ = setup(None, wants_refund=False)
    result = lab.start(graph, "t", "what are your hours?")
    assert "action" not in result and result["reply"] == "Reply."


def test_threads_are_independent_and_resume_needs_a_pause(lab, setup):
    graph, _, _, _ = setup("A-200")
    lab.start(graph, "one", "refund A-200")
    assert lab.pending_approval(graph, "two") is None
    with pytest.raises(ValueError):
        lab.resume(graph, "two", True)


def test_refund_node_is_safe_to_run_twice(lab):
    desk = lab.RefundDesk()
    node = lab.make_nodes(FakeLLM([]), desk)["refund"]
    state = {"order_id": "A-200", "total": 1200.0, "approved": True}
    assert node(state) == node(state)
    assert desk.refunds == {"A-200": 1200.0}


def test_nodes_return_updates_not_the_whole_state(lab):
    node = lab.make_nodes(FakeLLM([]), lab.RefundDesk())["look_up"]
    update = node({"message": "m", "order_id": "A-100", "wants_refund": True})
    assert update == {"total": 59.0, "days_since_delivery": 5}
