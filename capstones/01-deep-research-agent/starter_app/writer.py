"""Milestone 5: a report in which every paragraph can be traced to a source."""

from __future__ import annotations

import re

from aiprep import LLM

from .models import Evidence, Notes, ReportDraft
from .search import SearchProvider

CITATION = re.compile(r"\[(E\d+)\]")


class ReportError(RuntimeError):
    """The report still has citation problems after every repair attempt."""


def collect_evidence(notes: list[Notes]) -> list[Evidence]:
    """Number every verified finding E1, E2, ...

    Researchers often find the same sentence. Keep one entry per (source, quote) pair.
    """
    raise NotImplementedError("Milestone 5: number the evidence")


def paragraphs(draft: ReportDraft) -> list[str]:
    """Every paragraph that must cite evidence: the answer and all section bodies."""
    raise NotImplementedError("Milestone 5: list paragraphs")


def citation_problems(draft: ReportDraft, evidence: list[Evidence]) -> list[str]:
    """Describe each unknown citation id and each paragraph with no citation.

    The messages go back to the model, so say which id or which paragraph.
    """
    raise NotImplementedError("Milestone 5: check citations")


def write_report(
    llm: LLM, question: str, evidence: list[Evidence], gaps: list[str], max_repairs: int = 1
) -> ReportDraft:
    """Write the report (`WRITE`), then check it and ask for fixes (`REPAIR`) if needed.

    With no evidence there is nothing to write from: return a report that says so, without
    calling the model. After `max_repairs` failed repairs raise `ReportError`, because a
    report with broken citations is worse than none.
    """
    raise NotImplementedError("Milestone 5: write and repair")


def render(draft: ReportDraft, evidence: list[Evidence], search: SearchProvider) -> str:
    """The report as Markdown for a reader.

    Readers care about sources, not our evidence ids. Replace [E7] with the number of its
    source, numbering sources in order of first use, and collapse repeats such as [1][1].
    End with a Sources list giving each number, title and document id.
    """
    raise NotImplementedError("Milestone 5: render Markdown")
