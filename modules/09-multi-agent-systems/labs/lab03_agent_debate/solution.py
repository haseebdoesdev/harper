"""Lab 03: do several agents beat one? Voting and debate, measured against their cost."""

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
    return answer.strip().rstrip(".").replace(",", "").lower()


def majority(answers: Sequence[str]) -> tuple[str, dict[str, int]]:
    """The most common answer, plus the count for each. Ties go to the answer given first."""
    if not answers:
        raise LLMError("no solver produced an answer")
    votes = Counter(normalize(a) for a in answers)
    return votes.most_common(1)[0][0], dict(votes)


async def ask(llm: LLM, prompt: str) -> tuple[Answer | None, Usage]:
    """One structured answer with its cost. None when the reply is unusable."""
    response = await llm.acomplete(prompt, schema=Answer)
    if response.stop_reason != "end_turn":
        return None, response.usage
    try:
        return Answer.model_validate_json(response.text), response.usage
    except ValidationError:
        return None, response.usage


async def vote(question: str, llms: Sequence[LLM]) -> Outcome:
    """Every solver answers alone, all at the same time. The majority wins."""
    results = await asyncio.gather(*(ask(m, f"{question}\nWork it out.") for m in llms))
    winner, votes = majority([a.answer for a, _ in results if a])
    return Outcome(winner, votes, 1, len(llms), sum((u for _, u in results), Usage()))


def revise_prompt(question: str, own: Answer | None, peers: Sequence[Answer]) -> str:
    """Show a solver the other answers without saying whose they are or how many agree."""
    shown = "\n\n".join(f"Peer answer: {p.answer}\nPeer reasoning: {p.reasoning}" for p in peers)
    mine = f"Your previous answer: {own.answer}\nYour reasoning: {own.reasoning}\n\n" if own else ""
    return (
        f"{question}\n\n{mine}{shown}\n\n"
        "Check every line of reasoning, including your own, and find the first step that is "
        "wrong. Change your answer only if you can name an error in it. Agreement among peers "
        "is not evidence."
    )


async def debate(question: str, llms: Sequence[LLM], max_rounds: int = 3) -> Outcome:
    """Answer alone, then revise after reading the others, until all agree or rounds run out."""
    results = await asyncio.gather(*(ask(m, f"{question}\nWork it out.") for m in llms))
    current = [a for a, _ in results]
    usage, calls, rounds = sum((u for _, u in results), Usage()), len(llms), 1
    while rounds < max_rounds:
        given = [normalize(a.answer) for a in current if a]
        if len(given) == len(llms) and len(set(given)) == 1:
            break
        prompts = [
            revise_prompt(question, own, [p for j, p in enumerate(current) if p and j != i])
            for i, own in enumerate(current)
        ]
        results = await asyncio.gather(*(ask(m, p) for m, p in zip(llms, prompts, strict=True)))
        # A solver whose revision is unusable keeps the answer it had.
        current = [new or old for (new, _), old in zip(results, current, strict=True)]
        usage += sum((u for _, u in results), Usage())
        calls, rounds = calls + len(llms), rounds + 1
    winner, votes = majority([a.answer for a in current if a])
    return Outcome(winner, votes, rounds, calls, usage)


@dataclass
class Score:
    accuracy: float
    calls_per_question: float
    tokens_per_question: float

    @property
    def tokens_per_correct(self) -> float:
        """The number that decides whether an ensemble is worth it."""
        return self.tokens_per_question / self.accuracy if self.accuracy else float("inf")


Method = Callable[[str], Awaitable[Outcome]]


async def benchmark(method: Method, questions: dict[str, str]) -> Score:
    """Run a method over questions with known answers."""
    outcomes = {q: await method(q) for q in questions}
    n = len(questions)
    right = sum(o.answer == normalize(questions[q]) for q, o in outcomes.items())
    tokens = sum(o.usage.input_tokens + o.usage.output_tokens for o in outcomes.values())
    return Score(right / n, sum(o.calls for o in outcomes.values()) / n, tokens / n)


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
