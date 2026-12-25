# ruff: noqa: F401  (imports you will need are already here)
"""Lab 01: an evaluation harness.

Load a dataset, run a system over it several times, grade the outputs, put error bars on
the result, compare two versions, and decide whether a change may ship.
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from aiprep import LLM, Message, get_llm


@dataclass(frozen=True)
class Case:
    """One thing the system should be able to do."""

    id: str
    input: str
    expected: Any
    tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class Grade:
    passed: bool
    reason: str = ""


# The system under test takes the case input and returns text.
System = Callable[[str], str]
Grader = Callable[[Case, str], Grade]


@dataclass
class Trial:
    """One attempt at one case."""

    case_id: str
    output: str
    grades: dict[str, Grade] = field(default_factory=dict)
    error: str | None = None

    @property
    def passed(self) -> bool:
        """True when the system did not crash and every grader passed."""
        return self.error is None and all(g.passed for g in self.grades.values())


@dataclass
class Report:
    cases: list[Case]
    trials: dict[str, list[Trial]]  # case id -> one entry per attempt

    def case_rate(self, case_id: str) -> float:
        """Fraction of attempts at this case that passed."""
        trials = self.trials[case_id]
        return sum(t.passed for t in trials) / len(trials)

    @property
    def pass_rate(self) -> float:
        """Mean of the per-case pass rates."""
        return sum(self.case_rate(c.id) for c in self.cases) / len(self.cases)

    def pass_at_k(self) -> float:
        """Fraction of cases that passed at least once."""
        raise NotImplementedError("Step 4: passed at least once")

    def pass_all_k(self) -> float:
        """Fraction of cases that passed every time (often written pass^k)."""
        raise NotImplementedError("Step 4: passed every time")

    def by_tag(self) -> dict[str, float]:
        """Pass rate for each tag, so an average cannot hide a weak area."""
        raise NotImplementedError("Step 4: pass rate per tag")


def load_cases(path: str | Path) -> list[Case]:
    """Read cases from a JSON Lines file.

    Blank lines are skipped. Raises ValueError, naming the line number, for invalid JSON, a
    missing `id`, `input` or `expected`, or a repeated id. Raises ValueError for an empty file.
    """
    raise NotImplementedError("Step 1: read and validate the dataset")


def json_field(name: str) -> Grader:
    """A grader that checks one field of a JSON output against `case.expected[name]`.

    Output that is not a JSON object is a failed grade with a reason, never an exception.
    """
    raise NotImplementedError("Step 2: return a grader")


def run_eval(
    system: System,
    cases: Sequence[Case],
    graders: dict[str, Grader],
    *,
    trials: int = 1,
    workers: int = 8,
) -> Report:
    """Attempt every case `trials` times, in parallel.

    A system that raises has failed that attempt: record the error and carry on. A *grader*
    that raises is a bug in the eval, so let it propagate.
    """
    raise NotImplementedError("Step 3: run every case and grade it")


def wilson_interval(passed: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """The 95% Wilson score interval for a pass rate.

    Unlike `p ± z * sqrt(p(1-p)/n)`, it stays inside [0, 1] and is not zero-width at 100%.
    """
    raise NotImplementedError("Step 5: confidence interval")


@dataclass(frozen=True)
class Comparison:
    delta: float  # candidate pass rate minus baseline pass rate
    low: float  # 95% confidence interval for delta
    high: float
    regressions: list[str]  # case ids whose pass rate went down
    improvements: list[str]


def compare(baseline: Report, candidate: Report) -> Comparison:
    """Compare two reports case by case.

    Uses the paired standard error: the spread of the per-case *differences*. Raises
    ValueError if the reports do not cover the same cases.
    """
    raise NotImplementedError("Step 6: paired comparison")


def gate(
    comparison: Comparison, *, must_pass: Sequence[str] = (), max_drop: float = 0.02
) -> list[str]:
    """Reasons to block the release. An empty list means it may ship.

    Block when the pass rate drops by more than `max_drop`, or when any `must_pass` case
    regresses, however good the average looks.
    """
    raise NotImplementedError("Step 7: decide whether it may ship")


PROMPT_V1 = """Classify the support ticket. Reply with only a JSON object:
{"category": "billing" | "technical" | "account", "urgent": true | false}"""

PROMPT_V2 = (
    PROMPT_V1
    + """

Choose the category by what is broken, not by the page it happens on: an error on the
invoice page is technical. Urgent means the customer is being harmed right now."""
)


def make_system(llm: LLM, prompt: str) -> System:
    return lambda ticket: llm.complete(ticket, system=prompt).text


def scripted_model(system_prompt: str) -> Callable[[list[Message]], str]:
    """Stands in for a real model offline: keyword rules, better ones for the v2 prompt."""

    def reply(messages: list[Message]) -> str:
        ticket = messages[-1].content.lower()
        technical = any(w in ticket for w in ("error", "crash", "down"))
        billing = any(w in ticket for w in ("invoice", "charged", "receipt", "refund", "price"))
        better = system_prompt == PROMPT_V2
        order = [("technical", technical), ("billing", billing)]
        category = next((c for c, hit in (order if better else order[::-1]) if hit), "account")
        words = ("today", "now", "urgent") if not better else ("today", "now")
        return json.dumps({"category": category, "urgent": any(w in ticket for w in words)})

    return reply


def show(name: str, report: Report) -> None:
    n = len(report.cases)
    low, high = wilson_interval(round(report.pass_rate * n), n)
    print(f"{name}: {report.pass_rate:.0%} of {n} cases, 95% CI {low:.0%} to {high:.0%}")
    print("  by tag:", ", ".join(f"{t} {r:.0%}" for t, r in report.by_tag().items()))
    for trials in report.trials.values():
        for t in trials:
            if not t.passed:
                why = t.error or "; ".join(g.reason for g in t.grades.values() if not g.passed)
                print(f"  FAIL {t.case_id}: {why}")


def main() -> None:
    cases = load_cases(Path(__file__).parent / "data" / "tickets.jsonl")
    graders = {"category": json_field("category"), "urgent": json_field("urgent")}
    reports = {}
    for name, prompt in (("v1", PROMPT_V1), ("v2", PROMPT_V2)):
        llm = get_llm(fallback=scripted_model(prompt))
        reports[name] = run_eval(make_system(llm, prompt), cases, graders)
        show(name, reports[name])
    result = compare(reports["v1"], reports["v2"])
    print(f"\nv2 - v1: {result.delta:+.1%}, 95% CI {result.low:+.1%} to {result.high:+.1%}")
    print("fixed:", result.improvements, " broke:", result.regressions)
    print("gate:", gate(result, must_pass=["tech-02", "acct-02"]) or "may ship")


if __name__ == "__main__":
    main()
