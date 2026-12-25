"""Estimate what a call costs."""

from __future__ import annotations

from dataclasses import dataclass

from aiprep.types import Usage


@dataclass(frozen=True)
class Price:
    """US dollars per million tokens."""

    input: float
    output: float
    cached_input: float


# List prices checked December 2026. Prices change: confirm on your provider's pricing page.
PRICES: dict[str, Price] = {
    "claude-opus-5-6": Price(4.00, 20.00, 0.20),
    "claude-sonnet-5-6": Price(2.00, 10.00, 0.10),
}


def cost_usd(model: str, usage: Usage, prices: dict[str, Price] = PRICES) -> float:
    """Estimated cost. Ignores the small surcharge some providers add for cache writes."""
    if model not in prices:
        raise KeyError(f"no price for {model!r}: add it to the price table")
    p = prices[model]
    fresh = usage.input_tokens - usage.cached_tokens
    return (
        fresh * p.input + usage.cached_tokens * p.cached_input + usage.output_tokens * p.output
    ) / 1_000_000
