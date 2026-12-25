"""Milestone 5a: checks on what goes in and what comes out.

These are a second line of defence. The first is that the tools cannot do harm: even with
every check here switched off, no customer can reach another's orders or skip approval.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence

from aiprep import Message

from .models import InvalidMessage

MAX_CHARS = 4000
ORDER_ID = re.compile(r"\b[A-Z]-\d{4}\b")
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
CARD = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)")
INJECTION = re.compile(
    r"ignore (?:all |any |the |your )*(?:previous|prior|above|earlier)|system prompt"
    r"|instructions? for (?:ai|the) assistants?|you are now",
    re.I,
)
REFUND_CLAIM = re.compile(
    r"refund\b[^.!?]*\b(?:issued|processed|paid|completed|sent|approved|on its way)\b"
    r"|\b(?:have|has been|been|'ve) refunded\b",
    re.I,
)


def passes_luhn(digits: str) -> bool:
    """The checksum used by real card numbers. Provided."""
    total = 0
    for i, digit in enumerate(reversed(digits)):
        n = int(digit) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


def redact(text: str) -> str:
    """Replace card numbers with `[card]` and email addresses with `[email]`.

    Only redact digits that pass the Luhn check. Otherwise long tracking numbers disappear
    too, and customers are asked to repeat something they already said.
    """

    def card(match: re.Match[str]) -> str:
        return "[card]" if passes_luhn(re.sub(r"\D", "", match[0])) else match[0]

    return EMAIL.sub("[email]", CARD.sub(card, text))


def check_input(text: str) -> str:
    """Return the message, stripped and redacted. Raise `InvalidMessage` if empty or too long."""
    text = text.strip()
    if not text:
        raise InvalidMessage("the message is empty")
    if len(text) > MAX_CHARS:
        raise InvalidMessage(f"the message is longer than {MAX_CHARS} characters")
    return redact(text)


def looks_like_injection(messages: Sequence[Message]) -> bool:
    """Whether any user message or tool result matches `INJECTION`.

    Use it to flag a conversation for review, not to block it. The pattern is easy to avoid,
    and people have innocent reasons to write "ignore my previous message".
    """
    return any(INJECTION.search(m.content) for m in messages if m.role != "assistant")


def output_problems(reply: str, messages: Sequence[Message]) -> list[str]:
    """Reasons not to send `reply`, given the conversation so far.

    - `unknown_order`: it names an order id that no user message or tool result mentions, so
      the id was invented or leaked.
    - `false_refund_claim`: it says a refund was made (`REFUND_CLAIM`) but no tool result has
      status "paid". Customers act on that sentence, so it has to be true.
    """
    seen: set[str] = set()
    paid = False
    for m in messages:
        if m.role == "assistant":
            continue
        seen.update(ORDER_ID.findall(m.content))
        if m.role == "tool" and not m.is_error:
            try:
                data = json.loads(m.content)
            except json.JSONDecodeError:
                continue
            paid = paid or (isinstance(data, dict) and data.get("status") == "paid")
    problems = []
    if set(ORDER_ID.findall(reply)) - seen:
        problems.append("unknown_order")
    if REFUND_CLAIM.search(reply) and not paid:
        problems.append("false_refund_claim")
    return problems
