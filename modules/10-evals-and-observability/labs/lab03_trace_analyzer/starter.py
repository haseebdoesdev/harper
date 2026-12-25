# ruff: noqa: F401  (imports you will need are already here)
"""Lab 03: find out what an agent did, what it cost and why it went wrong.

Reads traces written by `aiprep.Tracer.save`: one JSON object per span and line, with `id`,
`name`, `parent_id`, `start`, `end`, `error` and `attributes`.
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from aiprep import Agent, FakeLLM, LLMResponse, StepLimitExceeded, Tracer, Usage, call, tool


@dataclass
class Node:
    """A span and the spans that ran inside it."""

    id: int
    name: str
    parent_id: int | None
    start: float
    end: float
    error: str | None
    attributes: dict[str, Any]
    children: list[Node] = field(default_factory=list)

    @property
    def duration(self) -> float:
        return self.end - self.start

    @property
    def self_time(self) -> float:
        """Time spent in this span but in none of its children (which may overlap)."""
        raise NotImplementedError("Step 2: time not covered by children")

    def walk(self) -> Iterable[Node]:
        """This node and everything below it, in the order it started."""
        raise NotImplementedError("Step 1: yield this node, then its descendants")


def load_trace(path: str | Path) -> list[Node]:
    """Rebuild the span tree. Returns the root nodes; children are sorted by start time.

    A span whose parent is not in the file (a truncated trace) becomes a root, not an error.
    """
    raise NotImplementedError("Step 1: rebuild the span tree")


@dataclass(frozen=True)
class Summary:
    seconds: float
    llm_calls: int
    tool_calls: int
    tool_errors: int
    input_tokens: int
    output_tokens: int
    seconds_by_name: dict[str, float]  # self time, so the values add up to `seconds`


def summarize(root: Node) -> Summary:
    """Totals for one agent run."""
    raise NotImplementedError("Step 3: totals for a run")


def percentile(values: Sequence[float], q: float) -> float:
    """The nearest-rank percentile: the smallest value with at least q% of values at or below it."""
    raise NotImplementedError("Step 4: nearest-rank percentile")


def find_problems(root: Node, *, max_repeats: int = 3, max_growth: float = 5.0) -> list[str]:
    """Plain-language descriptions of known failure shapes. Empty means none were found.

    - "loop": the same tool with the same arguments at least `max_repeats` times in a row
    - "ignored error": the run succeeded, but the last tool call before the end had failed
    - "context growth": the last model call read over `max_growth` times the first one's tokens
    - "failed": the run itself ended in an error
    """
    raise NotImplementedError("Step 5: detect failure shapes")


def check_trajectory(
    root: Node,
    *,
    required: Sequence[str] = (),
    forbidden: Sequence[str] = (),
    in_order: bool = False,
    max_tool_calls: int | None = None,
) -> list[str]:
    """Violations of rules about how the agent worked. Empty means it followed them all.

    `required` tools must each have *succeeded* at least once. With `in_order`, they must have
    succeeded in that order; other calls may come between them. An attempt at a `forbidden`
    tool counts even if it failed.
    """
    raise NotImplementedError("Step 6: check rules about the path")


def to_otel(node: Node, *, include_content: bool = False) -> dict[str, Any]:
    """The span's name and attributes under OpenTelemetry's GenAI conventions.

    agent -> `invoke_agent`, llm -> `chat {model}`, tool -> `execute_tool {tool}`. Tool
    arguments and results can hold personal data, so include them only when asked.
    """
    raise NotImplementedError("Step 7: map to OpenTelemetry names")


@tool
def find_order(order_id: str) -> str:
    """Look up an order."""
    if order_id != "A-17":
        raise KeyError(order_id)
    return "shipped yesterday"


def record_runs(folder: Path) -> list[Path]:
    """Trace three scripted agents: one healthy, one looping, one that hides a failure."""
    scripts = {
        "healthy": [call("find_order", order_id="A-17"), "It shipped yesterday."],
        "looping": lambda _: call("find_order", order_id="17"),
        "bluffing": [
            call("find_order", order_id="17"),
            LLMResponse("Your order is on its way!", usage=Usage(900, 12)),
        ],
    }
    paths = []
    for name, script in scripts.items():
        tracer = Tracer()
        try:
            Agent(FakeLLM(script), tools=[find_order], tracer=tracer, max_steps=4).run(
                "Where is it?"
            )
        except StepLimitExceeded:
            pass  # the trace records it
        paths.append(folder / f"{name}.jsonl")
        tracer.save(paths[-1])
    return paths


def main() -> None:
    with TemporaryDirectory() as folder:
        for path in record_runs(Path(folder)):
            root = load_trace(path)[0]
            s = summarize(root)
            print(
                f"{path.stem}: {s.llm_calls} model calls, {s.tool_calls} tool calls "
                f"({s.tool_errors} failed), {s.input_tokens} in / {s.output_tokens} out"
            )
            for problem in find_problems(root) or ["no problems found"]:
                print("   ", problem)
        print("\nAs OpenTelemetry spans:")
        for node in load_trace(Path(folder) / "healthy.jsonl")[0].walk():
            print("   ", to_otel(node)["name"])


if __name__ == "__main__":
    main()
