"""An in-memory vector store: exact search with numpy. Fine up to ~100k chunks."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from aiprep.embeddings import Embedder, HashEmbedder


@dataclass
class Hit:
    text: str
    score: float
    metadata: dict[str, Any] = field(default_factory=dict)


class VectorStore:
    def __init__(self, embedder: Embedder | None = None):
        self.embedder = embedder or HashEmbedder()
        self._texts: list[str] = []
        self._metadata: list[dict[str, Any]] = []
        self._vectors: np.ndarray | None = None

    def __len__(self) -> int:
        return len(self._texts)

    def add(self, texts: Sequence[str], metadata: Sequence[dict[str, Any]] | None = None) -> None:
        if not texts:
            return
        metadata = metadata if metadata is not None else [{} for _ in texts]
        if len(metadata) != len(texts):
            raise ValueError(f"{len(texts)} texts but {len(metadata)} metadata entries")
        new = self.embedder.embed(texts)
        self._vectors = new if self._vectors is None else np.vstack([self._vectors, new])
        self._texts += texts
        self._metadata += metadata

    def search(
        self, query: str, k: int = 5, where: Callable[[dict[str, Any]], bool] | None = None
    ) -> list[Hit]:
        """The k most similar texts, best first. `where` filters on metadata before ranking."""
        if self._vectors is None:
            return []
        scores = self._vectors @ self.embedder.embed([query])[0]
        order = [i for i in np.argsort(-scores) if where is None or where(self._metadata[i])]
        return [Hit(self._texts[i], float(scores[i]), self._metadata[i]) for i in order[:k]]
