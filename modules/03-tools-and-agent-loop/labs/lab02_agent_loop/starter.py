"""Lab 02: an agent loop with the guards a real one needs."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Literal

from aiprep import LLM, Message, Tool, ToolCall, ToolRegistry, Usage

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
    """Keep the start and end of long text, and say how much was cut.

    Text of `limit` characters or fewer comes back unchanged. Otherwise keep `limit` characters
    in total, half from each end, with a note between them stating how many were removed.
    """
    raise NotImplementedError("Step 2: cap the size of tool results")


def execute_all(
    registry: ToolRegistry, calls: Sequence[ToolCall], *, max_chars: int = 4_000
) -> list[Message]:
    """Run the calls of one turn in parallel; return one result per call, in call order.

    `registry.execute(call)` runs one call and never raises. Truncate each result.
    """
    raise NotImplementedError("Step 3: run tool calls in parallel")


class RepeatGuard:
    """Refuses to run the same call with the same arguments more than `limit` times."""

    def __init__(self, limit: int = 2):
        self.limit = limit
        self._seen: Counter[str] = Counter()

    def check(self, tool_call: ToolCall) -> str | None:
        """Count this call. Return a message for the model if it has been made too often.

        {"a": 1, "b": 2} and {"b": 2, "a": 1} are the same arguments.
        """
        raise NotImplementedError("Step 4: detect repeated calls")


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
    """Call the model until it stops asking for tools, or a limit is reached.

    Never modify `history`. Report progress with on_event(kind, detail), where kind is "text",
    "call", "result" or "error".
    """
    raise NotImplementedError("Step 1: write the loop, then extend it in steps 3 to 5")


class Chat:
    """A conversation: each message starts an agent run that remembers the earlier ones."""

    def __init__(self, llm: LLM, tools: Sequence[Tool] = (), *, system: str = "", **limits):
        self.llm, self.tools, self.system, self.limits = llm, tools, system, limits
        self.history: list[Message] = []

    def send(self, text: str) -> Run:
        raise NotImplementedError("Step 6: carry history between runs")
