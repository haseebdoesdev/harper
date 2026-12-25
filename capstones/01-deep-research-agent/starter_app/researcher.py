"""Milestone 3: an agent that researches one question and whose quotes are checked."""

from __future__ import annotations

from collections.abc import Mapping

from aiprep import LLM, Tool

from .models import Document, Finding, Notes, Question
from .search import SearchProvider


def make_tools(search: SearchProvider, read: dict[str, Document]) -> list[Tool]:
    """The researcher's two tools, `search_library` and `read_document`.

    `search_library(query)` lists id, title and snippet for each result, or says that
    nothing matched. `read_document(source_id)` returns the full text and records the
    document in `read`, which is how we later know what the agent has actually seen.
    """
    raise NotImplementedError("Milestone 3: build the tools")


def quote_is_real(quote: str, document: Document) -> bool:
    """Whether `quote` appears in the document, ignoring case and differences in whitespace.

    An empty quote is never real: the empty string is "in" every document.
    """
    raise NotImplementedError("Milestone 3: check a quote")


def verify(
    findings: list[Finding], read: Mapping[str, Document]
) -> tuple[list[Finding], list[Finding]]:
    """Split findings into (kept, rejected).

    Keep a finding only if the agent read the document it names and the quote is in it.
    """
    raise NotImplementedError("Milestone 3: split findings")


def research(llm: LLM, search: SearchProvider, question: Question, max_steps: int = 6) -> Notes:
    """Research one question and return verified notes.

    1. Run an `Agent` with the tools above (`RESEARCHER_SYSTEM`, `RESEARCH`).
    2. Continue the same conversation with `EXTRACT` to get a `NotesDraft`.
    3. Verify the findings.

    Running out of steps is normal, not a failure: whatever was read is still useful, so
    extract from the transcript the exception carries.
    """
    raise NotImplementedError("Milestone 3: research one question")
