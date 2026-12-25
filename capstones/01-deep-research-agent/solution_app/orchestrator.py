"""Milestone 4: run researchers in parallel, within a budget, and survive failures."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable, Sequence

from aiprep import LLM, LLMResponse, Usage

from .models import Notes, Question, ResearchResult
from .planner import make_plan, plan_follow_ups
from .researcher import research
from .search import SearchProvider
from .writer import collect_evidence, render, write_report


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
        with self._lock:
            used = self.usage.input_tokens + self.usage.output_tokens
        if used >= self.limit:
            raise BudgetExceeded(f"used {used} of {self.limit} tokens")
        response = self.inner.complete(messages, **kwargs)
        with self._lock:
            self.usage += response.usage
        return response


async def research_all(
    questions: Sequence[Question],
    research_one: Callable[[Question], Notes],
    max_parallel: int = 3,
) -> list[Notes]:
    """Run the blocking `research_one` for every question, at most `max_parallel` at once.

    Results come back in the order of `questions`. If one raises, its notes carry the error
    and list the question as a gap: one failed researcher must not lose the others' work.
    """
    slots = asyncio.Semaphore(max_parallel)

    async def run(question: Question) -> Notes:
        async with slots:
            try:
                return await asyncio.to_thread(research_one, question)
            except Exception as e:  # noqa: BLE001 - isolate any researcher failure
                return Notes(question, gaps=[question.text], error=f"{type(e).__name__}: {e}")

    return list(await asyncio.gather(*(run(q) for q in questions)))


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
        for_research = BudgetedLLM(self.llm, self.token_budget * 8 // 10)
        for_lead = BudgetedLLM(self.llm, self.token_budget - for_research.limit)

        questions = await asyncio.to_thread(make_plan, for_lead, question, self.max_questions)
        asked: list[Question] = []
        notes: list[Notes] = []
        for round_number in range(1, self.max_rounds + 1):
            latest = await research_all(
                questions, lambda q: research(for_research, self.search, q), self.max_parallel
            )
            asked += questions
            notes += latest
            if round_number == self.max_rounds:
                break
            questions = await asyncio.to_thread(plan_follow_ups, for_lead, question, asked, latest)
            if not questions:
                break

        evidence = collect_evidence(notes)
        gaps = [gap for n in notes for gap in n.gaps]
        draft = await asyncio.to_thread(write_report, for_lead, question, evidence, gaps)
        return ResearchResult(
            question=question,
            questions=asked,
            notes=notes,
            evidence=evidence,
            draft=draft,
            markdown=render(draft, evidence, self.search),
            usage=for_research.usage + for_lead.usage,
        )
