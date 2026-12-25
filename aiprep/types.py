"""Provider-neutral message types."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

Role = Literal["user", "assistant", "tool"]
StopReason = Literal["end_turn", "tool_use", "max_tokens", "refusal", "other"]


class LLMError(RuntimeError):
    """The model returned something we cannot use (refusal, truncation, bad JSON)."""


@dataclass
class ToolCall:
    """The model's *request* to run a tool. Your code decides whether it runs."""

    name: str
    args: dict[str, Any]
    id: str = ""


@dataclass
class Message:
    """One conversation turn.

    `native` holds the provider's own content for assistant turns. Providers attach
    opaque data (such as signed reasoning blocks) that must be sent back unchanged, so
    we keep it instead of rebuilding the turn from `content` and `tool_calls`.
    """

    role: Role
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_call_id: str = ""
    is_error: bool = False
    native: tuple[str, Any] | None = field(default=None, repr=False)

    @classmethod
    def user(cls, content: str) -> Message:
        return cls("user", content)

    @classmethod
    def assistant(cls, content: str) -> Message:
        return cls("assistant", content)

    @classmethod
    def tool_result(cls, call: ToolCall, content: str, is_error: bool = False) -> Message:
        return cls("tool", content, tool_call_id=call.id, is_error=is_error)


@dataclass
class Usage:
    """Token counts. `input_tokens` is every prompt token, cached or not."""

    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0

    def __add__(self, other: Usage) -> Usage:
        return Usage(
            self.input_tokens + other.input_tokens,
            self.output_tokens + other.output_tokens,
            self.cached_tokens + other.cached_tokens,
        )


@dataclass
class LLMResponse:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    stop_reason: StopReason = "end_turn"
    usage: Usage = field(default_factory=Usage)
    model: str = ""
    native: tuple[str, Any] | None = field(default=None, repr=False)

    def to_message(self) -> Message:
        """The assistant turn to append to history."""
        return Message("assistant", self.text, list(self.tool_calls), native=self.native)
