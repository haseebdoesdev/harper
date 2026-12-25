"""Minimal tracing: nested, timed spans you can print or save as JSON lines."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Span:
    id: int
    name: str
    parent_id: int | None
    start: float
    end: float | None = None
    error: str | None = None
    attributes: dict[str, Any] = field(default_factory=dict)

    @property
    def duration(self) -> float:
        return (self.end or time.perf_counter()) - self.start

    def set(self, **attributes: Any) -> None:
        self.attributes.update(attributes)


class Tracer:
    """Collects spans. Safe to share between threads.

    A span's parent is the one open in the same context. `asyncio` tasks and
    `asyncio.to_thread` inherit that context; threads you start yourself do not, so run
    their work with `contextvars.copy_context().run(...)` to keep the nesting.
    """

    def __init__(self) -> None:
        self.spans: list[Span] = []
        self._lock = threading.Lock()
        self._current: ContextVar[int | None] = ContextVar("aiprep_span", default=None)

    @contextmanager
    def span(self, name: str, **attributes: Any) -> Iterator[Span]:
        parent = self._current.get()
        with self._lock:
            s = Span(len(self.spans) + 1, name, parent, time.perf_counter(), attributes=attributes)
            self.spans.append(s)
        token = self._current.set(s.id)
        try:
            yield s
        except BaseException as e:
            s.error = f"{type(e).__name__}: {e}"
            raise
        finally:
            s.end = time.perf_counter()
            self._current.reset(token)

    def tree(self) -> str:
        """The trace as an indented tree, for printing."""
        lines: list[str] = []

        def walk(parent: int | None, depth: int) -> None:
            for s in self.spans:
                if s.parent_id == parent:
                    attrs = " ".join(f"{k}={str(v)[:60]!r}" for k, v in s.attributes.items())
                    flag = f" ERROR {s.error}" if s.error else ""
                    lines.append(
                        f"{'  ' * depth}{s.name} {s.duration * 1000:.1f}ms {attrs}{flag}".rstrip()
                    )
                    walk(s.id, depth + 1)

        walk(None, 0)
        return "\n".join(lines)

    def save(self, path: str | Path) -> None:
        rows = [json.dumps(asdict(s), default=str) for s in self.spans]
        Path(path).write_text("\n".join(rows) + "\n", encoding="utf-8")
