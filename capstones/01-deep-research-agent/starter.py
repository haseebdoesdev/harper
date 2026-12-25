"""Your version: public names, and a demo. Write your code in `starter_app/`.

uv run python starter.py                     research the demo question
uv run python starter.py "your question"     research another one
uv run python starter.py --evals             run the eval suite and the release gate
"""

import asyncio
import sys
from pathlib import Path

from offline_researcher_model import DEMO_QUESTION, offline_model
from starter_app.evals import EvalCase, Score, gate, load_cases, run_evals, score
from starter_app.models import (
    Document,
    Evidence,
    Finding,
    Notes,
    NotesDraft,
    PlanDraft,
    Question,
    ReportDraft,
    ResearchResult,
    SearchResult,
    Section,
)
from starter_app.orchestrator import BudgetedLLM, BudgetExceeded, DeepResearcher, research_all
from starter_app.planner import PlanError, clean_questions, make_plan, plan_follow_ups
from starter_app.researcher import make_tools, quote_is_real, research, verify
from starter_app.search import LocalSearch, load_documents, split_paragraphs
from starter_app.writer import (
    ReportError,
    citation_problems,
    collect_evidence,
    render,
    write_report,
)

from aiprep import get_llm

__all__ = [
    "BudgetExceeded",
    "BudgetedLLM",
    "DeepResearcher",
    "Document",
    "EvalCase",
    "Evidence",
    "Finding",
    "LocalSearch",
    "Notes",
    "NotesDraft",
    "PlanDraft",
    "PlanError",
    "Question",
    "ReportDraft",
    "ReportError",
    "ResearchResult",
    "Score",
    "SearchResult",
    "Section",
    "citation_problems",
    "clean_questions",
    "collect_evidence",
    "gate",
    "load_cases",
    "load_documents",
    "make_plan",
    "make_tools",
    "plan_follow_ups",
    "quote_is_real",
    "render",
    "research",
    "research_all",
    "run_evals",
    "score",
    "split_paragraphs",
    "verify",
    "write_report",
]

HERE = Path(__file__).parent
THRESHOLDS = {
    "fact_recall": 0.8,
    "source_recall": 0.8,
    "citation_validity": 1.0,
    "honesty": 1.0,
}


async def main() -> None:
    search = LocalSearch(load_documents(HERE / "corpus"))
    researcher = DeepResearcher(get_llm(fallback=offline_model), search)
    if "--evals" in sys.argv:
        scores = await run_evals(researcher.run, load_cases(HERE / "evals" / "cases.json"), search)
        for s in scores:
            print(
                f"{s.case_id:16} facts {s.fact_recall:.2f}  sources {s.source_recall:.2f}  "
                f"citations {s.citation_validity:.2f}  honesty {s.honesty:.2f}  {s.error}"
            )
        failures = gate(scores, THRESHOLDS)
        print("\nGATE:", "FAILED\n- " + "\n- ".join(failures) if failures else "passed")
        sys.exit(bool(failures))
    result = await researcher.run(sys.argv[1] if len(sys.argv) > 1 else DEMO_QUESTION)
    print(result.markdown)
    rejected = sum(len(n.rejected) for n in result.notes)
    print(f"{len(result.questions)} questions, {len(result.evidence)} pieces of evidence, ", end="")
    print(f"{rejected} rejected, {result.usage.input_tokens + result.usage.output_tokens} tokens")


if __name__ == "__main__":
    asyncio.run(main())
