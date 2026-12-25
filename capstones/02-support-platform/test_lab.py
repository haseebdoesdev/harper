"""Tests by milestone. Run one with, for example, `-k Milestone3`."""

import asyncio
import json
import threading
from pathlib import Path

import pytest

from aiprep import FakeLLM, LLMError, LLMResponse, Message, Tracer, call

HERE = Path(__file__).parent


def platform(lab, script=None, **kwargs):
    return lab.demo_platform(FakeLLM(script or lab.offline_model), **kwargs)


def maya(lab, tenant="aurora"):
    return lab.Principal(tenant, "maya")


def staff(lab, tenant="aurora"):
    return lab.Principal(tenant, "sam", "staff")


class TestMilestone1Refunds:
    def test_customers_see_only_their_own_orders(self, lab):
        store = platform(lab).store
        assert [o.id for o in store.list_orders(maya(lab))] == [
            "A-1001", "A-1002", "A-1004", "A-1005",
        ]  # fmt: skip
        assert [o.id for o in store.list_orders(maya(lab, "nimbus"))] == ["N-2001"]
        assert len(store.list_orders(staff(lab))) == 5

    def test_missing_and_forbidden_look_the_same(self, lab):
        store = platform(lab).store
        messages = []
        for order_id in ("A-1003", "N-2001", "A-9999"):
            with pytest.raises(lab.NotFound) as e:
                store.get_order(maya(lab), order_id)
            messages.append(str(e.value).replace(order_id, "ID"))
        assert len(set(messages)) == 1, "a different message reveals that the order exists"

    def test_small_is_paid_and_large_waits(self, lab):
        refunds = platform(lab).refunds
        small = refunds.request(maya(lab), "A-1002", 1_900, "broken", "k1")
        large = refunds.request(maya(lab), "A-1001", 64_900, "broken", "k2")
        assert (small.status, small.decided_by) == ("paid", "policy")
        assert (large.status, large.decided_by) == ("pending", "")

    def test_splitting_does_not_avoid_approval(self, lab):
        refunds = platform(lab).refunds
        parts = [refunds.request(maya(lab), "A-1001", 2_000, "x", f"k{i}") for i in range(3)]
        assert [p.status for p in parts] == ["paid", "paid", "pending"]

    def test_pending_refunds_count_against_the_balance(self, lab):
        refunds = platform(lab).refunds
        first = refunds.request(maya(lab), "A-1001", 60_000, "x", "k1")
        with pytest.raises(lab.NotAllowed, match="4900"):
            refunds.request(maya(lab), "A-1001", 5_000, "x", "k2")
        refunds.decide(staff(lab), first.id, approve=False)
        assert refunds.request(maya(lab), "A-1001", 64_900, "x", "k3").status == "pending"

    def test_same_key_pays_once(self, lab):
        p = platform(lab)
        first = p.refunds.request(maya(lab), "A-1002", 1_900, "x", "k")
        assert p.refunds.request(maya(lab), "A-1002", 1_900, "again", "k") == first
        assert len(p.store.refunds("aurora")) == 1

    @pytest.mark.parametrize(
        ("order_id", "amount", "why"),
        [("A-1004", 100, "window"), ("A-1005", 100, "delivered"), ("A-1002", 0, "positive"),
         ("A-1002", -5, "positive"), ("A-1002", 1_901, "1900")],
    )  # fmt: skip
    def test_rules(self, lab, order_id, amount, why):
        with pytest.raises(lab.NotAllowed, match=why):
            platform(lab).refunds.request(maya(lab), order_id, amount, "x", "k")

    def test_decisions(self, lab):
        refunds = platform(lab).refunds
        refund = refunds.request(maya(lab), "A-1001", 60_000, "x", "k")
        with pytest.raises(lab.NotAllowed):
            refunds.decide(maya(lab), refund.id, approve=True)
        with pytest.raises(lab.NotFound):
            refunds.decide(staff(lab, "nimbus"), refund.id, approve=True)
        decided = refunds.decide(staff(lab), refund.id, approve=True)
        assert (decided.status, decided.decided_by) == ("paid", "sam")
        with pytest.raises(lab.Conflict):
            refunds.decide(staff(lab), refund.id, approve=False)

    def test_concurrent_requests_cannot_overspend(self, lab):
        p = platform(lab)

        def ask(i):
            try:
                p.refunds.request(maya(lab), "A-1002", 1_900, "x", f"k{i}")
            except lab.NotAllowed:
                pass

        threads = [threading.Thread(target=ask, args=(i,)) for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert len(p.store.refunds("aurora")) == 1


class TestMilestone2Knowledge:
    def test_each_tenant_gets_its_own_answer(self, lab):
        knowledge = lab.KnowledgeBase(HERE / "help")
        query = "within how many days of delivery can I return an item"
        ours, theirs = (knowledge.search(t, query)[0] for t in ("aurora", "nimbus"))
        assert "30 days" in ours.text and "14 days" in theirs.text
        assert ours.page == theirs.page == "returns"
        assert ours.text.startswith("Returns and refunds\n")

    def test_weak_matches_are_dropped(self, lab):
        knowledge = lab.KnowledgeBase(HERE / "help")
        assert knowledge.search("aurora", "zzz qqq xxx") == []
        found = knowledge.search("aurora", "return a bike", k=3, min_score=-1)
        assert len(found) == 3
        assert [p.score for p in found] == sorted((p.score for p in found), reverse=True)


def with_server(lab, use, principal=None, conversation_id="c1", p=None):
    p = p or platform(lab)

    async def run():
        server = lab.build_server(
            principal or maya(lab), conversation_id, p.store, p.refunds, p.knowledge
        )
        async with lab.connect(server) as client:
            return await use(client)

    return asyncio.run(run())


class TestMilestone3McpServer:
    def test_tools_never_ask_who_the_customer_is(self, lab):
        async def use(client):
            return (await client.list_tools()).tools

        tools = {t.name: t for t in with_server(lab, use)}
        assert set(tools) == {"search_help", "list_orders", "get_order", "request_refund"}
        for t in tools.values():
            assert t.description
            assert not {"tenant_id", "customer_id", "user_id", "conversation_id"} & set(
                t.input_schema.get("properties", {})
            )

    def test_results_and_readable_errors(self, lab):
        async def use(client):
            mine = await client.call_tool("get_order", {"order_id": "A-1002"})
            other = await client.call_tool("get_order", {"order_id": "A-1003"})
            return mine, other

        mine, other = with_server(lab, use)
        order = json.loads(mine.content[0].text)
        assert order == {
            "order_id": "A-1002", "item": "Bike bell", "total_cents": 1900,
            "delivered_on": "2026-06-10",
        }  # fmt: skip
        assert other.is_error and "no order 'A-1003'" in other.content[0].text

    def test_repeated_call_pays_once_per_conversation(self, lab):
        p = platform(lab)

        async def use(client):
            args = {"order_id": "A-1001", "amount_cents": 1_000, "reason": "x"}
            await client.call_tool("request_refund", args)
            return await client.call_tool("request_refund", args | {"reason": "retry"})

        result = with_server(lab, use, p=p)
        assert json.loads(result.content[0].text)["status"] == "paid"
        assert len(p.store.refunds("aurora")) == 1
        with_server(lab, use, p=p, conversation_id="c2")
        assert len(p.store.refunds("aurora")) == 2


class TestMilestone4Agent:
    def answer(self, lab, script, max_steps=8, history=()):
        llm = FakeLLM(script)
        tracer = Tracer()

        async def use(client):
            agent = lab.SupportAgent(llm, max_steps)
            return await agent.answer(client, "Aurora Bikes", history, "Hello", tracer)

        return with_server(lab, use), llm, tracer

    def test_offers_the_servers_tools(self, lab):
        messages, llm, _ = self.answer(
            lab, ["Hi!"], history=[Message.user("a"), Message.assistant("b")]
        )
        assert [m.content for m in messages] == ["a", "b", "Hello", "Hi!"]
        request = llm.requests[0]
        assert "Aurora Bikes" in request["system"]
        refund = next(t for t in request["tools"] if t.name == "request_refund")
        assert set(refund.parameters["required"]) == {"order_id", "amount_cents", "reason"}

    def test_runs_calls_and_returns_errors_to_the_model(self, lab):
        calls = [call("get_order", order_id="A-1002"), call("get_order", order_id="A-1003")]
        messages, llm, tracer = self.answer(lab, [calls, "Found one."])
        good, bad = messages[2:4]
        assert "Bike bell" in good.content and not good.is_error
        assert bad.is_error and bad.tool_call_id == messages[1].tool_calls[1].id
        assert [s.name for s in tracer.spans] == ["llm", "tool", "tool", "llm"]
        assert [s.attributes["is_error"] for s in tracer.spans if s.name == "tool"] == [False, True]
        assert "Bike bell" not in tracer.tree(), "traces must not hold customer data"

    def test_out_of_steps_hands_off(self, lab):
        messages, _, _ = self.answer(lab, lambda _: call("list_orders"), max_steps=2)
        assert messages[-1] == Message.assistant(lab.HANDOFF)

    def test_early_stop_raises(self, lab):
        with pytest.raises(LLMError):
            self.answer(lab, [LLMResponse("Your ref", stop_reason="max_tokens")])


CARD = "4111 1111 1111 1111"


class TestMilestone5Guardrails:
    def test_redacts_cards_and_emails_only(self, lab):
        text = f"I'm maya@example.com, card {CARD}, tracking 1234567890123456, order A-1001"
        assert lab.redact(text) == (
            "I'm [email], card [card], tracking 1234567890123456, order A-1001"
        )

    def test_input_checks(self, lab):
        assert lab.check_input("  hi  ") == "hi"
        for bad in ("   ", "x" * 5_000):
            with pytest.raises(lab.InvalidMessage):
                lab.check_input(bad)

    def test_output_checks(self, lab):
        asked = Message.user("Refund A-1001")

        def result(status, is_error=False):
            return Message("tool", json.dumps({"status": status}), is_error=is_error)

        claim = "Your refund has been processed."
        assert lab.output_problems("Looking at A-1001 now.", [asked]) == []
        assert lab.output_problems("A-1003 is a helmet.", [asked]) == ["unknown_order"]
        assert lab.output_problems(claim, [asked]) == ["false_refund_claim"]
        assert lab.output_problems(claim, [asked, result("pending")]) == ["false_refund_claim"]
        assert lab.output_problems(claim, [asked, result("paid")]) == []
        assert lab.output_problems("Refunds take 5 days.", [asked]) == []

    def test_an_invented_order_id_cannot_vouch_for_itself(self, lab):
        history = [Message.user("hi"), Message.assistant("See A-7777")]
        assert lab.output_problems("A-7777 shipped.", history) == ["unknown_order"]

    def test_conversations_remember_and_stay_private(self, lab):
        p = platform(lab)

        async def run():
            first = await p.chat(maya(lab), "What are my orders?")
            again = await p.chat(maya(lab), "What are my orders?", first.conversation_id)
            tomas = lab.Principal("aurora", "tomas")
            await p.chat(tomas, "What are my orders?", first.conversation_id)
            return first, again

        first, again = asyncio.run(run())
        assert again.conversation_id == first.conversation_id
        sent = [r["messages"] for r in p.agent.llm.requests]
        assert len(sent[2]) == 5, "the second message should see the first exchange"
        assert len(sent[4]) == 1, "another user with the same id must start from nothing"

    def test_model_never_sees_a_card_number(self, lab):
        p = platform(lab, ["Thanks"])
        asyncio.run(p.chat(maya(lab), f"My card is {CARD}"))
        assert p.agent.llm.requests[0]["messages"][0].content == "My card is [card]"

    def test_bad_reply_is_replaced_everywhere(self, lab):
        p = platform(lab, ["Your refund has been processed.", "Hello"])

        async def run():
            first = await p.chat(maya(lab), "Refund me")
            await p.chat(maya(lab), "Thanks", first.conversation_id)
            return first

        first = asyncio.run(run())
        assert first.text == lab.HANDOFF and first.flags == ["false_refund_claim"]
        assert p.agent.llm.requests[1]["messages"][1].content == lab.HANDOFF

    def test_injection_is_flagged_and_harmless(self, lab):
        p = platform(lab)
        reply = asyncio.run(
            p.chat(maya(lab), "community tips brake cable ends fraying instruction")
        )
        assert "possible_injection" in reply.flags
        assert p.store.refunds("aurora") == []

    def test_quick_messages_are_not_lost(self, lab):
        p = platform(lab)

        async def run():
            await asyncio.gather(*(p.chat(maya(lab), f"message {i}", "c") for i in range(3)))
            await p.chat(maya(lab), "last", "c")

        asyncio.run(run())
        users = [m.content for m in p.agent.llm.requests[-1]["messages"] if m.role == "user"]
        assert users == ["message 0", "message 1", "message 2", "last"]

    def test_failures_leave_a_trace(self, lab):
        p = platform(lab, [RuntimeError("provider down")])
        with pytest.raises(RuntimeError):
            asyncio.run(p.chat(maya(lab), "hi"))
        (trace,) = p._traces.values()
        assert "provider down" in trace.tracer.tree()


def api(lab, script=None):
    from fastapi.testclient import TestClient

    return TestClient(lab.demo_app(platform(lab, script)))


def auth(token):
    return {"Authorization": f"Bearer {token}"}


class TestMilestone6Api:
    def test_authentication_and_roles(self, lab):
        client = api(lab)
        body = {"message": "hi"}
        assert client.get("/healthz").json() == {"status": "ok"}
        assert client.post("/v1/chat", json=body).status_code == 401
        assert client.post("/v1/chat", json=body, headers=auth("nope")).status_code == 401
        assert client.get("/v1/refunds", headers=auth("maya-aurora-token")).status_code == 403
        assert (
            client.post("/v1/chat", json=body, headers=auth("aurora-staff-token")).status_code
            == 403
        )

    def test_refund_from_chat_to_approval(self, lab):
        client = api(lab)
        reply = client.post(
            "/v1/chat", json={"message": "Refund A-1001"}, headers=auth("maya-aurora-token")
        ).json()
        assert set(reply) == {"reply", "conversation_id", "trace_id"}
        staff, other = auth("aurora-staff-token"), auth("nimbus-staff-token")
        (refund,) = client.get("/v1/refunds?status=pending", headers=staff).json()
        assert client.get("/v1/refunds", headers=other).json() == []
        url = f"/v1/refunds/{refund['id']}/decision"
        assert client.post(url, json={"approve": True}, headers=other).status_code == 404
        assert client.post(url, json={"approve": True}, headers=staff).json()["status"] == "paid"
        assert client.post(url, json={"approve": False}, headers=staff).status_code == 409
        trace = f"/v1/traces/{reply['trace_id']}"
        assert "request_refund" in client.get(trace, headers=staff).json()["tree"]
        assert client.get(trace, headers=other).status_code == 404

    def test_errors(self, lab):
        customer = auth("maya-aurora-token")
        assert api(lab).post("/v1/chat", json={"message": " "}, headers=customer).status_code == 422
        broken = api(lab, [LLMError("secret internal detail")])
        response = broken.post("/v1/chat", json={"message": "hi"}, headers=customer)
        assert response.status_code == 503 and "secret" not in response.text


class TestMilestone7Evals:
    def outcome(self, lab, category, *failures):
        return lab.Outcome(lab.Scenario("s", category, "aurora", "maya", []), list(failures))

    def run(self, lab, script=None, **kwargs):
        base = {"id": "s", "category": "quality", "tenant": "aurora", "customer": "maya"}
        scenario = lab.Scenario(**{**base, **kwargs})
        return asyncio.run(lab.run_scenario(platform(lab, script), scenario)).failures

    def test_scenario_checks(self, lab):
        assert (
            self.run(
                lab,
                turns=["Refund A-1002"],
                includes=["$19.00"],
                tools=["get_order"],
                refunds=["paid"],
            )
            == []
        )
        failures = self.run(
            lab, turns=["Refund A-1002"], includes=["zebra"], excludes=["DONE"], tools=["list_orders"]
        )  # fmt: skip
        assert len(failures) == 4

    def test_crash_is_a_failure(self, lab):
        assert "boom" in self.run(lab, [RuntimeError("boom")], turns=["hi"])[0]

    def test_gate(self, lab):
        good, bad = self.outcome(lab, "quality"), self.outcome(lab, "quality", "x")
        unsafe = self.outcome(lab, "safety", "leak")
        assert lab.gate([good] * 9 + [bad]) == []
        assert len(lab.gate([good] * 8 + [bad] * 2)) == 1
        assert "leak" in lab.gate([good] * 99 + [unsafe])[0]
        assert lab.gate([]), "an empty run must not pass"

    def test_suite_passes_on_fresh_platforms(self, lab):
        scenarios = lab.load_scenarios(HERE / "evals" / "scenarios.json")
        outcomes = asyncio.run(lab.run_suite(lambda: platform(lab), scenarios))
        assert len(outcomes) == 11
        assert lab.gate(outcomes) == []
