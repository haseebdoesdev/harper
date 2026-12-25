"""Milestone 6: measure the whole system on questions with known answers."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from .models import ResearchResult
from .researcher import quote_is_real
from .search import SearchProvider
from .writer import CITATION, paragraphs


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
    body = "\n\n".join(paragraphs(result.draft))
    evidence = {e.id: e for e in result.evidence}
    cited_ids = set(CITATION.findall(body))
    cited = [evidence[i] for i in cited_ids if i in evidence]
    valid = sum(quote_is_real(e.quote, search.fetch(e.source_id)) for e in cited)
    stated = sum(any(s.lower() in body.lower() for s in spellings) for spellings in case.facts)
    cited_sources = {e.source_id for e in cited}
    return Score(
        case_id=case.id,
        fact_recall=_share(stated, len(case.facts)),
        source_recall=_share(len(cited_sources & set(case.sources)), len(case.sources)),
        citation_validity=_share(valid, len(cited_ids)),
        honesty=float(case.answerable or (bool(result.draft.limitations) and not cited_ids)),
    )


async def run_evals(
    ask: Callable[[str], Awaitable[ResearchResult]], cases: list[EvalCase], search: SearchProvider
) -> list[Score]:
    """Score every case in turn. A case that raises scores zero and records the error."""
    scores = []
    for case in cases:
        try:
            scores.append(score(await ask(case.question), case, search))
        except Exception as e:  # noqa: BLE001 - a crash is a failed case, not a failed run
            scores.append(Score(case.id, 0, 0, 0, 0, f"{type(e).__name__}: {e}"))
    return scores


def gate(scores: list[Score], thresholds: dict[str, float]) -> list[str]:
    """Compare the mean of each metric with its threshold and describe every shortfall.

    An empty list means the release can go ahead. No scores at all is a failure: a gate
    that passes because nothing ran is worse than no gate.
    """
    if not scores:
        return ["no eval cases ran"]
    failures = []
    for metric, minimum in thresholds.items():
        mean = sum(getattr(s, metric) for s in scores) / len(scores)
        if mean < minimum:
            failures.append(f"{metric} is {mean:.2f}, below {minimum:.2f}")
    return failures
