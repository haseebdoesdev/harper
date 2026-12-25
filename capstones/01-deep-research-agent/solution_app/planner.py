"""Milestone 2: turn one broad question into a few that can be researched independently."""

from __future__ import annotations

from collections.abc import Iterable

from aiprep import LLM

from . import prompts
from .models import Notes, PlanDraft, Question


class PlanError(RuntimeError):
    """The model produced no usable plan."""


def clean_questions(
    texts: Iterable[str], limit: int, asked: Iterable[Question] = ()
) -> list[Question]:
    """Turn model output into questions our code can rely on.

    Strip whitespace, drop blanks and any question already asked (ignoring case and a
    trailing `?`), keep at most `limit`, and number them Q1, Q2, ... continuing after
    `asked`. The prompt asks for a limit; this enforces it.
    """
    asked = list(asked)

    def key(text: str) -> str:
        return " ".join(text.lower().rstrip("? ").split())

    seen = {key(q.text) for q in asked}
    questions: list[Question] = []
    for text in texts:
        if len(questions) == limit:
            break
        if key(text) and key(text) not in seen:
            seen.add(key(text))
            questions.append(Question(f"Q{len(asked) + len(questions) + 1}", text.strip()))
    return questions


def make_plan(llm: LLM, question: str, limit: int = 4) -> list[Question]:
    """Ask for sub-questions (`prompts.PLAN`). Raises `PlanError` if none are usable."""
    draft = llm.parse(prompts.PLAN.format(question=question, limit=limit), PlanDraft)
    questions = clean_questions(draft.questions, limit)
    if not questions:
        raise PlanError("the planner returned no usable questions")
    return questions


def plan_follow_ups(
    llm: LLM, question: str, asked: list[Question], notes: list[Notes], limit: int = 2
) -> list[Question]:
    """Ask for questions that would fill the gaps in `notes` (`prompts.FOLLOW_UP`).

    Returns an empty list, without calling the model, when there are no gaps.
    """
    gaps = [gap for n in notes for gap in n.gaps]
    if not gaps:
        return []
    prompt = prompts.FOLLOW_UP.format(
        question=question,
        limit=limit,
        asked="\n".join(f"- {q.text}" for q in asked),
        gaps="\n".join(f"- {g}" for g in gaps),
    )
    return clean_questions(llm.parse(prompt, PlanDraft).questions, limit, asked)
