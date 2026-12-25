"""One place every model call goes through: failover, caching, budgets and an audit trail.

uv run python modules/12-production/labs/lab02_llm_gateway/solution.py
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from typing import Any

from pydantic import BaseModel

from aiprep import LLM, Agent, FakeLLM, LLMResponse, Message, Tool, Usage, call, get_llm, tool
from aiprep.cost import Price, cost_usd
from aiprep.llm import as_messages, strict_schema

Clock = Callable[[], float]


class BudgetExceeded(RuntimeError):
    """The tenant cannot afford this call."""


class AllRoutesFailed(RuntimeError):
    """Every route in the tier was unavailable."""


# --- Step 1: which failures are worth trying elsewhere ----------------------------------


def is_transient(error: Exception) -> bool:
    """Would the same request plausibly work on another provider, or later?

    Rate limits, timeouts, connection errors and 5xx: yes. A malformed request or a bad key
    is our bug, and hiding it behind a fallback would only make it harder to find.
    """
    status = getattr(error, "status_code", None)
    if status is not None:
        return status in (408, 409, 429) or status >= 500
    # The SDKs' own connection errors do not inherit from the built-in ones.
    names = {c.__name__ for c in type(error).__mro__}
    return isinstance(error, ConnectionError | TimeoutError) or "APIConnectionError" in names


# --- Step 2: stop calling a provider that is down ----------------------------------------


class CircuitBreaker:
    """closed (normal) -> open (refuse) -> half-open (let one probe through) -> closed.

    Opens after `threshold` consecutive failures. After `cooldown` seconds one caller is
    allowed through; its result decides whether the circuit closes or opens again.
    """

    def __init__(self, threshold: int = 3, cooldown: float = 30.0, clock: Clock = time.monotonic):
        self.threshold = threshold
        self.cooldown = cooldown
        self._clock = clock
        self._lock = threading.Lock()
        self._failures = 0
        self._opened_at: float | None = None
        self._probing = False

    def allow(self) -> bool:
        with self._lock:
            if self._opened_at is None:
                return True
            if self._probing or self._clock() - self._opened_at < self.cooldown:
                return False
            self._probing = True
            return True

    def success(self) -> None:
        with self._lock:
            self._failures, self._opened_at, self._probing = 0, None, False

    def failure(self) -> None:
        with self._lock:
            self._failures += 1
            if self._probing or self._failures >= self.threshold:
                self._opened_at = self._clock()
            self._probing = False


# --- Step 3: do not pay twice for the same answer ----------------------------------------


class ResponseCache:
    """Exact-match cache with a time limit and a size limit (least recently used goes first)."""

    def __init__(self, ttl: float = 300.0, max_entries: int = 1_000, clock: Clock = time.monotonic):
        self.ttl = ttl
        self.max_entries = max_entries
        self._clock = clock
        self._lock = threading.Lock()
        self._entries: OrderedDict[str, tuple[float, LLMResponse]] = OrderedDict()

    @staticmethod
    def key(
        tenant: str,
        tier: str,
        messages: Sequence[Message],
        system: str,
        tools: Sequence[Tool],
        schema: type[BaseModel] | None,
        max_tokens: int,
    ) -> str:
        """Everything that can change the answer, plus the tenant so nothing leaks across."""
        request = {
            "tenant": tenant,
            "tier": tier,
            "system": system,
            "messages": [
                [m.role, m.content, [[c.name, c.args] for c in m.tool_calls], m.is_error]
                for m in messages
            ],
            "tools": [[t.name, t.description, t.parameters] for t in tools],
            "schema": strict_schema(schema) if schema else None,
            "max_tokens": max_tokens,
        }
        return hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()

    def get(self, key: str) -> LLMResponse | None:
        with self._lock:
            stored_at, response = self._entries.get(key, (0.0, None))
            if response is None:
                return None
            if self._clock() - stored_at >= self.ttl:
                del self._entries[key]
                return None
            self._entries.move_to_end(key)
            # A hit costs nothing, and callers must not be able to edit the stored copy.
            return replace(response, usage=Usage(), tool_calls=[])

    def put(self, key: str, response: LLMResponse) -> None:
        """Store finished text answers only: a replayed tool call is a replayed action."""
        if response.stop_reason != "end_turn":
            return
        with self._lock:
            self._entries[key] = (self._clock(), response)
            self._entries.move_to_end(key)
            while len(self._entries) > self.max_entries:
                self._entries.popitem(last=False)


# --- Step 4: nobody spends more than their share -----------------------------------------


class Budget:
    """A spending limit per tenant.

    Reserving the worst case before the call and settling the real cost after it keeps
    concurrent calls from all passing the check and overspending together.
    """

    def __init__(self, limits_usd: Mapping[str, float]):
        self._limits = dict(limits_usd)
        self._lock = threading.Lock()
        self._used: dict[str, float] = {}

    def used(self, tenant: str) -> float:
        with self._lock:
            return self._used.get(tenant, 0.0)

    def reserve(self, tenant: str, amount: float) -> None:
        with self._lock:
            used = self._used.get(tenant, 0.0)
            limit = self._limits.get(tenant, 0.0)  # unknown tenants get nothing
            if used + amount > limit:
                raise BudgetExceeded(
                    f"{tenant}: ${used:.4f} used, ${amount:.4f} needed, limit ${limit:.2f}"
                )
            self._used[tenant] = used + amount

    def settle(self, tenant: str, reserved: float, actual: float) -> None:
        with self._lock:
            self._used[tenant] += actual - reserved


# --- Step 5: put it together --------------------------------------------------------------


@dataclass
class Route:
    """A model we can send a request to."""

    name: str
    llm: LLM
    price: Price
    breaker: CircuitBreaker = field(default_factory=CircuitBreaker)

    def cost(self, usage: Usage) -> float:
        return cost_usd(self.name, usage, {self.name: self.price})


@dataclass(frozen=True)
class CallRecord:
    """One line of the audit log."""

    tenant: str
    tier: str
    route: str
    outcome: str  # "ok", "cache_hit", or the name of the exception
    cost_usd: float
    latency_ms: float


def worst_case(messages: Sequence[Message], system: str, max_tokens: int) -> Usage:
    """An upper estimate of a call's tokens: ~3 characters per token in, `max_tokens` out."""
    characters = len(system) + sum(len(m.content) for m in messages)
    return Usage(input_tokens=characters // 3 + 1, output_tokens=max_tokens)


class Gateway:
    def __init__(
        self,
        tiers: Mapping[str, Sequence[Route]],
        budget: Budget,
        cache: ResponseCache | None = None,
        clock: Clock = time.monotonic,
    ):
        self.tiers = {name: list(routes) for name, routes in tiers.items()}
        self.budget = budget
        self.cache = cache or ResponseCache()
        self.records: list[CallRecord] = []
        self._clock = clock

    def client(self, tenant: str, tier: str = "standard", *, cache: bool = False) -> GatewayLLM:
        """An ordinary `LLM`, so agents need no changes to go through the gateway."""
        if tier not in self.tiers:
            raise ValueError(f"unknown tier {tier!r}: use one of {', '.join(self.tiers)}")
        return GatewayLLM(self, tenant, tier, cache)

    def complete(
        self,
        tenant: str,
        tier: str,
        messages: Sequence[Message],
        *,
        use_cache: bool = False,
        system: str = "",
        tools: Sequence[Tool] = (),
        schema: type[BaseModel] | None = None,
        max_tokens: int = 16_000,
    ) -> LLMResponse:
        key = ""
        if use_cache:
            key = self.cache.key(tenant, tier, messages, system, tools, schema, max_tokens)
            if hit := self.cache.get(key):
                self._record(tenant, tier, "cache", "cache_hit", 0.0, self._clock())
                return hit

        last_error: Exception | None = None
        for route in self.tiers[tier]:
            reserved = route.cost(worst_case(messages, system, max_tokens))
            # Reserve before asking the breaker: `allow` may hand out its only probe.
            self.budget.reserve(tenant, reserved)
            actual = 0.0
            try:
                if not route.breaker.allow():
                    continue
                started = self._clock()
                try:
                    response = route.llm.complete(
                        messages, system=system, tools=tools, schema=schema, max_tokens=max_tokens
                    )
                except Exception as e:
                    self._record(tenant, tier, route.name, type(e).__name__, 0.0, started)
                    if not is_transient(e):
                        route.breaker.success()  # it answered; the request was the problem
                        raise
                    route.breaker.failure()
                    last_error = e
                    continue
                route.breaker.success()
                actual = route.cost(response.usage)
                self._record(tenant, tier, route.name, "ok", actual, started)
            finally:
                self.budget.settle(tenant, reserved, actual)
            if use_cache:
                self.cache.put(key, response)
            return response
        raise AllRoutesFailed(f"no route available in tier {tier!r}") from last_error

    def _record(
        self, tenant: str, tier: str, route: str, outcome: str, cost: float, started: float
    ) -> None:
        ms = (self._clock() - started) * 1000
        self.records.append(CallRecord(tenant, tier, route, outcome, cost, ms))


class GatewayLLM(LLM):
    """The gateway, seen by one tenant at one tier."""

    def __init__(self, gateway: Gateway, tenant: str, tier: str, cache: bool):
        self.model = f"gateway/{tier}"
        self._gateway = gateway
        self._tenant = tenant
        self._tier = tier
        self._cache = cache

    def complete(
        self, messages, *, system="", tools=(), schema=None, max_tokens=16_000
    ) -> LLMResponse:
        return self._gateway.complete(
            self._tenant,
            self._tier,
            as_messages(messages),
            use_cache=self._cache,
            system=system,
            tools=tools,
            schema=schema,
            max_tokens=max_tokens,
        )


class Overloaded(Exception):
    """Looks like the provider SDKs' error for an overloaded service."""

    status_code = 529


def main() -> None:
    @tool
    def order_status(order_id: str) -> str:
        """Look up an order."""
        return f"{order_id} shipped"

    def broken(_: Any) -> Exception:
        return Overloaded("overloaded")

    def scripted(messages: list[Message]) -> Any:
        if messages[-1].role == "user" and "order" in messages[-1].content:
            return call("order_status", order_id="A-17")
        return "Order A-17 has shipped." if messages[-1].role == "tool" else "We open at 9."

    # Illustrative prices. The primary is always down, so every answer comes from the backup.
    primary = Route("primary", FakeLLM(broken), Price(4.0, 20.0, 0.2), CircuitBreaker(2))
    backup = Route("backup", get_llm(fallback=scripted), Price(2.0, 10.0, 0.1))
    gateway = Gateway({"standard": [primary, backup]}, Budget({"acme": 2.0, "globex": 0.01}))

    agent = Agent(gateway.client("acme"), tools=[order_status])
    print("agent :", agent.run("Where is order A-17?").text)

    faq = gateway.client("acme", cache=True)
    for _ in range(2):
        print("faq   :", faq.complete("When do you open?").text)
    try:
        gateway.client("globex").complete("When do you open?")
    except BudgetExceeded as e:
        print("denied:", e)

    print("\naudit log")
    for record in gateway.records:
        print("  ", json.dumps(asdict(record) | {"latency_ms": round(record.latency_ms, 1)}))
    print(f"\nacme spent ${gateway.budget.used('acme'):.6f}")


if __name__ == "__main__":
    main()
