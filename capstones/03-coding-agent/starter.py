"""Your version: public names, and a demo. Write your code in `starter_app/`.

uv run python starter.py                          fix one practice task and show the diff
uv run python starter.py --evals                  score every practice task
uv run python starter.py path/to/repo "the task"  work on a copy of your own repository

The agent works on a temporary copy and never changes your files. But the tests it runs execute
code written by a model with your permissions: read the README's section on sandboxing first.
"""

import sys
from pathlib import Path

from offline_coding_model import offline_model_for
from starter_app.agent import CodingAgent, CodingResult
from starter_app.evals import (
    PROTECTED,
    Task,
    TaskScore,
    changed_lines,
    load_tasks,
    report,
    score_task,
)
from starter_app.runner import clean_environment, run_tests, shorten
from starter_app.tools import make_tools
from starter_app.workspace import MAX_LINES, MAX_MATCHES, Workspace, WorkspaceError

from aiprep import FakeLLM, get_llm

__all__ = [
    "MAX_LINES",
    "MAX_MATCHES",
    "PROTECTED",
    "CodingAgent",
    "CodingResult",
    "Task",
    "TaskScore",
    "Workspace",
    "WorkspaceError",
    "changed_lines",
    "clean_environment",
    "load_tasks",
    "make_tools",
    "offline_model_for",
    "report",
    "run_tests",
    "score_task",
    "shorten",
]

TASKS = Path(__file__).parent / "tasks"


def main() -> None:
    llm = get_llm(fallback=[])

    def solve(workspace: Workspace, prompt: str) -> CodingResult:
        # Offline, each practice task has its own recording.
        model = offline_model_for(workspace.files()) if isinstance(llm, FakeLLM) else llm
        return CodingAgent(model).solve(workspace, prompt)

    tasks = load_tasks(TASKS)
    if "--evals" in sys.argv:
        print(report([score_task(t, solve) for t in tasks]))
        return
    if len(sys.argv) == 3:
        if isinstance(llm, FakeLLM):
            sys.exit("Working on your own repository needs a real model: see .env.example")
        repo, prompt = Path(sys.argv[1]), sys.argv[2]
    else:
        task = next(t for t in tasks if t.id == "slugify-bug")
        repo, prompt = task.repo, task.prompt
    print(f"Task: {prompt}")
    with Workspace.copy_of(repo, PROTECTED) as workspace:
        result = solve(workspace, prompt)
    print(f"{result.status} after {result.attempts} attempts and {result.steps} model calls\n")
    print(f"{result.summary}\n\n{result.diff}")


if __name__ == "__main__":
    main()
