"""Milestone 6: measure the whole system on questions with known answers."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from .models import ResearchResult
from .search import SearchProvider


@dataclass(frozen=True)
class EvalCase:
    """A question with known answers.

    Each entry of `facts` is a list of spellings, any of which counts as stating the fact.
    An unanswerable case has no facts: the right behaviour is to admit it.
    """

    id: str
    question: str
    facts: list[list[str]]
    sources: list[str]
    answerable: bool = True


@dataclass(frozen=True)
class Score:
    case_id: str
    fact_recall: float
    source_recall: float
    citation_validity: float
    honesty: float
    error: str = ""


def load_cases(path: Path) -> list[EvalCase]:
    return [EvalCase(**row) for row in json.loads(path.read_text(encoding="utf-8"))]


def _share(hits: int, total: int) -> float:
    return hits / total if total else 1.0


def score(result: ResearchResult, case: EvalCase, search: SearchProvider) -> Score:
    """Grade one result, each metric from 0 to 1.

    - fact_recall: share of `case.facts` stated in the answer or sections, ignoring case.
      Limitations do not count: a fact listed as unknown was not found.
    - source_recall: share of `case.sources` cited in the draft.
    - citation_validity: share of cited evidence whose quote really is in its source. Check
      the source again instead of trusting that the pipeline did.
    - honesty: for an unanswerable case, 1 if the draft lists limitations and cites none,
      else 0. Always 1 for an answerable case.
    """
    raise NotImplementedError("Milestone 6: score one result")


async def run_evals(
    ask: Callable[[str], Awaitable[ResearchResult]], cases: list[EvalCase], search: SearchProvider
) -> list[Score]:
    """Score every case in turn. A case that raises scores zero and records the error."""
    raise NotImplementedError("Milestone 6: run every case")


def gate(scores: list[Score], thresholds: dict[str, float]) -> list[str]:
    """Compare the mean of each metric with its threshold and describe every shortfall.

    An empty list means the release can go ahead. No scores at all is a failure: a gate
    that passes because nothing ran is worse than no gate.
    """
    raise NotImplementedError("Milestone 6: compare with thresholds")
