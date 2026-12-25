"""Lab 01: build a vector store, then an approximate index on top of it.

Work through the steps in README.md. Run the tests as you go:

    uv run pytest modules/04-rag-and-vector-search/labs/lab01_vector_store
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from aiprep import Embedder


@dataclass
class Hit:
    id: str
    text: str
    score: float
    metadata: dict[str, Any] = field(default_factory=dict)


def normalize(vectors: np.ndarray) -> np.ndarray:
    """Scale each row to length 1. Rows of zeros stay zeros. Does not modify the input."""
    raise NotImplementedError("Step 1: divide each row by its L2 norm")


def top_k(query: np.ndarray, vectors: np.ndarray, k: int) -> list[tuple[int, float]]:
    """The k rows most similar to `query` as (row, score), best first. Ties: lowest row first.

    Expects unit-length inputs, so the dot product is the cosine similarity.
    """
    raise NotImplementedError("Step 1: score every row, then keep the best k")


class VectorStore:
    """Exact search over texts with ids and metadata.

    `embedder_id` names the embedding model. It is saved with the vectors so that they are
    never searched with a query embedded by a different model.
    """

    def __init__(self, embedder: Embedder, embedder_id: str):
        self.embedder = embedder
        self.embedder_id = embedder_id
        # Step 2: choose how to hold ids, texts, metadata and one matrix of vectors.

    def __len__(self) -> int:
        raise NotImplementedError("Step 2: how many texts are stored")

    def upsert(
        self,
        ids: Sequence[str],
        texts: Sequence[str],
        metadata: Sequence[dict[str, Any]] | None = None,
    ) -> int:
        """Insert new ids and replace existing ones. Returns how many texts were embedded.

        Metadata is always updated, but a text identical to the stored one is not embedded again.
        """
        raise NotImplementedError("Step 2: validate, embed what changed, write it")

    def delete(self, ids: Sequence[str]) -> int:
        """Remove ids. Unknown ids are ignored. Returns how many were removed."""
        raise NotImplementedError("Step 2: drop the rows and keep ids lined up")

    def search(
        self, query: str, k: int = 5, where: Callable[[dict[str, Any]], bool] | None = None
    ) -> list[Hit]:
        """The k most similar texts among those whose metadata passes `where`."""
        raise NotImplementedError("Step 3: filter first, then rank")

    def save(self, folder: str | Path) -> None:
        """Write the store to a folder as `records.json` and `vectors.npy`."""
        raise NotImplementedError("Step 4: json for records, np.save for vectors")

    @classmethod
    def load(cls, folder: str | Path, embedder: Embedder, embedder_id: str) -> VectorStore:
        """Read a saved store. Raises ValueError if it was built with another embedder."""
        raise NotImplementedError("Step 4: check embedder_id before anything else")


def kmeans(vectors: np.ndarray, n_clusters: int, *, iterations: int = 20, seed: int = 0):
    """Cluster unit vectors by cosine similarity. Returns (centroids, label of each row)."""
    raise NotImplementedError("Step 5: assign to the nearest centroid, recompute, repeat")


class IVFIndex:
    """Inverted file index: cluster the vectors, then search only the nearest clusters."""

    def __init__(self, vectors: np.ndarray, n_lists: int, seed: int = 0):
        raise NotImplementedError("Step 5: run kmeans and record the rows in each cluster")

    def search(self, query: np.ndarray, k: int, n_probe: int = 1) -> tuple[list[int], int]:
        """Search the `n_probe` closest lists. Returns (rows best first, vectors compared)."""
        raise NotImplementedError("Step 5: find the closest lists, then rank only their rows")


def recall(approximate: Sequence[int], exact: Sequence[int]) -> float:
    """The share of the true nearest neighbours that the approximate search found."""
    raise NotImplementedError("Step 6: size of the overlap divided by len(exact)")


def synthetic_vectors(n: int, dimensions: int = 64, topics: int = 50, seed: int = 0) -> np.ndarray:
    """Clustered unit vectors, shaped roughly like embeddings of documents on `topics` themes."""
    rng = np.random.default_rng(seed)
    centers = normalize(rng.normal(size=(topics, dimensions)))
    noise = rng.normal(scale=0.12, size=(n, dimensions))
    return normalize(centers[rng.integers(topics, size=n)] + noise)


def main() -> None:
    """Step 6: print a table of n_probe, recall@10 and the share of vectors compared."""
    raise NotImplementedError("Step 6: measure the recall and speed trade-off")


if __name__ == "__main__":
    main()
