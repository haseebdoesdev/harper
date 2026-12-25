"""Milestone 3a: the agent's tools."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from aiprep import Tool, tool

from .runner import run_tests as run_pytest
from .workspace import Workspace

RelativePath = Annotated[str, Field(description="Path relative to the repository root")]


def make_tools(workspace: Workspace, timeout: float = 30) -> list[Tool]:
    """The tools `list_files`, `read_file`, `search_code`, `edit_file`, `create_file`, `run_tests`.

    Each is a thin wrapper over `Workspace` or `runner`. The descriptions are what the model
    sees, so say when to use each tool and what its limits are. `run_tests` returns `PASSED`
    or `FAILED` on the first line, then the output.

    There is deliberately no general shell tool. Each tool here can do one thing, which
    makes it possible to say what the agent can and cannot do.
    """

    @tool
    def list_files() -> str:
        """List every file in the repository."""
        return "\n".join(workspace.files())

    @tool
    def read_file(
        path: RelativePath,
        start: Annotated[int, Field(description="First line to show")] = 1,
        end: Annotated[int | None, Field(description="Last line; omit for the rest")] = None,
    ) -> str:
        """Read a file with line numbers. The numbers and tabs are not part of the file."""
        return workspace.read(path, start, end)

    @tool
    def search_code(
        pattern: Annotated[str, Field(description="A Python regular expression")],
    ) -> str:
        """Find matching lines in all files. Use it to find definitions and callers."""
        return workspace.search(pattern)

    @tool
    def edit_file(
        path: RelativePath,
        old: Annotated[str, Field(description="Exact text to replace. Must occur once")],
        new: Annotated[str, Field(description="The replacement")],
    ) -> str:
        """Change part of a file. Read it first, and keep the change as small as the fix allows."""
        return workspace.edit(path, old, new)

    @tool
    def create_file(path: RelativePath, content: str) -> str:
        """Create a new file. Fails if it already exists."""
        return workspace.create(path, content)

    @tool
    def run_tests(
        target: Annotated[str, Field(description="A test file or test id; empty for all")] = "",
    ) -> str:
        """Run the tests. Do it before your first change, and after every change."""
        result = run_pytest(workspace.root, target, timeout)
        return f"{'PASSED' if result.passed else 'FAILED'}\n{result.output}"

    return [list_files, read_file, search_code, edit_file, create_file, run_tests]
