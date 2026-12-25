"""Lab 01: a capacity and cost planner for an agent. Reference solution."""

from __future__ import annotations

import heapq
import math
import random
from collections.abc import Sequence
from dataclasses import dataclass, replace

from aiprep.cost import cost_usd
from aiprep.types import Usage


@dataclass(frozen=True)
class AgentRun:
    """The token shape of one run of an agent (one user request)."""

    system_tokens: int  # system prompt plus tool definitions: identical on every run
    task_tokens: int  # the user's request and anything retrieved up front
    steps: int  # model calls per run
    output_tokens: int  # generated per model call, reasoning included
    tool_result_tokens: int  # added to the history after each model call except the last
    seconds_per_step: float  # one model call plus its tool calls


@dataclass(frozen=True)
class Workload:
    name: str
    model: str
    runs_per_day: int
    peak_factor: float  # busiest hour divided by the average hour
    run: AgentRun
    caching: bool = True


@dataclass(frozen=True)
class Quota:
    """What the provider allows per minute. Cached input does not count towards input."""

    requests: int
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class QuotaUse:
    """Share of each limit used at peak: 0.5 means half the quota."""

    requests: float
    input_tokens: float
    output_tokens: float

    @property
    def bottleneck(self) -> str:
        """The name of the limit closest to being used up."""
        return max(vars(self), key=vars(self).__getitem__)

    @property
    def max_growth(self) -> float:
        """How many times today's peak fits inside the quota."""
        return 1 / getattr(self, self.bottleneck)


def run_usage(run: AgentRun, caching: bool = True) -> Usage:
    """Tokens billed for one whole run.

    Every call resends the full history, so call k's prompt is the first prompt plus k - 1
    earlier outputs and tool results. With caching, call 1 reads the system prompt from the
    cache (another run put it there) and each later call reads all of the previous prompt.
    """
    growth = run.output_tokens + run.tool_result_tokens
    prompts = [run.system_tokens + run.task_tokens + k * growth for k in range(run.steps)]
    cached = run.system_tokens + sum(prompts[:-1]) if caching else 0
    return Usage(sum(prompts), run.steps * run.output_tokens, cached)


def monthly_cost(workload: Workload, days: int = 30) -> float:
    """Model spend in US dollars."""
    per_run = cost_usd(workload.model, run_usage(workload.run, workload.caching))
    return per_run * workload.runs_per_day * days


def peak_runs_per_second(workload: Workload) -> float:
    return workload.runs_per_day / 86_400 * workload.peak_factor


def concurrent_runs(workload: Workload) -> float:
    """Average runs in progress during the peak hour (Little's law: L = arrival rate x time)."""
    return peak_runs_per_second(workload) * workload.run.steps * workload.run.seconds_per_step


def quota_use(workload: Workload, quota: Quota) -> QuotaUse:
    runs_per_minute = peak_runs_per_second(workload) * 60
    usage = run_usage(workload.run, workload.caching)
    return QuotaUse(
        requests=runs_per_minute * workload.run.steps / quota.requests,
        input_tokens=runs_per_minute
        * (usage.input_tokens - usage.cached_tokens)
        / quota.input_tokens,
        output_tokens=runs_per_minute * usage.output_tokens / quota.output_tokens,
    )


def queue_waits(arrivals: Sequence[float], durations: Sequence[float], slots: int) -> list[float]:
    """How long each run waits for a free slot, first come first served.

    `arrivals` are times in seconds, in order. `slots` is how many runs can go at once.
    """
    if slots < 1:
        raise ValueError("need at least one slot")
    free_at = [0.0] * slots  # a heap: the soonest-free slot is always first
    waits = []
    for arrival, duration in zip(arrivals, durations, strict=True):
        start = max(arrival, free_at[0])
        heapq.heapreplace(free_at, start + duration)
        waits.append(start - arrival)
    return waits


def percentile(values: Sequence[float], p: float) -> float:
    """Nearest-rank percentile: the smallest value that at least p% of values do not exceed."""
    ordered = sorted(values)
    return ordered[max(math.ceil(p / 100 * len(ordered)), 1) - 1]


def slots_needed(arrivals: Sequence[float], durations: Sequence[float], max_p95_wait: float) -> int:
    """The fewest slots that keep the 95th percentile wait within `max_p95_wait` seconds."""
    slots = 1
    while percentile(queue_waits(arrivals, durations, slots), 95) > max_p95_wait:
        slots += 1
    return slots


def sensitivity(workload: Workload, change: float = 0.5) -> list[tuple[str, float]]:
    """How monthly cost moves when each input grows by `change`, biggest effect first.

    Returns (input name, fractional change in cost). 0.25 means the bill grows by a quarter.
    """
    base = monthly_cost(workload)
    effects = []
    for name in ("system_tokens", "task_tokens", "steps", "output_tokens", "tool_result_tokens"):
        grown = round(getattr(workload.run, name) * (1 + change))
        varied = replace(workload, run=replace(workload.run, **{name: grown}))
        effects.append((name, monthly_cost(varied) / base - 1))
    return sorted(effects, key=lambda e: -e[1])


def sample_traffic(workload: Workload, seed: int = 0) -> tuple[list[float], list[float]]:
    """One simulated peak hour: random (Poisson) arrivals and long-tailed durations. Provided."""
    rng = random.Random(seed)
    rate = peak_runs_per_second(workload)
    mean = workload.run.steps * workload.run.seconds_per_step
    sigma = 0.6  # spread of a log-normal; the mean is kept equal to `mean`
    arrivals, durations, t = [], [], rng.expovariate(rate)
    while t < 3600:
        arrivals.append(t)
        durations.append(rng.lognormvariate(math.log(mean) - sigma**2 / 2, sigma))
        t += rng.expovariate(rate)
    return arrivals, durations


SUPPORT = Workload(
    name="support agent",
    model="claude-opus-5-6",
    runs_per_day=20_000,
    peak_factor=3,
    run=AgentRun(
        system_tokens=6_000,
        task_tokens=1_500,
        steps=5,
        output_tokens=400,
        tool_result_tokens=1_200,
        seconds_per_step=6,
    ),
)
# The published Start-tier limits for this model in December 2026.
QUOTA = Quota(requests=4_000, input_tokens=2_000_000, output_tokens=400_000)


def main() -> None:
    usage = run_usage(SUPPORT.run)
    print(f"{SUPPORT.name}: {SUPPORT.runs_per_day:,} runs a day on {SUPPORT.model}")
    print(
        f"  tokens per run      {usage.input_tokens:,} in "
        f"({usage.cached_tokens:,} cached), {usage.output_tokens:,} out"
    )
    print(f"  cost per run        ${cost_usd(SUPPORT.model, usage):.4f}")
    print(f"  cost per month      ${monthly_cost(SUPPORT):,.0f}")
    print(f"  without caching     ${monthly_cost(replace(SUPPORT, caching=False)):,.0f}")

    arrivals, durations = sample_traffic(SUPPORT)
    print(f"  peak arrivals       {peak_runs_per_second(SUPPORT):.2f} runs/s")
    print(f"  average concurrency {concurrent_runs(SUPPORT):.1f} runs")
    for target in (5, 0):
        print(f"  slots for p95 wait <= {target}s: {slots_needed(arrivals, durations, target)}")

    use = quota_use(SUPPORT, QUOTA)
    print(f"  quota at peak       {max(vars(use).values()):.0%} of {use.bottleneck}")
    print(f"  room to grow        {use.max_growth:.1f}x")
    print("\nIf an input is 50% higher than you assumed, the bill changes by:")
    for name, effect in sensitivity(SUPPORT):
        print(f"  {name:<20}{effect:+.0%}")


if __name__ == "__main__":
    main()
