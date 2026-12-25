"""Milestone 3: an agent that researches one question and whose quotes are checked."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated

from pydantic import Field

from aiprep import LLM, Agent, Message, StepLimitExceeded, Tool, tool

from . import prompts
from .models import Document, Finding, Notes, NotesDraft, Question
from .search import SearchProvider


def make_tools(search: SearchProvider, read: dict[str, Document]) -> list[Tool]:
    """The researcher's two tools, `search_library` and `read_document`.

    `search_library(query)` lists id, title and snippet for each result, or says that
    nothing matched. `read_document(source_id)` returns the full text and records the
    document in `read`, which is how we later know what the agent has actually seen.
    """

    @tool
    def search_library(
        query: Annotated[str, Field(description="Keywords or a short phrase")],
    ) -> str:
        """Search the library. Returns document ids, titles and a matching passage."""
        results = search.search(query)
        if not results:
            return "No documents matched. Try different terms."
        return "\n\n".join(f"id: {r.source_id}\n{r.title}\n{r.snippet}" for r in results)

    @tool
    def read_document(
        source_id: Annotated[str, Field(description="An id from search_library")],
    ) -> str:
        """Read one document in full."""
        document = search.fetch(source_id)
        read[source_id] = document
        return f'<document id="{document.id}">\n{document.text}\n</document>'

    return [search_library, read_document]


def quote_is_real(quote: str, document: Document) -> bool:
    """Whether `quote` appears in the document, ignoring case and differences in whitespace.

    An empty quote is never real: the empty string is "in" every document.
    """

    def normalize(text: str) -> str:
        return " ".join(text.lower().split())

    return bool(quote.strip()) and normalize(quote) in normalize(document.text)


def verify(
    findings: list[Finding], read: Mapping[str, Document]
) -> tuple[list[Finding], list[Finding]]:
    """Split findings into (kept, rejected).

    Keep a finding only if the agent read the document it names and the quote is in it.
    """
    kept: list[Finding] = []
    rejected: list[Finding] = []
    for f in findings:
        ok = f.source_id in read and quote_is_real(f.quote, read[f.source_id])
        (kept if ok else rejected).append(f)
    return kept, rejected


def research(llm: LLM, search: SearchProvider, question: Question, max_steps: int = 6) -> Notes:
    """Research one question and return verified notes.

    1. Run an `Agent` with the tools above (`RESEARCHER_SYSTEM`, `RESEARCH`).
    2. Continue the same conversation with `EXTRACT` to get a `NotesDraft`.
    3. Verify the findings.

    Running out of steps is normal, not a failure: whatever was read is still useful, so
    extract from the transcript the exception carries.
    """
    read: dict[str, Document] = {}
    agent = Agent(
        llm,
        system=prompts.RESEARCHER_SYSTEM,
        tools=make_tools(search, read),
        max_steps=max_steps,
    )
    try:
        history = agent.run(prompts.RESEARCH.format(question=question.text)).messages
    except StepLimitExceeded as e:
        history = e.messages
    draft = llm.parse(
        [*history, Message.user(prompts.EXTRACT.format(question=question.text))],
        NotesDraft,
        system=prompts.RESEARCHER_SYSTEM,
        tools=list(agent.tools),  # the history contains tool calls, so providers need the tools
    )
    kept, rejected = verify(draft.findings, read)
    return Notes(question, kept, draft.gaps, rejected)
