"""Milestone 1: search behind an interface, so the corpus can be swapped for the web."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from aiprep import Embedder

from .models import Document, SearchResult


class SearchProvider(Protocol):
    def search(self, query: str, k: int = 5) -> list[SearchResult]: ...

    def fetch(self, source_id: str) -> Document: ...


def load_documents(folder: Path) -> list[Document]:
    """Read every `.md` file in `folder`, sorted by name.

    The id is the file name without its extension and the title is the first line without
    its leading `#`. `text` is the whole file.
    """
    raise NotImplementedError("Milestone 1: read the corpus")


def split_paragraphs(document: Document) -> list[str]:
    """The document's paragraphs, without the title line, each prefixed with the title.

    A paragraph such as "The estimated lead time is 30 months" is hard to find by itself.
    With the title in front, a search for the subject matches it.
    """
    raise NotImplementedError("Milestone 1: split into paragraphs")


class LocalSearch:
    """A `SearchProvider` over a list of documents."""

    def __init__(self, documents: list[Document], embedder: Embedder | None = None):
        """Index every paragraph, remembering which document it came from."""
        raise NotImplementedError("Milestone 1: index paragraphs")

    def search(self, query: str, k: int = 5) -> list[SearchResult]:
        """The k best *documents*, best first, each with its best paragraph as the snippet.

        Several paragraphs of one document must not crowd out the others.
        """
        raise NotImplementedError("Milestone 1: search, one result per document")

    def fetch(self, source_id: str) -> Document:
        """The full document. Raises `KeyError` naming the unknown id and what to do instead."""
        raise NotImplementedError("Milestone 1: return a full document")
