"""Milestone 2: each tenant's help pages, searchable by that tenant only."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from aiprep import Embedder, VectorStore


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
        self._stores: dict[str, VectorStore] = {}
        for tenant_folder in sorted(p for p in folder.iterdir() if p.is_dir()):
            store = self._stores[tenant_folder.name] = VectorStore(embedder)
            for path in sorted(tenant_folder.glob("*.md")):
                title, *paragraphs = path.read_text(encoding="utf-8").strip().split("\n\n")
                title = title.lstrip("# ")
                store.add(
                    [f"{title}\n{p}" for p in paragraphs], [{"page": path.stem} for _ in paragraphs]
                )

    def search(
        self, tenant_id: str, query: str, k: int = 3, min_score: float = 0.15
    ) -> list[Passage]:
        """The tenant's best passages scoring at least `min_score`, best first.

        Without a minimum, a question about anything at all returns k passages, and the
        model will do its best to answer from them.
        """
        hits = self._stores[tenant_id].search(query, k)
        return [Passage(h.metadata["page"], h.text, h.score) for h in hits if h.score >= min_score]
