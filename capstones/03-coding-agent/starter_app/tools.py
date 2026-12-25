"""Milestone 3a: the agent's tools."""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from aiprep import Tool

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
    raise NotImplementedError("Milestone 3: build the six tools")
