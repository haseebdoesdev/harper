"""Milestone 5: a report in which every paragraph can be traced to a source."""

from __future__ import annotations

import re

from aiprep import LLM, Message

from . import prompts
from .models import Evidence, Notes, ReportDraft
from .search import SearchProvider

CITATION = re.compile(r"\[(E\d+)\]")


class ReportError(RuntimeError):
    """The report still has citation problems after every repair attempt."""


def collect_evidence(notes: list[Notes]) -> list[Evidence]:
    """Number every verified finding E1, E2, ...

    Researchers often find the same sentence. Keep one entry per (source, quote) pair.
    """
    evidence: list[Evidence] = []
    seen: set[tuple[str, str]] = set()
    for f in (f for n in notes for f in n.findings):
        if (f.source_id, f.quote) not in seen:
            seen.add((f.source_id, f.quote))
            evidence.append(Evidence(f"E{len(evidence) + 1}", f.claim, f.quote, f.source_id))
    return evidence


def paragraphs(draft: ReportDraft) -> list[str]:
    """Every paragraph that must cite evidence: the answer and all section bodies."""
    bodies = [draft.answer, *(s.body for s in draft.sections)]
    return [p.strip() for body in bodies for p in body.split("\n\n") if p.strip()]


def citation_problems(draft: ReportDraft, evidence: list[Evidence]) -> list[str]:
    """Describe each unknown citation id and each paragraph with no citation.

    The messages go back to the model, so say which id or which paragraph.
    """
    known = {e.id for e in evidence}
    problems = []
    for p in paragraphs(draft):
        cited = CITATION.findall(p)
        if not cited:
            problems.append(f'No citation in the paragraph starting "{p[:60]}"')
        problems += [f"[{c}] is not in the evidence" for c in cited if c not in known]
    return problems


def write_report(
    llm: LLM, question: str, evidence: list[Evidence], gaps: list[str], max_repairs: int = 1
) -> ReportDraft:
    """Write the report (`WRITE`), then check it and ask for fixes (`REPAIR`) if needed.

    With no evidence there is nothing to write from: return a report that says so, without
    calling the model. After `max_repairs` failed repairs raise `ReportError`, because a
    report with broken citations is worse than none.
    """
    if not evidence:
        return ReportDraft(
            title=question,
            answer="The library contains no evidence that answers this question.",
            sections=[],
            limitations=gaps or [question],
        )
    prompt = prompts.WRITE.format(
        question=question,
        evidence="\n".join(f'[{e.id}] ({e.source_id}) {e.claim} "{e.quote}"' for e in evidence),
        gaps="\n".join(f"- {g}" for g in gaps) or "none",
    )
    messages = [Message.user(prompt)]
    for attempt in range(max_repairs + 1):
        draft = llm.parse(messages, ReportDraft)
        problems = citation_problems(draft, evidence)
        if not problems:
            return draft
        if attempt < max_repairs:
            listed = "\n".join(f"- {p}" for p in problems)
            messages += [
                Message.assistant(draft.model_dump_json()),
                Message.user(prompts.REPAIR.format(problems=listed)),
            ]
    raise ReportError("; ".join(problems))


def render(draft: ReportDraft, evidence: list[Evidence], search: SearchProvider) -> str:
    """The report as Markdown for a reader.

    Readers care about sources, not our evidence ids. Replace [E7] with the number of its
    source, numbering sources in order of first use, and collapse repeats such as [1][1].
    End with a Sources list giving each number, title and document id.
    """
    source_of = {e.id: e.source_id for e in evidence}
    numbers: dict[str, int] = {}

    def cite(match: re.Match[str]) -> str:
        found: list[int] = []
        for evidence_id in CITATION.findall(match[0]):
            source_id = source_of[evidence_id]
            number = numbers.setdefault(source_id, len(numbers) + 1)
            if number not in found:
                found.append(number)
        return "".join(f"[{n}]" for n in found)

    def convert(text: str) -> str:
        return re.sub(r"(?:\[E\d+\])+", cite, text)

    lines = [f"# {draft.title}", "", convert(draft.answer), ""]
    for section in draft.sections:
        lines += [f"## {section.heading}", "", convert(section.body), ""]
    if draft.limitations:
        lines += ["## Limitations", "", *(f"- {x}" for x in draft.limitations), ""]
    if numbers:
        lines += ["## Sources", ""]
        lines += [f"{n}. {search.fetch(s).title} (`{s}`)" for s, n in numbers.items()]
    return "\n".join(lines).rstrip() + "\n"
