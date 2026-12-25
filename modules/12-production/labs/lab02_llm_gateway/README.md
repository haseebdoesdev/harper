# Lab 02: an LLM gateway

**Time:** 2.5 to 3 hours. **You need:** [lesson 2](../../lessons/02-reliability.md) and
[lesson 3](../../lessons/03-cost-and-latency.md).

You will build the piece that sits between your agents and the model providers. Every call goes through it.
It switches to a backup when a provider is down, reuses answers it already has, stops a tenant that has spent
its budget, and records what happened. To an agent it looks like any other model.

Hosted and open-source gateways exist, and [Module 14](../../../14-ai-architecture/README.md) discusses when
to buy one. Building a small one shows you what they do and what to ask of them.

Work in `starter.py`. Run the tests from the course root:

```bash
uv run pytest modules/12-production/labs/lab02_llm_gateway
```

Time is injected as a `clock` function, so the tests never sleep. Use `self._clock()`, not `time`.

## Step 1: which failures to route around

Write `is_transient(error)`. Return true for status 408, 409, 429 and anything from 500 up, and for connection
errors and timeouts. Return false for the rest.

The provider SDKs' connection errors do not inherit from Python's `ConnectionError`. Look for a class named
`APIConnectionError` among the error's ancestors (`type(error).__mro__`).

*Why:* a 400 means our request is wrong. Sending it to three providers gets three rejections and hides the bug.

*It works when* `-k is_transient` passes.

## Step 2: the circuit breaker

Write `allow`, `success` and `failure`.

- **Closed:** calls pass. `threshold` failures in a row open the circuit.
- **Open:** calls are refused until `cooldown` seconds have passed.
- **Half-open:** exactly **one** caller is allowed through. Success closes the circuit. Failure opens it for
  another full cooldown.

Use the lock. If ten threads arrive when the cooldown ends, nine must be refused.

*It works when* `-k breaker` passes.

## Step 3: the response cache

Write `key`, `get` and `put`.

- The key must cover everything that could change the answer: messages, system prompt, tool definitions,
  schema, `max_tokens` and tier. It also covers the tenant, so one customer never sees another's answer.
- `get` returns nothing for an expired entry. A hit has zero usage, because it cost nothing.
- `put` stores only responses that ended with `end_turn`, and evicts the least recently used entry when full.

*Why not store tool calls:* replaying "refund order A-17" is not a saving.

*It works when* `-k test_cache` passes.

## Step 4: the budget

Write `reserve` and `settle`. Before a call, reserve the most it could cost. Afterwards, replace the
reservation with the real cost.

*Why reserve:* you only know the cost afterwards. If you check the balance first and add the cost later,
twenty simultaneous calls all see the same healthy balance and all pass.

*It works when* `-k "budget_reserves or concurrent"` passes.

## Step 5: put it together

Write `Gateway.complete`. In order:

1. If caching is on, look for a hit and return it.
2. For each route in the tier: reserve budget, ask its breaker, then call.
3. On success: tell the breaker, settle the real cost, record it, store it if caching is on, return.
4. On a transient failure: tell the breaker, record it, try the next route.
5. On any other failure: record it and raise.
6. When no route is left, raise `AllRoutesFailed` from the last error.

Reserve **before** asking the breaker. If the circuit is half-open, `allow()` hands out its only probe, and a
budget refusal after that would lose the probe for good. Whatever happens, release what you reserved: `finally`
is the right tool.

There is no retry loop here, on purpose. The provider SDKs already retry twice. Adding another loop multiplies
the two together.

*It works when* the whole file passes. Then run the demo:

```bash
uv run python modules/12-production/labs/lab02_llm_gateway/solution.py
```

The primary provider is always down. Read the audit log: the first two calls try it, then the breaker opens,
and the third goes straight to the backup. Globex is denied before any call is made. Its request was tiny, but
the default `max_tokens` of 16,000 makes the worst case expensive. How would you fix that for a FAQ endpoint?

## Stretch goals

- **Real providers.** Build a tier from two providers whose keys you have, with prices from
  `aiprep/cost.py`. Put a wrong key in the first. Does it fail over? Should it?
- **Persistence.** Keep budgets in SQLite so that a restart does not reset them.
- **Routing.** Add a `route` step that sends easy requests to a cheap tier, and measure what it does to
  quality with the tools from [Module 10](../../../10-evals-and-observability/README.md).
- **Deadlines.** Accept a deadline and skip routes that have no time left.
