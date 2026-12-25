"""Lab 01: a structured extractor that checks its own work. Follow README.md."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor  # noqa: F401
from dataclasses import dataclass, field
from datetime import date  # noqa: F401
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError, field_validator  # noqa: F401

from aiprep import LLM, LLMError, Message, Usage, get_llm  # noqa: F401

DATA = Path(__file__).parent / "invoices.json"

# Step 2: write the rules. Cover missing values, totals that do not add up, units, and
# instructions hidden inside the invoice.
SYSTEM = ""


# Step 1: the schema


class Currency(StrEnum):
    USD = "USD"
    EUR = "EUR"
    GBP = "GBP"


class LineItem(BaseModel):
    """Step 1: add description (str), quantity (int) and unit_price_cents (int).

    Give each a Field(description=...). Reject a quantity below 1 with a field_validator.
    """


class Invoice(BaseModel):
    """Step 1: add these fields, in this order, each with a useful description.

    vendor (str), invoice_number (str or null), issued_on (date or null), currency (Currency),
    line_items (list of LineItem), total_quote (str), total_cents (int, never negative)
    """


# Step 2: the prompt


def build_prompt(document: str) -> str:
    """Put the untrusted document between tags that it cannot close itself."""
    raise NotImplementedError("Step 2: wrap the document in tags it cannot close")


# Step 3: extract, and let the model repair invalid output


@dataclass
class Extraction:
    invoice: Invoice
    attempts: int
    usage: Usage


def describe_errors(error: ValidationError) -> str:
    """One line per problem, in words the model can act on."""
    raise NotImplementedError("Step 3: one line per problem")


def extract(llm: LLM, document: str, max_attempts: int = 3) -> Extraction:
    """Ask for an Invoice. On invalid output, show the model its errors and ask again.

    Raise LLMError after max_attempts, or at once if the reply stopped for any reason other
    than "end_turn". `usage` covers every attempt.
    """
    raise NotImplementedError("Step 3: call, validate, repair")


# Step 4: checks a schema cannot express


def amounts_in_cents(text: str) -> set[int]:
    """Every amount in the text, in cents. Reads 1,234.50 and 1.234,50 and 500. Given."""
    found = set()
    for number in re.findall(r"\d(?:[\d.,]*\d)?", text):
        digits = int(re.sub(r"\D", "", number))
        found.add(digits if re.search(r"[.,]\d\d$", number) else digits * 100)
    return found


def _squash(text: str) -> str:
    """Lowercase, with every run of whitespace collapsed. Given: use it to compare text."""
    return " ".join(text.split()).lower()


def find_issues(invoice: Invoice, document: str) -> list[str]:
    """Reasons a person should look at this extraction. Empty means none found."""
    raise NotImplementedError("Step 4: grounding and arithmetic checks")


# Step 5: many documents


@dataclass
class Outcome:
    id: str
    status: Literal["ok", "review", "failed"]
    invoice: Invoice | None = None
    issues: list[str] = field(default_factory=list)
    attempts: int = 0
    usage: Usage = field(default_factory=Usage)


def process(llm: LLM, id: str, document: str) -> Outcome:
    """Extract one document: "ok", "review" if there are issues, "failed" on LLMError."""
    raise NotImplementedError("Step 5: turn one document into an Outcome")


def extract_batch(llm: LLM, documents: Mapping[str, str], max_workers: int = 4) -> list[Outcome]:
    """Process documents in parallel. Results come back in input order."""
    raise NotImplementedError("Step 5: run documents in parallel")


# Step 6: measure


def field_accuracy(
    outcomes: list[Outcome], expected: Mapping[str, Mapping[str, Any]]
) -> dict[str, float]:
    """For each labelled field, the share of documents where the extraction was right."""
    raise NotImplementedError("Step 6: accuracy per field")


def scripted_model(cases: list[dict[str, Any]]):
    """An offline stand-in: answers from a file, and makes one mistake it can repair."""

    def reply(history: list[Message]) -> str:
        prompt = history[0].content
        case = next(c for c in cases if c["document"].splitlines()[0] in prompt)
        answer = dict(case["reply"])
        if case.get("first_try") and len(history) == 1:
            answer |= case["first_try"]
        return json.dumps(answer)

    return reply


def main() -> None:
    cases = json.loads(DATA.read_text(encoding="utf-8"))
    llm = get_llm(fallback=scripted_model(cases))
    outcomes = extract_batch(llm, {c["id"]: c["document"] for c in cases})
    for o in outcomes:
        vendor = o.invoice.vendor if o.invoice else "-"
        print(f"{o.id}  {o.status:7} attempts={o.attempts}  {vendor}")
        for issue in o.issues:
            print(f"          {issue}")
    print("\nField accuracy")
    for name, share in field_accuracy(outcomes, {c["id"]: c["expected"] for c in cases}).items():
        print(f"  {name:15} {share:.0%}")


if __name__ == "__main__":
    main()
