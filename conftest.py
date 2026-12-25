"""Test plumbing shared by every lab.

Lab tests use the `lab` fixture, which loads `starter.py` (your code) by default, or
`solution.py` when LAB=solution is set:

    uv run pytest modules/03-tools-and-agent-loop/labs/lab01_tool_decorator
    LAB=solution uv run pytest modules/03-tools-and-agent-loop/labs/lab01_tool_decorator
"""

import importlib.util
import os
import sys
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def lab(request):
    target = os.getenv("LAB", "starter")
    folder = Path(request.path).parent
    name = f"{folder.parent.parent.name}_{folder.name}_{target}".replace("-", "_")
    spec = importlib.util.spec_from_file_location(name, folder / f"{target}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclasses and pydantic look the module up by name
    sys.path.insert(0, str(folder))
    try:
        spec.loader.exec_module(module)
        yield module
    finally:
        sys.path.remove(str(folder))


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """Tests never spend money: hide any real credentials."""
    for key in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "LLM_PROVIDER", "LLM_MODEL"):
        monkeypatch.setenv(key, "")
