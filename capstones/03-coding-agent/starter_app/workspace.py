"""Milestone 1: the only files the agent can touch."""

from __future__ import annotations

import difflib
import shutil
import tempfile
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

IGNORED = {".git", ".venv", "__pycache__", ".pytest_cache", "node_modules"}
MAX_LINES = 300
MAX_MATCHES = 50


class WorkspaceError(Exception):
    """A request the workspace refuses. The message tells the model what to do instead."""


class Workspace:
    """A private copy of a repository.

    `protected` holds glob patterns, such as `test_*.py`, for files that may be read but not
    changed. An agent told to make the tests pass will sometimes edit the tests.
    """

    def __init__(self, root: Path, protected: Sequence[str] = ()):
        self.root = root.resolve()
        self.protected = tuple(protected)
        self._original = self.snapshot()

    @classmethod
    @contextmanager
    def copy_of(cls, repo: Path, protected: Sequence[str] = ()) -> Iterator[Workspace]:
        """A workspace on a temporary copy of `repo`, deleted afterwards. Provided."""
        with tempfile.TemporaryDirectory(prefix="coding-agent-") as folder:
            root = Path(folder) / "repo"
            shutil.copytree(repo, root, ignore=shutil.ignore_patterns(*IGNORED))
            yield cls(root, protected)

    def files(self) -> list[str]:
        """Every file as a sorted relative path with `/`, leaving out `IGNORED` folders. Provided.

        Symbolic links are left out too, since they may point outside.
        """
        return sorted(
            p.relative_to(self.root).as_posix()
            for p in self.root.rglob("*")
            if p.is_file()
            and not p.is_symlink()
            and not IGNORED & set(p.relative_to(self.root).parts)
        )

    def snapshot(self) -> dict[str, str]:
        """The text of every file, by path. Provided."""
        return {
            name: (self.root / name).read_text(encoding="utf-8", errors="replace")
            for name in self.files()
        }

    def resolve(self, path: str, *, write: bool = False) -> Path:
        """Turn a path from the model into a real one, or raise `WorkspaceError`.

        Refuse anything that ends up outside the root: absolute paths, `..`, and symbolic
        links that lead out. Compare *resolved* paths with `is_relative_to`. Comparing
        strings would accept `/work/repo-secrets` as being inside `/work/repo`.

        Refuse any path with a part in `IGNORED`. When `write` is set, also refuse paths
        whose file name or relative path matches a `protected` pattern.
        """
        raise NotImplementedError("Milestone 1: resolve a path safely")

    def read(self, path: str, start: int = 1, end: int | None = None) -> str:
        """Lines `start` to `end` (1-based, inclusive), each as `number<TAB>text`.

        Return at most `MAX_LINES` lines. If lines remain after the last one shown, finish
        with a line `... N more lines, read from line M`. Raise `WorkspaceError` if the file
        does not exist, naming `list_files` as the way to find the right path.
        """
        raise NotImplementedError("Milestone 1: read numbered lines")

    def search(self, pattern: str) -> str:
        """Lines matching a regular expression, as `path:number: text`, at most `MAX_MATCHES`.

        Say `no matches` if there are none. An invalid pattern is a `WorkspaceError`.
        """
        raise NotImplementedError("Milestone 1: search with a pattern")

    def edit(self, path: str, old: str, new: str) -> str:
        """Replace `old`, which must occur exactly once, with `new`. Returns a confirmation.

        Raise `WorkspaceError` if `old` is empty, missing or repeated, saying which and how
        to fix it. Guessing which occurrence was meant is how agents corrupt files.
        """
        raise NotImplementedError("Milestone 1: replace one exact match")

    def create(self, path: str, content: str) -> str:
        """Create a new file, and its folders. Refuse to overwrite an existing one."""
        raise NotImplementedError("Milestone 1: create a file")

    def diff(self) -> str:
        """Everything that changed since the start, as a unified diff. Provided."""
        now = self.snapshot()
        chunks = []
        for name in sorted(self._original.keys() | now.keys()):
            before = self._original.get(name, "").splitlines()
            after = now.get(name, "").splitlines()
            chunks += difflib.unified_diff(before, after, f"a/{name}", f"b/{name}", lineterm="")
        return "\n".join(chunks)

    def tampered(self) -> list[str]:
        """Protected files that were changed, added or removed since the start.

        `edit` refuses to touch these, but code that the agent wrote runs during the tests
        and can write to any file. Check afterwards instead of assuming.
        """
        raise NotImplementedError("Milestone 1: compare protected files")
