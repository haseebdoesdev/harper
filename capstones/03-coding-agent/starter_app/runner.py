"""Milestone 2: run the tests with limits.

THIS IS NOT A SANDBOX. The tests execute code that a model wrote, with your user's permissions.
It can read your files and use the network. The limits here stop accidents, such as an endless
loop. They do not stop hostile code. For anything you do not trust, run the whole workspace in a
container or virtual machine with no network and no credentials (see the README).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

MAX_OUTPUT = 6_000


@dataclass(frozen=True)
class TestRun:
    passed: bool
    output: str


def shorten(text: str, limit: int = MAX_OUTPUT) -> str:
    """Text of at most `limit` characters plus a marker, keeping the start and the end.

    Test output names the failure at the top and sums up at the bottom. The middle is the
    part to lose. The marker reads `\\n... N characters cut ...\\n`.
    """
    raise NotImplementedError("Milestone 2: shorten long output")


def clean_environment(home: Path) -> dict[str, str]:
    """Only what Python needs. Your real environment holds API keys; do not pass it on."""
    raise NotImplementedError("Milestone 2: build a minimal environment")


def run_tests(root: Path, target: str = "", timeout: float = 30) -> TestRun:
    """Run pytest in `root`, on one file or test if `target` is given.

    Use this Python (`sys.executable -m pytest -q -p no:cacheprovider`), with `root` as the
    working directory and `--rootdir`, no standard input, `clean_environment(root)`, and
    stderr merged into stdout. Never use a shell: `target` comes from the model. For the
    same reason, put `./` in front of it, so that it cannot be read as an option. (The usual
    `--` separator is not enough: pytest acts on `--version` wherever it appears.)

    `passed` is true only for exit code 0. In particular, 5 means that no tests ran.

    Tests may start processes of their own, and killing pytest leaves those running. Start a
    new session and, on timeout, kill the whole process group. Report the timeout in the
    output, as the model can act on it.
    """
    raise NotImplementedError("Milestone 2: run pytest with limits")
