"""Lab 00.1: your first agent, a study coach that plans how long the course will take you."""

from aiprep import LLM, Tool, call, get_llm, tool

SYSTEM = (
    "You are a study coach for an AI engineering course. "
    "Use the tools for every number you state. Never estimate hours yourself. "
    "Answer in one or two sentences."
)

COURSE_HOURS = {
    "llm fundamentals": 10,
    "prompting": 7,
    "agents": 11,
    "rag": 12,
    "production": 12,
}


def ask(llm: LLM, question: str) -> str:
    """Send one question to the model and return its text."""
    raise NotImplementedError("Step 1: call llm.complete and return the text")


@tool
def module_hours(topic: str) -> int:
    """Look up how many study hours one course topic takes."""
    raise NotImplementedError("Step 2: look the topic up, ignoring case and outer spaces")


@tool
def weeks_needed(total_hours: float, hours_per_week: float) -> int:
    """Convert a number of study hours into whole weeks, rounded up."""
    raise NotImplementedError("Step 2: divide and round up")


def run_tool(tools: list[Tool], name: str, args: dict) -> tuple[str, bool]:
    """Run the named tool. Return (text for the model, whether it failed)."""
    raise NotImplementedError("Step 3: find the tool, run it, turn exceptions into text")


def run_agent(llm: LLM, tools: list[Tool], task: str, max_steps: int = 8) -> str:
    """Let the model call tools until it answers. Raise RuntimeError after `max_steps`."""
    raise NotImplementedError("Step 4: the agent loop")


def main() -> None:
    llm = get_llm(
        fallback=[
            "A token is a small chunk of text, often part of a word, that a model reads and writes.",
            [call("module_hours", topic="agents"), call("module_hours", topic="RAG")],
            call("weeks_needed", total_hours=23, hours_per_week=6),
            "Agents and RAG take 23 hours together, so plan on 4 weeks at 6 hours a week.",
        ]
    )
    print("Plain question:", ask(llm, "In one sentence, what is a token in a language model?"))
    task = "I can study 6 hours a week. How long will the agents and RAG topics take me?"
    print("\nAgent task:", task)
    print("Answer:", run_agent(llm, [module_hours, weeks_needed], task))


if __name__ == "__main__":
    main()
