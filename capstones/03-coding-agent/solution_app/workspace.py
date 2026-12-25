"""Milestone 1: the only files the agent can touch."""

from __future__ import annotations

import difflib
import re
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
        target = (self.root / path).resolve()
        if not target.is_relative_to(self.root):
            raise WorkspaceError(f"{path!r} is outside the workspace: use a relative path")
        relative = target.relative_to(self.root)
        if IGNORED & set(relative.parts):
            raise WorkspaceError(f"{path!r} is off limits")
        if write and any(relative.match(pattern) for pattern in self.protected):
            raise WorkspaceError(f"{path!r} is read-only: change the code, not the tests")
        return target

    def read(self, path: str, start: int = 1, end: int | None = None) -> str:
        """Lines `start` to `end` (1-based, inclusive), each as `number<TAB>text`.

        Return at most `MAX_LINES` lines. If lines remain after the last one shown, finish
        with a line `... N more lines, read from line M`. Raise `WorkspaceError` if the file
        does not exist, naming `list_files` as the way to find the right path.
        """
        target = self.resolve(path)
        if not target.is_file():
            raise WorkspaceError(f"no file {path!r}: call list_files to see what exists")
        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
        start = max(start, 1)
        last = min(len(lines) if end is None else end, len(lines), start + MAX_LINES - 1)
        shown = [f"{n}\t{lines[n - 1]}" for n in range(start, last + 1)]
        if last < len(lines):
            shown.append(f"... {len(lines) - last} more lines, read from line {last + 1}")
        return "\n".join(shown)

    def search(self, pattern: str) -> str:
        """Lines matching a regular expression, as `path:number: text`, at most `MAX_MATCHES`.

        Say `no matches` if there are none. An invalid pattern is a `WorkspaceError`.
        """
        try:
            regex = re.compile(pattern)
        except re.error as e:
            raise WorkspaceError(f"invalid pattern: {e}") from e
        matches = [
            f"{name}:{number}: {line.strip()}"
            for name, text in self.snapshot().items()
            for number, line in enumerate(text.splitlines(), 1)
            if regex.search(line)
        ]
        if len(matches) > MAX_MATCHES:
            hidden = len(matches) - MAX_MATCHES
            matches = [*matches[:MAX_MATCHES], f"... {hidden} more, use a narrower pattern"]
        return "\n".join(matches) or "no matches"

    def edit(self, path: str, old: str, new: str) -> str:
        """Replace `old`, which must occur exactly once, with `new`. Returns a confirmation.

        Raise `WorkspaceError` if `old` is empty, missing or repeated, saying which and how
        to fix it. Guessing which occurrence was meant is how agents corrupt files.
        """
        target = self.resolve(path, write=True)
        if not target.is_file():
            raise WorkspaceError(f"no file {path!r}: use create_file for new files")
        text = target.read_text(encoding="utf-8")
        count = text.count(old) if old else 0
        if count == 0:
            raise WorkspaceError(f"that text is not in {path}: read the file and copy it exactly")
        if count > 1:
            raise WorkspaceError(f"that text occurs {count} times: include more lines around it")
        target.write_text(text.replace(old, new), encoding="utf-8")
        return f"edited {path}"

    def create(self, path: str, content: str) -> str:
        """Create a new file, and its folders. Refuse to overwrite an existing one."""
        target = self.resolve(path, write=True)
        if target.exists():
            raise WorkspaceError(f"{path!r} already exists: use edit_file")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return f"created {path}"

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
        now = self.snapshot()
        return [
            name
            for name in sorted(self._original.keys() | now.keys())
            if any(Path(name).match(pattern) for pattern in self.protected)
            and self._original.get(name) != now.get(name)
        ]
