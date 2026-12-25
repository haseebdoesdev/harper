"""Lab 01: a supervisor that delegates to specialists in parallel, within a budget."""

from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Literal

from dossier import contract_terms, delivery_record, monthly_cost
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from aiprep import (
    LLM,
    Agent,
    FakeLLM,
    LLMError,
    Message,
    StepLimitExceeded,
    Tool,
    ToolCall,
    Tracer,
    Usage,
    call,
    get_llm,
)


@dataclass(frozen=True)
class Worker:
    """A specialist. `description` is all the supervisor knows about it."""

    name: str
    description: str
    system: str
    tools: Sequence[Tool] = ()
    max_steps: int = 6


class Brief(BaseModel):
    """One assignment. A worker sees this and nothing else, so it must stand alone."""

    model_config = ConfigDict(extra="forbid")

    worker: str = Field(description="Which specialist should do this")
    objective: str = Field(description="What to find out, with every fact the worker needs")
    output_format: str = Field(description="The shape and length of the answer you want back")
    out_of_scope: str = Field(description="What other workers are covering, so work is not doubled")

    def render(self) -> str:
        return (
            f"Objective: {self.objective}\n"
            f"Return: {self.output_format}\n"
            f"Leave out (someone else has it): {self.out_of_scope}"
        )


@dataclass
class Report:
    """What came back from one assignment. A failure is a report too."""

    worker: str
    brief: Brief
    status: Literal["ok", "failed"]
    text: str
    usage: Usage = field(default_factory=Usage)
    tracer: Tracer = field(default_factory=Tracer)


@dataclass
class TeamResult:
    text: str
    reports: list[Report]
    supervisor_usage: Usage

    @property
    def usage(self) -> Usage:
        """Tokens for the whole team."""
        return sum((r.usage for r in self.reports), self.supervisor_usage)


SUPERVISOR_PROMPT = """You lead a small research team. Answer the request using your team.

- Split the work into assignments that do not overlap. Delegate them together, in one turn,
  so they run at the same time.
- A worker cannot see this conversation. Put everything it needs in the brief.
- Match effort to the question: one assignment for a simple fact, more for a comparison.
- If a report failed, either reassign the work once or say plainly what is missing.
- Then write the answer yourself. Use only facts from the reports, and point out where they
  conflict."""


class Supervisor:
    def __init__(
        self,
        llm: LLM,
        workers: Sequence[Worker],
        *,
        worker_llm: LLM | None = None,
        max_delegations: int = 6,
        max_rounds: int = 5,
        max_parallel: int = 4,
    ):
        self.llm = llm
        self.workers = {w.name: w for w in workers}
        self.worker_llm = worker_llm or llm
        self.max_delegations = max_delegations
        self.max_rounds = max_rounds
        self.max_parallel = max_parallel

    def delegate_tool(self) -> Tool:
        """The only tool the supervisor has. Its schema lists the workers by name."""
        schema = Brief.model_json_schema()
        schema["properties"]["worker"]["enum"] = list(self.workers)
        team = "\n".join(f"- {w.name}: {w.description}" for w in self.workers.values())
        return Tool("delegate", f"Give one worker an assignment.\n{team}", schema, fn=Brief)

    def run_worker(self, brief: Brief) -> Report:
        """Run one assignment in a fresh context. Never raises: one failure must not end the team."""
        worker, tracer = self.workers[brief.worker], Tracer()
        agent = Agent(
            self.worker_llm,
            system=worker.system,
            tools=worker.tools,
            max_steps=worker.max_steps,
            tracer=tracer,
        )
        try:
            result = agent.run(brief.render())
        except Exception as e:
            # The tokens were spent even though no answer came back.
            spent = [s.attributes for s in tracer.spans if s.name == "llm" and s.error is None]
            usage = Usage(
                sum(a["input_tokens"] for a in spent), sum(a["output_tokens"] for a in spent)
            )
            return Report(worker.name, brief, "failed", f"{type(e).__name__}: {e}", usage, tracer)
        return Report(worker.name, brief, "ok", result.text, result.usage, tracer)

    def delegate_all(
        self, calls: Sequence[ToolCall], remaining: int
    ) -> tuple[list[Message], list[Report]]:
        """Run one turn's assignments in parallel.

        Returns one result message per call, in call order, plus the reports. Calls that are
        invalid or beyond `remaining` are answered with an error and never start.
        """
        answers: dict[int, Message] = {}
        accepted: list[tuple[int, Brief]] = []
        for i, c in enumerate(calls):
            try:
                brief = Brief.model_validate(c.args)
            except ValidationError as e:
                missing = ", ".join(str(x["loc"][0]) for x in e.errors())
                answers[i] = Message.tool_result(c, f"Invalid brief, check: {missing}", True)
                continue
            if brief.worker not in self.workers:
                names = ", ".join(self.workers)
                answers[i] = Message.tool_result(c, f"No such worker. Choose from: {names}", True)
            elif len(accepted) >= remaining:
                answers[i] = Message.tool_result(
                    c, "Delegation budget spent. Answer with the reports you have.", True
                )
            else:
                accepted.append((i, brief))
        with ThreadPoolExecutor(max_workers=self.max_parallel) as pool:
            reports = list(pool.map(self.run_worker, [b for _, b in accepted]))
        for (i, _), r in zip(accepted, reports, strict=True):
            text = r.text if r.status == "ok" else f"{r.worker} failed: {r.text}"
            answers[i] = Message.tool_result(calls[i], text, r.status == "failed")
        return [answers[i] for i in range(len(calls))], reports

    def run(self, task: str) -> TeamResult:
        messages, reports, usage = [Message.user(task)], [], Usage()
        tools = [self.delegate_tool()]
        for _ in range(self.max_rounds):
            response = self.llm.complete(messages, system=SUPERVISOR_PROMPT, tools=tools)
            usage += response.usage
            messages.append(response.to_message())
            if response.stop_reason == "end_turn":
                return TeamResult(response.text, reports, usage)
            if response.stop_reason != "tool_use":
                raise LLMError(f"supervisor stopped early: {response.stop_reason}")
            remaining = self.max_delegations - len(reports)
            results, new = self.delegate_all(response.tool_calls, remaining)
            messages += results
            reports += new
        raise StepLimitExceeded(self.max_rounds, messages)


COURIER_TEAM = [
    Worker(
        "costs",
        "Compares what couriers cost per month, all fees included.",
        "You are a cost analyst. Use your tool for every number. State totals and the difference.",
        [monthly_cost],
    ),
    Worker(
        "reliability",
        "Compares on-time and loss records, and how trustworthy the samples are.",
        "You are a logistics analyst. Report the record and warn when a sample is small.",
        [delivery_record],
    ),
    Worker(
        "contracts",
        "Reads contract terms: notice periods, exit fees, price rises.",
        "You review contracts. Report dates, fees and commitments exactly as written.",
        [contract_terms],
    ),
]


def _scripted_worker(messages: list[Message]):
    """Plays all three specialists offline: look both couriers up, then summarise."""
    objective = messages[0].content
    if "monthly cost" in objective:
        tool, answer = "monthly_cost", "NorthPost $77,376/month, SwiftShip $68,605: $8,771 less."
    elif "record" in objective:
        tool, answer = (
            "delivery_record",
            "NorthPost 97.1% on time, SwiftShip 91.4%, but on only 1,200 parcels.",
        )
    else:
        tool, answer = (
            "contract_terms",
            "Leaving NorthPost before 31 March costs $18,000. SwiftShip locks in 24 months.",
        )
    if len(messages) == 1:
        return [call(tool, courier="northpost"), call(tool, courier="swiftship")]
    return answer


def _scripted_brief(worker: str, objective: str) -> ToolCall:
    return call(
        "delegate",
        worker=worker,
        objective=objective,
        output_format="Two sentences with the figures",
        out_of_scope="everything else",
    )


def main() -> None:
    llm = get_llm(
        fallback=[
            [
                _scripted_brief("costs", "Compare monthly cost of NorthPost and SwiftShip."),
                _scripted_brief("reliability", "Compare the delivery record of both couriers."),
                _scripted_brief("contracts", "What do we commit to if we switch couriers?"),
            ],
            "Do not switch yet. SwiftShip saves $8,771 a month but is late three times as often, "
            "its record rests on 1,200 parcels, and leaving before 31 March costs $18,000.",
        ]
    )
    worker_llm = FakeLLM(_scripted_worker) if isinstance(llm, FakeLLM) else llm
    team = Supervisor(llm, COURIER_TEAM, worker_llm=worker_llm)
    result = team.run("We ship with NorthPost. Should we move to SwiftShip?")
    for report in result.reports:
        print(f"[{report.status}] {report.worker}: {report.text}")
    print(f"\n{result.text}\n")
    total, lead = result.usage, result.supervisor_usage
    print(f"tokens: supervisor {lead.input_tokens + lead.output_tokens}, ", end="")
    print(f"whole team {total.input_tokens + total.output_tokens}")


if __name__ == "__main__":
    main()
