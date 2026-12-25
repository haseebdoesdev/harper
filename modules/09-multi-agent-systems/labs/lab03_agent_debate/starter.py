"""Lab 03: do several agents beat one? Voting and debate, measured against their cost. Follow README.md."""
# ruff: noqa: F401 - the imports are the ones the finished lab needs

import asyncio
from collections import Counter
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field

from pydantic import BaseModel, Field, ValidationError
from simulated import QUESTIONS, SimulatedSolver

from aiprep import LLM, LLMError, Usage, get_llm


class Answer(BaseModel):
    reasoning: str = Field(description="The working, in a few short steps")
    answer: str = Field(description="Only the final answer, with no units or extra words")


@dataclass
class Outcome:
    answer: str
    votes: dict[str, int]
    rounds: int
    calls: int
    usage: Usage = field(default_factory=Usage)


def normalize(answer: str) -> str:
    """So that `42`, ` 42. ` and `1,042` count as the votes they are."""
    raise NotImplementedError("Step 1: make equal answers compare equal")


def majority(answers: Sequence[str]) -> tuple[str, dict[str, int]]:
    """The most common answer, plus the count for each. Ties go to the answer given first."""
    raise NotImplementedError("Step 1: count normalized answers and pick a winner")


async def ask(llm: LLM, prompt: str) -> tuple[Answer | None, Usage]:
    """One structured answer with its cost. None when the reply is unusable."""
    raise NotImplementedError("Step 2: one structured answer plus its usage")


async def vote(question: str, llms: Sequence[LLM]) -> Outcome:
    """Every solver answers alone, all at the same time. The majority wins."""
    raise NotImplementedError("Step 3: ask everyone at once, then take the majority")


def revise_prompt(question: str, own: Answer | None, peers: Sequence[Answer]) -> str:
    """Show a solver the other answers without saying whose they are or how many agree."""
    raise NotImplementedError(
        "Step 4: show the question, the solver's answer and its peers' answers"
    )


async def debate(question: str, llms: Sequence[LLM], max_rounds: int = 3) -> Outcome:
    """Answer alone, then revise after reading the others, until all agree or rounds run out."""
    raise NotImplementedError("Step 5: answer, then revise until agreement or max_rounds")


@dataclass
class Score:
    accuracy: float
    calls_per_question: float
    tokens_per_question: float

    @property
    def tokens_per_correct(self) -> float:
        """The number that decides whether an ensemble is worth it."""
        raise NotImplementedError("Step 6: tokens divided by accuracy")


Method = Callable[[str], Awaitable[Outcome]]


async def benchmark(method: Method, questions: dict[str, str]) -> Score:
    """Run a method over questions with known answers."""
    raise NotImplementedError("Step 6: score a method on questions with known answers")


async def compare() -> None:
    settings = {
        "independent errors": {},
        "shared errors": {"shared_bias": 0.9},
        "peers who can verify": {"shared_bias": 0.9, "insight": 0.8},
    }
    print("SIMULATED solvers, 60% accurate alone, 200 questions\n")
    print(
        f"{'setting':<22}{'method':<10}{'accuracy':>9}{'calls':>7}{'tokens':>8}{'per correct':>13}"
    )
    for name, options in settings.items():
        team = [SimulatedSolver(seed, **options) for seed in range(5)]
        methods: dict[str, Method] = {
            "single": lambda q, t=team: vote(q, t[:1]),
            "vote x5": lambda q, t=team: vote(q, t),
            "debate x5": lambda q, t=team: debate(q, t),
        }
        for label, method in methods.items():
            s = await benchmark(method, QUESTIONS)
            print(
                f"{name:<22}{label:<10}{s.accuracy:>9.0%}{s.calls_per_question:>7.1f}"
                f"{s.tokens_per_question:>8.0f}{s.tokens_per_correct:>13.0f}"
            )


async def live_question() -> None:
    llm = get_llm(
        fallback=[
            Answer(reasoning="Half of 48 is 24, plus 48 is 72.", answer="72"),
            Answer(reasoning="48 * 2 = 96, plus 48 is 144.", answer="144"),
            Answer(reasoning="48 in April, 24 in May, 72 total.", answer="72"),
            Answer(reasoning="Still 72.", answer="72"),
            Answer(reasoning="I doubled instead of halving. 48 + 24 = 72.", answer="72"),
            Answer(reasoning="Still 72.", answer="72"),
        ]
    )
    question = "Ana sold 48 clips in April and half as many in May. How many altogether?"
    result = await debate(question, [llm] * 3)
    print(f"\n{question}\n{result.answer} after {result.rounds} rounds, {result.calls} calls")


def main() -> None:
    asyncio.run(compare())
    asyncio.run(live_question())


if __name__ == "__main__":
    main()
