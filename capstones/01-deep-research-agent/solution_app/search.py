"""Milestone 1: search behind an interface, so the corpus can be swapped for the web."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from aiprep import Embedder, VectorStore

from .models import Document, SearchResult


class SearchProvider(Protocol):
    def search(self, query: str, k: int = 5) -> list[SearchResult]: ...

    def fetch(self, source_id: str) -> Document: ...


def load_documents(folder: Path) -> list[Document]:
    """Read every `.md` file in `folder`, sorted by name.

    The id is the file name without its extension and the title is the first line without
    its leading `#`. `text` is the whole file.
    """
    documents = []
    for path in sorted(folder.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        documents.append(Document(path.stem, text.splitlines()[0].lstrip("# "), text))
    return documents


def split_paragraphs(document: Document) -> list[str]:
    """The document's paragraphs, without the title line, each prefixed with the title.

    A paragraph such as "The estimated lead time is 30 months" is hard to find by itself.
    With the title in front, a search for the subject matches it.
    """
    paragraphs = [p.strip() for p in document.text.split("\n\n")]
    return [f"{document.title}\n{p}" for p in paragraphs if p and not p.startswith("#")]


class LocalSearch:
    """A `SearchProvider` over a list of documents."""

    def __init__(self, documents: list[Document], embedder: Embedder | None = None):
        """Index every paragraph, remembering which document it came from."""
        self._documents = {d.id: d for d in documents}
        self._store = VectorStore(embedder)
        for d in documents:
            chunks = split_paragraphs(d)
            self._store.add(chunks, [{"source_id": d.id} for _ in chunks])

    def search(self, query: str, k: int = 5) -> list[SearchResult]:
        """The k best *documents*, best first, each with its best paragraph as the snippet.

        Several paragraphs of one document must not crowd out the others.
        """
        results: dict[str, SearchResult] = {}
        for hit in self._store.search(query, k=len(self._store)):
            source_id = hit.metadata["source_id"]
            if source_id not in results:
                title, _, snippet = hit.text.partition("\n")
                results[source_id] = SearchResult(source_id, title, snippet, hit.score)
            if len(results) == k:
                break
        return list(results.values())

    def fetch(self, source_id: str) -> Document:
        """The full document. Raises `KeyError` naming the unknown id and what to do instead."""
        if source_id not in self._documents:
            raise KeyError(f"no document {source_id!r}: use an id returned by search")
        return self._documents[source_id]
