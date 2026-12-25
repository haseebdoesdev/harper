"""Lab 02 solution: an agent loop with the guards a real one needs."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Literal

from aiprep import LLM, Message, Tool, ToolCall, ToolRegistry, Usage, call, get_llm, tool

Stopped = Literal["done", "max_steps", "token_budget", "model_stopped"]


@dataclass
class Run:
    """What happened. `text` is only an answer when `stopped` is "done"."""

    text: str
    stopped: Stopped
    messages: list[Message]
    usage: Usage = field(default_factory=Usage)
    steps: int = 0


def truncate(text: str, limit: int) -> str:
    """Keep the start and end of long text, and say how much was cut."""
    if len(text) <= limit:
        return text
    head = limit // 2
    tail = limit - head
    cut = len(text) - limit
    return f"{text[:head]}\n[... {cut} characters cut: ask for less data ...]\n{text[-tail:]}"


def execute_all(
    registry: ToolRegistry, calls: Sequence[ToolCall], *, max_chars: int = 4_000
) -> list[Message]:
    """Run the calls of one turn in parallel; return one result per call, in call order."""
    if not calls:
        return []
    with ThreadPoolExecutor(max_workers=min(8, len(calls))) as pool:
        results = list(pool.map(registry.execute, calls))
    for result in results:
        result.content = truncate(result.content, max_chars)
    return results


class RepeatGuard:
    """Refuses to run the same call with the same arguments more than `limit` times."""

    def __init__(self, limit: int = 2):
        self.limit = limit
        self._seen: Counter[str] = Counter()

    def check(self, tool_call: ToolCall) -> str | None:
        """Count this call. Return a message for the model if it has been made too often."""
        key = f"{tool_call.name}:{json.dumps(tool_call.args, sort_keys=True, default=str)}"
        self._seen[key] += 1
        if self._seen[key] <= self.limit:
            return None
        return (
            f"You already called {tool_call.name} with these exact arguments {self.limit} times. "
            "Use the earlier result, try different arguments, or explain what is blocking you."
        )


def run_agent(
    llm: LLM,
    task: str,
    tools: Sequence[Tool] = (),
    *,
    system: str = "",
    history: Sequence[Message] = (),
    max_steps: int = 10,
    max_tokens_total: int = 200_000,
    repeat_limit: int = 2,
    on_event: Callable[[str, str], None] = lambda kind, detail: None,
) -> Run:
    """Call the model until it stops asking for tools, or a limit is reached."""
    registry, guard = ToolRegistry(tools), RepeatGuard(repeat_limit)
    run = Run("", "max_steps", [*history, Message.user(task)])

    while run.steps < max_steps:
        response = llm.complete(run.messages, system=system, tools=list(tools))
        run.steps += 1
        run.usage += response.usage
        run.text = response.text
        run.messages.append(response.to_message())
        if response.text:
            on_event("text", response.text)

        if response.stop_reason == "end_turn":
            run.stopped = "done"
            return run
        if response.stop_reason != "tool_use":
            run.stopped = "model_stopped"
            return run

        # Every call gets exactly one result, in order, whether or not it was allowed to run.
        refusals = [guard.check(c) for c in response.tool_calls]
        allowed = [c for c, no in zip(response.tool_calls, refusals, strict=True) if no is None]
        for c in allowed:
            on_event("call", f"{c.name}({json.dumps(c.args, default=str)})")
        executed = iter(execute_all(registry, allowed))
        for c, no in zip(response.tool_calls, refusals, strict=True):
            result = next(executed) if no is None else Message.tool_result(c, no, True)
            run.messages.append(result)
            on_event("error" if result.is_error else "result", result.content)

        if run.usage.input_tokens + run.usage.output_tokens >= max_tokens_total:
            run.stopped = "token_budget"
            return run
    return run


class Chat:
    """A conversation: each message starts an agent run that remembers the earlier ones."""

    def __init__(self, llm: LLM, tools: Sequence[Tool] = (), *, system: str = "", **limits):
        self.llm, self.tools, self.system, self.limits = llm, tools, system, limits
        self.history: list[Message] = []

    def send(self, text: str) -> Run:
        run = run_agent(
            self.llm, text, self.tools, system=self.system, history=self.history, **self.limits
        )
        self.history = run.messages
        return run


def main() -> None:
    stock = {"A-100": 3, "B-200": 0}

    @tool
    def find_product(product: str) -> dict:
        """Find a product's SKU by name. SKUs look like A-100."""
        return {"lamp": {"sku": "A-100"}, "desk": {"sku": "B-200"}}[product.lower()]

    @tool
    def check_stock(sku: str) -> dict:
        """Get the number of units in stock for a SKU. Use find_product first to get the SKU."""
        if sku not in stock:
            raise ValueError(f"no SKU {sku!r}. SKUs look like A-100: use find_product")
        return {"sku": sku, "units": stock[sku]}

    llm = get_llm(
        fallback=[
            [call("find_product", product="lamp"), call("check_stock", sku="desk")],
            [call("find_product", product="desk"), call("check_stock", sku="A-100")],
            call("check_stock", sku="B-200"),
            "We have 3 lamps in stock. Desks are sold out.",
        ]
    )
    run = run_agent(
        llm,
        "Do we have lamps and desks in stock?",
        [find_product, check_stock],
        on_event=lambda kind, detail: print(f"{kind:>6}  {detail}"),
    )
    print(f"\n{run.stopped} after {run.steps} steps, {run.usage}")


if __name__ == "__main__":
    main()
