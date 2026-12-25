from concurrent.futures import ThreadPoolExecutor

import pytest
from pydantic import BaseModel

from aiprep import Agent, FakeLLM, LLMResponse, Message, Usage, call, tool
from aiprep.cost import Price

PRICE = Price(input=1.0, output=10.0, cached_input=0.1)


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class StatusError(Exception):
    def __init__(self, status_code):
        super().__init__(str(status_code))
        self.status_code = status_code


def down(_):
    return StatusError(529)


def gateway(lab, *llms, limits=None, clock=None, threshold=3, **kwargs):
    clock = clock or Clock()
    routes = [
        lab.Route(f"r{i}", llm, PRICE, lab.CircuitBreaker(threshold, 30.0, clock))
        for i, llm in enumerate(llms, 1)
    ]
    budget = lab.Budget(limits or {"acme": 100.0, "globex": 100.0})
    return lab.Gateway({"standard": routes}, budget, clock=clock, **kwargs)


# Step 1


def test_is_transient(lab):
    for status in (408, 429, 500, 503, 529):
        assert lab.is_transient(StatusError(status)), status
    for status in (400, 401, 403, 404, 422):
        assert not lab.is_transient(StatusError(status)), status
    assert lab.is_transient(ConnectionResetError())
    assert lab.is_transient(TimeoutError())
    assert not lab.is_transient(KeyError("bug"))


def test_is_transient_understands_the_sdks(lab):
    import anthropic
    import httpx2
    import openai

    request = httpx2.Request("POST", "https://example.com")
    assert lab.is_transient(anthropic.APITimeoutError(request))
    assert lab.is_transient(anthropic.APIConnectionError(request=request))
    assert lab.is_transient(openai.APITimeoutError(request))


# Step 2


def test_breaker_opens_after_consecutive_failures(lab):
    b = lab.CircuitBreaker(threshold=2, cooldown=30, clock=Clock())
    b.failure()
    b.success()
    b.failure()
    assert b.allow(), "a success in between resets the count"
    b.failure()
    assert not b.allow()


def test_breaker_lets_exactly_one_probe_through(lab):
    clock = Clock()
    b = lab.CircuitBreaker(threshold=1, cooldown=30, clock=clock)
    b.failure()
    clock.now += 29
    assert not b.allow()
    clock.now += 1
    assert [b.allow(), b.allow()] == [True, False]
    b.failure()
    clock.now += 29
    assert not b.allow(), "a failed probe restarts the cooldown"
    clock.now += 1
    assert b.allow()
    b.success()
    assert [b.allow(), b.allow()] == [True, True]


# Step 3


def test_cache_key_covers_everything_that_matters(lab):
    class A(BaseModel):
        x: int

    @tool
    def t(a: int) -> int:
        """T."""
        return a

    base = {
        "tenant": "acme",
        "tier": "standard",
        "messages": [Message.user("hi")],
        "system": "",
        "tools": [],
        "schema": None,
        "max_tokens": 10,
    }
    changes = [
        {"tenant": "globex"},
        {"tier": "cheap"},
        {"messages": [Message.user("hi!")]},
        {"messages": [Message.assistant("hi")]},
        {"system": "s"},
        {"tools": [t]},
        {"schema": A},
        {"max_tokens": 11},
    ]
    keys = [lab.ResponseCache.key(**base | c) for c in changes]
    assert len({lab.ResponseCache.key(**base), *keys}) == len(changes) + 1
    assert lab.ResponseCache.key(**base) == lab.ResponseCache.key(**base)


def test_cache_expiry_and_eviction(lab):
    clock = Clock()
    cache = lab.ResponseCache(ttl=60, max_entries=2, clock=clock)
    for k in "ab":
        cache.put(k, LLMResponse(k, usage=Usage(5, 5)))
    assert cache.get("a").text == "a"
    assert cache.get("a").usage == Usage(), "a hit used no tokens"
    cache.put("c", LLMResponse("c"))
    assert cache.get("b") is None, "b was least recently used"
    assert cache.get("a") and cache.get("c")
    clock.now += 60
    assert cache.get("a") is None


def test_cache_refuses_tool_calls_and_partial_answers(lab):
    cache = lab.ResponseCache()
    cache.put("t", LLMResponse(tool_calls=[call("pay")], stop_reason="tool_use"))
    cache.put("m", LLMResponse("half", stop_reason="max_tokens"))
    assert cache.get("t") is None and cache.get("m") is None


# Step 4


def test_budget_reserves_and_settles(lab):
    b = lab.Budget({"acme": 1.0})
    b.reserve("acme", 0.8)
    with pytest.raises(lab.BudgetExceeded):
        b.reserve("acme", 0.8)
    b.settle("acme", reserved=0.8, actual=0.1)
    assert b.used("acme") == pytest.approx(0.1)
    b.reserve("acme", 0.8)
    with pytest.raises(lab.BudgetExceeded):
        b.reserve("stranger", 0.01)


def test_concurrent_calls_cannot_overspend(lab):
    b = lab.Budget({"acme": 1.0})

    def attempt(_):
        try:
            b.reserve("acme", 0.3)
            return True
        except lab.BudgetExceeded:
            return False

    with ThreadPoolExecutor(20) as pool:
        assert sum(pool.map(attempt, range(100))) == 3


# Step 5


def test_failover_and_the_audit_log(lab):
    g = gateway(lab, FakeLLM(down), FakeLLM(["hello"]))
    assert g.client("acme").complete("hi").text == "hello"
    assert [(r.route, r.outcome) for r in g.records] == [("r1", "StatusError"), ("r2", "ok")]
    assert g.records[0].cost_usd == 0 < g.records[1].cost_usd
    assert g.budget.used("acme") == pytest.approx(g.records[1].cost_usd)


def test_open_circuit_is_skipped_then_probed(lab):
    clock = Clock()
    replies = iter([StatusError(500), StatusError(500), "recovered"])
    first = FakeLLM(lambda _: next(replies))
    g = gateway(lab, first, FakeLLM(lambda _: "backup"), clock=clock, threshold=2)
    c = g.client("acme")
    assert [c.complete("x").text for _ in range(4)] == ["backup"] * 4
    assert len(first.requests) == 2, "an open circuit must not be called"
    clock.now += 30
    assert c.complete("x").text == "recovered"


def test_our_own_bugs_are_not_hidden(lab):
    backup = FakeLLM(["never"])
    g = gateway(lab, FakeLLM(lambda _: StatusError(400)), backup, threshold=1)
    for _ in range(2):
        with pytest.raises(StatusError):
            g.client("acme").complete("x")
    assert backup.requests == []
    assert g.budget.used("acme") == 0


def test_all_routes_failed(lab):
    g = gateway(lab, FakeLLM(down), FakeLLM(down))
    with pytest.raises(lab.AllRoutesFailed) as e:
        g.client("acme").complete("x")
    assert isinstance(e.value.__cause__, StatusError)
    assert g.budget.used("acme") == 0, "failed calls must release their reservation"


def test_budget_is_checked_before_the_call(lab):
    llm = FakeLLM(["x"])
    g = gateway(lab, llm, limits={"acme": 0.05})
    with pytest.raises(lab.BudgetExceeded):
        g.client("acme").complete("hi")  # worst case: 16,000 tokens out at $10/M = $0.16
    assert llm.requests == []
    assert g.client("acme").complete("hi", max_tokens=100).text == "x"


def test_a_budget_refusal_does_not_use_up_the_probe(lab):
    clock = Clock()
    replies = iter([StatusError(500), "recovered"])
    g = gateway(lab, FakeLLM(lambda _: next(replies)), clock=clock, threshold=1)
    with pytest.raises(lab.AllRoutesFailed):
        g.client("acme").complete("x")
    clock.now += 30
    with pytest.raises(lab.BudgetExceeded):
        g.client("stranger").complete("x")
    assert g.client("acme").complete("x").text == "recovered"


def test_caching_is_opt_in_and_per_tenant(lab):
    counter = iter(range(100))
    g = gateway(lab, FakeLLM(lambda _: f"answer {next(counter)}"))
    plain, cached = g.client("acme"), g.client("acme", cache=True)
    assert plain.complete("q").text != plain.complete("q").text
    assert cached.complete("q").text == cached.complete("q").text
    assert g.records[-1].outcome == "cache_hit"
    assert g.client("globex", cache=True).complete("q").text != cached.complete("q").text


def test_an_agent_runs_through_the_gateway(lab):
    @tool
    def add(a: int, b: int) -> int:
        """Add."""
        return a + b

    g = gateway(lab, FakeLLM([call("add", a=2, b=3), "5"]))
    assert Agent(g.client("acme"), tools=[add]).run("2+3?").text == "5"
    assert len(g.records) == 2
    with pytest.raises(ValueError):
        g.client("acme", tier="nope")
