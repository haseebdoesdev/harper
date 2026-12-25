"""Milestone 5: a small benchmark with hidden tests."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from .agent import CodingResult
from .workspace import Workspace

PROTECTED = ("test_*.py", "conftest.py")


@dataclass(frozen=True)
class Task:
    """`repo/` is what the agent sees. `hidden/` holds tests that it never sees."""

    id: str
    prompt: str
    repo: Path
    hidden: Path


@dataclass(frozen=True)
class TaskScore:
    task_id: str
    status: str
    visible: bool
    """The tests the agent could see pass."""
    hidden: bool
    """The hidden tests pass too. This is the score that counts."""
    changed_lines: int
    steps: int


def load_tasks(folder: Path) -> list[Task]:
    """One task per subfolder: `task.md`, `repo/` and `hidden/`. Provided."""
    return [
        Task(p.name, (p / "task.md").read_text(encoding="utf-8"), p / "repo", p / "hidden")
        for p in sorted(folder.iterdir())
        if (p / "task.md").exists()
    ]


def changed_lines(diff: str) -> int:
    """Added plus removed lines, not counting the `+++` and `---` file headers."""
    raise NotImplementedError("Milestone 5: count changed lines")


def score_task(task: Task, solve: Callable[[Workspace, str], CodingResult]) -> TaskScore:
    """Solve the task in a fresh copy with `PROTECTED` files, then judge it.

    Copy the hidden tests in only *after* `solve` returns, and run the complete suite.
    Passing the visible tests but not the hidden ones means the fix was fitted to the tests.
    A tampered result scores false for both, whatever the tests say.

    An exception from `solve` gives status `error`, false for both, and zeros.
    """
    raise NotImplementedError("Milestone 5: score one task")


def report(scores: Sequence[TaskScore]) -> str:
    """A table of scores with a total. Provided."""
    lines = [f"{'task':16} {'status':9} {'visible':8} {'hidden':7} {'lines':>5} {'steps':>5}"]
    for s in scores:
        visible, hidden = ("pass" if ok else "FAIL" for ok in (s.visible, s.hidden))
        lines.append(
            f"{s.task_id:16} {s.status:9} {visible:8} {hidden:7} {s.changed_lines:5} {s.steps:5}"
        )
    lines.append(f"\nsolved {sum(s.hidden for s in scores)} of {len(scores)} (hidden tests)")
    return "\n".join(lines)
