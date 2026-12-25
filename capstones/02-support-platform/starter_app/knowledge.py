"""Milestone 2: each tenant's help pages, searchable by that tenant only."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from aiprep import Embedder


@dataclass(frozen=True)
class Passage:
    page: str
    text: str
    score: float


class KnowledgeBase:
    def __init__(self, folder: Path, embedder: Embedder | None = None):
        """Index `folder/<tenant_id>/*.md`.

        Split pages on blank lines, drop the `# Title` line and put the title in front of
        each paragraph. Give every tenant its own `VectorStore`: with one shared index, a
        single forgotten filter leaks another company's documents.
        """
        raise NotImplementedError("Milestone 2: index each tenant's pages")

    def search(
        self, tenant_id: str, query: str, k: int = 3, min_score: float = 0.15
    ) -> list[Passage]:
        """The tenant's best passages scoring at least `min_score`, best first.

        Without a minimum, a question about anything at all returns k passages, and the
        model will do its best to answer from them.
        """
        raise NotImplementedError("Milestone 2: search one tenant's pages")
