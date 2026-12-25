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
        covered, reached = 0.0, self.start
        for child in sorted(self.children, key=lambda c: c.start):
            covered += max(0.0, child.end - max(child.start, reached))
            reached = max(reached, child.end)
        return self.duration - covered

    def walk(self) -> Iterable[Node]:
        """This node and everything below it, in the order it started."""
        yield self
        for child in self.children:
            yield from child.walk()


def load_trace(path: str | Path) -> list[Node]:
    """Rebuild the span tree. Returns the root nodes; children are sorted by start time.

    A span whose parent is not in the file (a truncated trace) becomes a root, not an error.
    """
    rows = [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x]
    nodes = {row["id"]: Node(**row) for row in rows}
    roots = []
    for node in sorted(nodes.values(), key=lambda n: (n.start, n.id)):
        parent = nodes.get(node.parent_id)
        (parent.children if parent else roots).append(node)
    return roots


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
    spans = list(root.walk())
    llm = [s for s in spans if s.name == "llm"]
    tools = [s for s in spans if s.name == "tool"]
    by_name: dict[str, float] = defaultdict(float)
    for s in spans:
        by_name[s.name] += s.self_time
    return Summary(
        seconds=root.duration,
        llm_calls=len(llm),
        tool_calls=len(tools),
        tool_errors=sum(bool(s.error or s.attributes.get("is_error")) for s in tools),
        input_tokens=sum(s.attributes.get("input_tokens", 0) for s in llm),
        output_tokens=sum(s.attributes.get("output_tokens", 0) for s in llm),
        seconds_by_name=dict(by_name),
    )


def percentile(values: Sequence[float], q: float) -> float:
    """The nearest-rank percentile: the smallest value with at least q% of values at or below it."""
    if not values:
        raise ValueError("no values")
    ordered = sorted(values)
    return ordered[max(0, math.ceil(q / 100 * len(ordered)) - 1)]


def find_problems(root: Node, *, max_repeats: int = 3, max_growth: float = 5.0) -> list[str]:
    """Plain-language descriptions of known failure shapes. Empty means none were found.

    - "loop": the same tool with the same arguments at least `max_repeats` times in a row
    - "ignored error": the run succeeded, but the last tool call before the end had failed
    - "context growth": the last model call read over `max_growth` times the first one's tokens
    - "failed": the run itself ended in an error
    """
    problems = []
    if root.error:
        problems.append(f"failed: {root.error}")

    tools = [s for s in root.walk() if s.name == "tool"]
    streak, previous, reported = 0, None, set()
    for s in tools:
        key = (s.attributes.get("tool"), json.dumps(s.attributes.get("args"), sort_keys=True))
        streak = streak + 1 if key == previous else 1
        previous = key
        if streak >= max_repeats and key not in reported:
            reported.add(key)
            problems.append(f"loop: {key[0]}({key[1]}) called {streak}+ times in a row")

    if tools and not root.error and tools[-1].attributes.get("is_error"):
        problems.append(
            f"ignored error: finished right after {tools[-1].attributes['tool']} failed"
        )

    sizes = [s.attributes.get("input_tokens", 0) for s in root.walk() if s.name == "llm"]
    if sizes and sizes[0] and sizes[-1] / sizes[0] > max_growth:
        problems.append(f"context growth: {sizes[0]} to {sizes[-1]} input tokens")
    return problems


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
    calls = [
        (s.attributes["tool"], not s.attributes.get("is_error"))
        for s in root.walk()
        if s.name == "tool"
    ]
    succeeded = [name for name, ok in calls if ok]
    violations = [f"required tool never succeeded: {t}" for t in required if t not in succeeded]
    violations += [f"forbidden tool called: {t}" for t in forbidden if t in dict(calls)]
    if in_order and not violations:
        remaining = iter(succeeded)
        if not all(t in remaining for t in required):
            violations.append(f"wrong order: wanted {list(required)}, got {succeeded}")
    if max_tool_calls is not None and len(calls) > max_tool_calls:
        violations.append(f"{len(calls)} tool calls, limit {max_tool_calls}")
    return violations


def to_otel(node: Node, *, include_content: bool = False) -> dict[str, Any]:
    """The span's name and attributes under OpenTelemetry's GenAI conventions.

    agent -> `invoke_agent`, llm -> `chat {model}`, tool -> `execute_tool {tool}`. Tool
    arguments and results can hold personal data, so include them only when asked.
    """
    a = node.attributes
    if node.name == "agent":
        name, attributes = "invoke_agent", {"gen_ai.operation.name": "invoke_agent"}
    elif node.name == "llm":
        name = f"chat {a['model']}"
        attributes = {
            "gen_ai.operation.name": "chat",
            "gen_ai.request.model": a["model"],
            "gen_ai.usage.input_tokens": a.get("input_tokens", 0),
            "gen_ai.usage.output_tokens": a.get("output_tokens", 0),
        }
    elif node.name == "tool":
        name = f"execute_tool {a['tool']}"
        attributes = {"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": a["tool"]}
        if include_content:
            attributes["gen_ai.tool.call.arguments"] = json.dumps(a.get("args"))
            attributes["gen_ai.tool.call.result"] = a.get("result", "")
    else:
        name, attributes = node.name, {}
    if node.error:
        attributes["error.type"] = node.error.split(":")[0]
    return {"name": name, "attributes": attributes}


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
