"""Milestone 2: turn one broad question into a few that can be researched independently."""

from __future__ import annotations

from collections.abc import Iterable

from aiprep import LLM

from .models import Notes, Question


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
    raise NotImplementedError("Milestone 2: clean and cap questions")


def make_plan(llm: LLM, question: str, limit: int = 4) -> list[Question]:
    """Ask for sub-questions (`prompts.PLAN`). Raises `PlanError` if none are usable."""
    raise NotImplementedError("Milestone 2: plan")


def plan_follow_ups(
    llm: LLM, question: str, asked: list[Question], notes: list[Notes], limit: int = 2
) -> list[Question]:
    """Ask for questions that would fill the gaps in `notes` (`prompts.FOLLOW_UP`).

    Returns an empty list, without calling the model, when there are no gaps.
    """
    raise NotImplementedError("Milestone 2: plan follow-ups")
