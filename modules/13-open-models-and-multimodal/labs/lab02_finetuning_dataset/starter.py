"""Lab 02: turn raw support tickets into a fine-tuning dataset you can defend."""

import hashlib  # noqa: F401 - useful in step 5
import json
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace  # noqa: F401 - useful in step 9
from pathlib import Path

from pydantic import BaseModel, Field

from aiprep import LLM, get_llm

HERE = Path(__file__).parent
SYSTEM_PROMPT = "You are the support assistant for Ledgerly. Answer in at most three sentences."
IGNORE = -100  # the label value that training libraries leave out of the loss


@dataclass(frozen=True)
class Ticket:
    id: str
    customer: str
    question: str
    answer: str
    rating: int


class Grade(BaseModel):
    """An automatic reviewer's verdict on one example."""

    correct_tone: bool = Field(description="Polite, direct, no slang")
    answers_question: bool = Field(description="A customer could act on this answer alone")
    reason: str


def load_tickets(path: Path) -> list[Ticket]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [Ticket(**json.loads(line)) for line in lines if line.strip()]


def rejection_reason(ticket: Ticket, min_answer_words: int = 8, min_rating: int = 4) -> str | None:
    """Why this ticket must not be trained on, or None if it is usable."""
    raise NotImplementedError("Step 1: filter unusable tickets")


def passes_luhn(digits: str) -> bool:
    """The checksum every payment card number satisfies. Filters out order numbers."""
    total = 0
    for i, char in enumerate(reversed(digits)):
        d = int(char)
        if i % 2:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


def scrub_pii(text: str) -> str:
    """Replace emails, payment cards and phone numbers with typed placeholders."""
    raise NotImplementedError("Step 2: replace emails, cards and phone numbers")


def word_set(text: str) -> frozenset[str]:
    return frozenset(re.findall(r"\w+", text.lower()))


def similarity(a: str, b: str) -> float:
    """Jaccard similarity: shared words divided by all distinct words."""
    x, y = word_set(a), word_set(b)
    return len(x & y) / len(x | y) if x | y else 1.0


def deduplicate(tickets: Sequence[Ticket], threshold: float = 0.6) -> list[Ticket]:
    """Drop tickets whose question is close to one already kept, preferring higher ratings.

    The survivors keep their original order.
    """
    raise NotImplementedError("Step 3: keep the best of each near-duplicate group")


def remove_contamination(
    tickets: Sequence[Ticket], eval_questions: Iterable[str], threshold: float = 0.6
) -> list[Ticket]:
    """Drop tickets that resemble a question in the evaluation set."""
    raise NotImplementedError("Step 4: drop tickets that resemble the evaluation set")


def split_by_customer(
    tickets: Sequence[Ticket], validation_fraction: float = 0.2
) -> tuple[list[Ticket], list[Ticket]]:
    """Split into (train, validation) so that no customer appears in both.

    The side is decided by a hash of the customer id, so it never changes as data is added.
    """
    raise NotImplementedError("Step 5: split on a hash of the customer id")


def to_example(ticket: Ticket) -> dict[str, list[dict[str, str]]]:
    """The conversational prompt-completion format that TRL's SFTTrainer accepts."""
    raise NotImplementedError("Step 6: conversational prompt-completion format")


def render_with_labels(example: dict) -> tuple[list[str], list[str | int]]:
    """Apply a toy chat template. Returns (tokens, labels), where every token the model
    should not be trained to produce has the label IGNORE.

    Tokens are whitespace-separated words plus the markers `<|role|>` and `<|end|>`. The model
    must learn the answer and the `<|end|>` that closes it, but not the assistant marker, which
    your serving code adds.
    """
    raise NotImplementedError("Step 7: apply the template and mask the prompt")


def grade(llm: LLM, ticket: Ticket) -> bool:
    """Ask a model to review one example. Keep it only if every check passes."""
    raise NotImplementedError("Step 8: ask the model for a Grade")


@dataclass
class Report:
    train: list[Ticket]
    validation: list[Ticket]
    dropped: Counter[str]


def build_dataset(
    tickets: Sequence[Ticket], eval_questions: Sequence[str], llm: LLM | None = None
) -> Report:
    """Run every stage in order and account for every ticket that was dropped."""
    raise NotImplementedError("Step 9: run the stages and count what was dropped")


def write_jsonl(tickets: Iterable[Ticket], path: Path) -> None:
    rows = [json.dumps(to_example(t), ensure_ascii=False) for t in tickets]
    path.write_text("".join(f"{row}\n" for row in rows), encoding="utf-8")


def main() -> None:
    import tempfile

    tickets = load_tickets(HERE / "raw_tickets.jsonl")
    questions = json.loads((HERE / "eval_questions.json").read_text(encoding="utf-8"))
    good = Grade(correct_tone=True, answers_question=True, reason="Clear next steps.")
    report = build_dataset(tickets, questions, get_llm(fallback=lambda _: good))

    print(
        f"{len(tickets)} tickets -> {len(report.train)} train, {len(report.validation)} validation"
    )
    for reason, n in report.dropped.most_common():
        print(f"  dropped {n}: {reason}")

    scrubbed = next(t for t in report.train + report.validation if "[EMAIL]" in t.question)
    print(f"\nscrubbed: {scrubbed.question}")

    tokens, labels = render_with_labels(to_example(report.train[0]))
    trained = [x for x in labels if x != IGNORE]
    print(f"\nfirst example: {len(tokens)} tokens, {len(trained)} of them trained on")
    print(f"  {' '.join(tokens)}")
    print(f"  trained: {' '.join(map(str, trained))}")

    out = Path(tempfile.mkdtemp())
    write_jsonl(report.train, out / "train.jsonl")
    write_jsonl(report.validation, out / "validation.jsonl")
    print(f"\nwrote {out}/train.jsonl and validation.jsonl")


if __name__ == "__main__":
    main()
