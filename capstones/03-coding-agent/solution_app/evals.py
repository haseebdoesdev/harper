"""Milestone 5: a small benchmark with hidden tests."""

from __future__ import annotations

import shutil
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from .agent import CodingResult
from .runner import run_tests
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
    return sum(
        line.startswith(("+", "-")) and not line.startswith(("+++ ", "--- "))
        for line in diff.splitlines()
    )


def score_task(task: Task, solve: Callable[[Workspace, str], CodingResult]) -> TaskScore:
    """Solve the task in a fresh copy with `PROTECTED` files, then judge it.

    Copy the hidden tests in only *after* `solve` returns, and run the complete suite.
    Passing the visible tests but not the hidden ones means the fix was fitted to the tests.
    A tampered result scores false for both, whatever the tests say.

    An exception from `solve` gives status `error`, false for both, and zeros.
    """
    with Workspace.copy_of(task.repo, PROTECTED) as workspace:
        try:
            result = solve(workspace, task.prompt)
        except Exception:  # noqa: BLE001 - a crash is a failed task, not a failed run
            return TaskScore(task.id, "error", False, False, 0, 0)
        visible = hidden = False
        if result.status != "tampered":
            visible = run_tests(workspace.root).passed
            shutil.copytree(task.hidden, workspace.root, dirs_exist_ok=True)
            hidden = run_tests(workspace.root).passed
        return TaskScore(
            task.id, result.status, visible, hidden, changed_lines(result.diff), result.steps
        )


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
