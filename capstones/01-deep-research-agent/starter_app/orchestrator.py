"""Milestone 4: run researchers in parallel, within a budget, and survive failures."""

from __future__ import annotations

import threading
from collections.abc import Callable, Sequence

from aiprep import LLM, LLMResponse, Usage

from .models import Notes, Question, ResearchResult
from .search import SearchProvider


class BudgetExceeded(RuntimeError):
    """A call was refused because the token budget is spent."""


class BudgetedLLM(LLM):
    """Wraps a model, adds up its usage and refuses calls once `limit` tokens are used.

    It is shared by researchers running in different threads, so updates need a lock. The
    check happens before a call, so parallel calls can overshoot the limit slightly.
    """

    def __init__(self, inner: LLM, limit: int):
        self.inner = inner
        self.model = inner.model
        self.limit = limit
        self.usage = Usage()
        self._lock = threading.Lock()

    def complete(self, messages, **kwargs) -> LLMResponse:
        """Raise `BudgetExceeded` if the budget is spent; otherwise call and record usage."""
        raise NotImplementedError("Milestone 4: enforce the budget")


async def research_all(
    questions: Sequence[Question],
    research_one: Callable[[Question], Notes],
    max_parallel: int = 3,
) -> list[Notes]:
    """Run the blocking `research_one` for every question, at most `max_parallel` at once.

    Results come back in the order of `questions`. If one raises, its notes carry the error
    and list the question as a gap: one failed researcher must not lose the others' work.
    """
    raise NotImplementedError("Milestone 4: run researchers in parallel")


class DeepResearcher:
    def __init__(
        self,
        llm: LLM,
        search: SearchProvider,
        *,
        max_questions: int = 4,
        max_rounds: int = 2,
        max_parallel: int = 3,
        token_budget: int = 400_000,
    ):
        self.llm = llm
        self.search = search
        self.max_questions = max_questions
        self.max_rounds = max_rounds
        self.max_parallel = max_parallel
        self.token_budget = token_budget

    async def run(self, question: str) -> ResearchResult:
        """Plan, research, follow up on gaps, then write.

        Researchers get 80% of the token budget and the lead (planning and writing) the rest,
        so that runaway research can never leave nothing to write the report with. After the
        first round, plan follow-ups from the latest round's gaps until there are none or
        `max_rounds` is reached. If the lead cannot plan follow-ups because its budget is
        spent, that is a real failure: let it raise.
        """
        raise NotImplementedError("Milestone 4: connect the stages")
