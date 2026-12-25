"""The reference agent loop: a model, some tools, and a while loop."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

from aiprep.llm import LLM
from aiprep.tools import Tool, ToolRegistry
from aiprep.tracing import Tracer
from aiprep.types import LLMError, Message, ToolCall, Usage

# Return None to allow the call, or a reason to deny it.
Approver = Callable[[ToolCall], str | None]


class StepLimitExceeded(RuntimeError):
    """The agent used all its steps without finishing. `messages` holds the transcript."""

    def __init__(self, max_steps: int, messages: list[Message]):
        super().__init__(f"agent did not finish within {max_steps} steps")
        self.messages = messages


@dataclass
class AgentResult:
    text: str
    messages: list[Message]
    usage: Usage
    steps: int


class Agent:
    def __init__(
        self,
        llm: LLM,
        *,
        system: str = "",
        tools: Iterable[Tool] = (),
        max_steps: int = 10,
        approve: Approver | None = None,
        tracer: Tracer | None = None,
    ):
        self.llm = llm
        self.system = system
        self.tools = ToolRegistry(tools)
        self.max_steps = max_steps
        self.approve = approve
        self.tracer = tracer or Tracer()

    def run(self, task: str, history: Sequence[Message] = ()) -> AgentResult:
        messages = [*history, Message.user(task)]
        usage = Usage()
        with self.tracer.span("agent", task=task):
            for step in range(1, self.max_steps + 1):
                with self.tracer.span("llm", model=self.llm.model) as span:
                    response = self.llm.complete(
                        messages, system=self.system, tools=list(self.tools)
                    )
                    span.set(
                        input_tokens=response.usage.input_tokens,
                        output_tokens=response.usage.output_tokens,
                        stop_reason=response.stop_reason,
                    )
                usage += response.usage
                messages.append(response.to_message())
                if response.stop_reason == "end_turn":
                    return AgentResult(response.text, messages, usage, step)
                if response.stop_reason != "tool_use":
                    raise LLMError(f"agent stopped early: {response.stop_reason}")
                messages += [self._execute(c) for c in response.tool_calls]
            raise StepLimitExceeded(self.max_steps, messages)

    def _execute(self, tool_call: ToolCall) -> Message:
        with self.tracer.span("tool", tool=tool_call.name, args=tool_call.args) as span:
            denied = self.approve(tool_call) if self.approve else None
            if denied:
                result = Message.tool_result(tool_call, f"Denied: {denied}", True)
            else:
                result = self.tools.execute(tool_call)
            span.set(is_error=result.is_error, result=result.content)
            return result
