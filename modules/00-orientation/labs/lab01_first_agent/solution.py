"""Lab 00.1: your first agent, a study coach that plans how long the course will take you."""

import math

from aiprep import LLM, Message, Tool, call, get_llm, tool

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
    return llm.complete(question).text


@tool
def module_hours(topic: str) -> int:
    """Look up how many study hours one course topic takes."""
    key = topic.strip().lower()
    if key not in COURSE_HOURS:
        raise ValueError(f"unknown topic {topic!r}, choose from: {', '.join(COURSE_HOURS)}")
    return COURSE_HOURS[key]


@tool
def weeks_needed(total_hours: float, hours_per_week: float) -> int:
    """Convert a number of study hours into whole weeks, rounded up."""
    if hours_per_week <= 0:
        raise ValueError("hours_per_week must be more than zero")
    return math.ceil(total_hours / hours_per_week)


def run_tool(tools: list[Tool], name: str, args: dict) -> tuple[str, bool]:
    """Run the named tool. Return (text for the model, whether it failed)."""
    by_name = {t.name: t for t in tools}
    if name not in by_name:
        return f"unknown tool {name!r}, available: {', '.join(by_name)}", True
    try:
        return by_name[name].run(args), False
    except Exception as e:
        return str(e), True


def run_agent(llm: LLM, tools: list[Tool], task: str, max_steps: int = 8) -> str:
    """Let the model call tools until it answers. Raise RuntimeError after `max_steps`."""
    messages = [Message.user(task)]
    for _ in range(max_steps):
        response = llm.complete(messages, system=SYSTEM, tools=tools)
        messages.append(response.to_message())
        if not response.tool_calls:
            return response.text
        for tool_call in response.tool_calls:
            text, failed = run_tool(tools, tool_call.name, tool_call.args)
            print(f"  {tool_call.name}({tool_call.args}) -> {text}")
            messages.append(Message.tool_result(tool_call, text, is_error=failed))
    raise RuntimeError(f"no answer after {max_steps} steps")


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
