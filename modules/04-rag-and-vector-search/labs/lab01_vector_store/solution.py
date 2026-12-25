"""Lab 01 reference solution: a vector store, then an approximate index on top of it."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from aiprep import Embedder, HashEmbedder


@dataclass
class Hit:
    id: str
    text: str
    score: float
    metadata: dict[str, Any] = field(default_factory=dict)


def normalize(vectors: np.ndarray) -> np.ndarray:
    """Scale each row to length 1. Rows of zeros stay zeros. Does not modify the input."""
    vectors = np.asarray(vectors, dtype=float)
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / np.where(norms == 0, 1, norms)


def top_k(query: np.ndarray, vectors: np.ndarray, k: int) -> list[tuple[int, float]]:
    """The k rows most similar to `query` as (row, score), best first. Ties: lowest row first.

    Expects unit-length inputs, so the dot product is the cosine similarity.
    """
    k = min(k, len(vectors))
    if k <= 0:
        return []
    scores = vectors @ query
    if k < len(scores):
        # The k-th best score, found without sorting everything. Keeping every row that
        # reaches it (rather than an arbitrary k of them) makes ties deterministic.
        cutoff = np.partition(scores, -k)[-k]
        candidates = np.flatnonzero(scores >= cutoff)
    else:
        candidates = np.arange(len(scores))
    order = np.lexsort((candidates, -scores[candidates]))[:k]
    return [(int(row), float(scores[row])) for row in candidates[order]]


class VectorStore:
    """Exact search over texts with ids and metadata.

    `embedder_id` names the embedding model. It is saved with the vectors so that they are
    never searched with a query embedded by a different model.
    """

    def __init__(self, embedder: Embedder, embedder_id: str):
        self.embedder = embedder
        self.embedder_id = embedder_id
        # id -> row in the arrays below. Entries are kept in row order.
        self._rows: dict[str, int] = {}
        self._texts: list[str] = []
        self._metadata: list[dict[str, Any]] = []
        self._vectors: np.ndarray | None = None

    def __len__(self) -> int:
        return len(self._texts)

    def upsert(
        self,
        ids: Sequence[str],
        texts: Sequence[str],
        metadata: Sequence[dict[str, Any]] | None = None,
    ) -> int:
        """Insert new ids and replace existing ones. Returns how many texts were embedded.

        Metadata is always updated, but a text identical to the stored one is not embedded again.
        """
        metadata = metadata if metadata is not None else [{} for _ in ids]
        if not len(ids) == len(texts) == len(metadata):
            raise ValueError("ids, texts and metadata must have the same length")
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate ids in one upsert")

        changed = [
            i
            for i, id_ in enumerate(ids)
            if id_ not in self._rows or self._texts[self._rows[id_]] != texts[i]
        ]
        # Embed before touching any state: if the embedder fails, the store is unchanged.
        vectors = normalize(self.embedder.embed([texts[i] for i in changed])) if changed else None

        for id_, meta in zip(ids, metadata, strict=True):
            if id_ in self._rows:
                self._metadata[self._rows[id_]] = dict(meta)
        fresh = []
        for vector_row, i in enumerate(changed):
            row = self._rows.get(ids[i])
            if row is None:
                self._rows[ids[i]] = len(self._texts)
                self._texts.append(texts[i])
                self._metadata.append(dict(metadata[i]))
                fresh.append(vector_row)
            else:
                self._texts[row] = texts[i]
                self._vectors[row] = vectors[vector_row]
        if fresh:
            new = vectors[fresh]
            self._vectors = new if self._vectors is None else np.vstack([self._vectors, new])
        return len(changed)

    def delete(self, ids: Sequence[str]) -> int:
        """Remove ids. Unknown ids are ignored. Returns how many were removed."""
        gone = {self._rows[id_] for id_ in ids if id_ in self._rows}
        if not gone:
            return 0
        keep = [row for row in range(len(self)) if row not in gone]
        kept_ids = [id_ for id_, row in self._rows.items() if row not in gone]
        self._texts = [self._texts[row] for row in keep]
        self._metadata = [self._metadata[row] for row in keep]
        self._vectors = self._vectors[keep] if keep else None
        self._rows = {id_: row for row, id_ in enumerate(kept_ids)}
        return len(gone)

    def search(
        self, query: str, k: int = 5, where: Callable[[dict[str, Any]], bool] | None = None
    ) -> list[Hit]:
        """The k most similar texts among those whose metadata passes `where`."""
        if self._vectors is None:
            return []
        allowed = np.array(
            [row for row, meta in enumerate(self._metadata) if where is None or where(meta)],
            dtype=int,
        )
        vector = normalize(self.embedder.embed([query]))[0]
        ids = list(self._rows)
        hits = []
        for position, score in top_k(vector, self._vectors[allowed], k):
            row = int(allowed[position])
            hits.append(Hit(ids[row], self._texts[row], score, dict(self._metadata[row])))
        return hits

    def save(self, folder: str | Path) -> None:
        """Write the store to a folder as `records.json` and `vectors.npy`."""
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        records = {
            "embedder_id": self.embedder_id,
            "ids": list(self._rows),
            "texts": self._texts,
            "metadata": self._metadata,
        }
        (folder / "records.json").write_text(json.dumps(records), encoding="utf-8")
        np.save(
            folder / "vectors.npy", np.empty((0, 0)) if self._vectors is None else self._vectors
        )

    @classmethod
    def load(cls, folder: str | Path, embedder: Embedder, embedder_id: str) -> VectorStore:
        """Read a saved store. Raises ValueError if it was built with another embedder."""
        folder = Path(folder)
        records = json.loads((folder / "records.json").read_text(encoding="utf-8"))
        if records["embedder_id"] != embedder_id:
            raise ValueError(
                f"store was built with {records['embedder_id']!r}, not {embedder_id!r}: re-embed it"
            )
        store = cls(embedder, embedder_id)
        store._rows = {id_: row for row, id_ in enumerate(records["ids"])}
        store._texts = records["texts"]
        store._metadata = records["metadata"]
        vectors = np.load(folder / "vectors.npy")
        store._vectors = vectors if len(vectors) else None
        return store


def kmeans(vectors: np.ndarray, n_clusters: int, *, iterations: int = 20, seed: int = 0):
    """Cluster unit vectors by cosine similarity. Returns (centroids, label of each row)."""
    if not 1 <= n_clusters <= len(vectors):
        raise ValueError("need between 1 and len(vectors) clusters")
    rng = np.random.default_rng(seed)
    centroids = vectors[rng.choice(len(vectors), n_clusters, replace=False)].copy()
    labels = np.argmax(vectors @ centroids.T, axis=1)
    for _ in range(iterations):
        for c in range(n_clusters):
            members = vectors[labels == c]
            if len(members):  # an empty cluster keeps its old centroid
                centroids[c] = normalize(members.mean(axis=0, keepdims=True))[0]
        updated = np.argmax(vectors @ centroids.T, axis=1)
        if np.array_equal(updated, labels):
            break
        labels = updated
    return centroids, labels


class IVFIndex:
    """Inverted file index: cluster the vectors, then search only the nearest clusters."""

    def __init__(self, vectors: np.ndarray, n_lists: int, seed: int = 0):
        self.vectors = vectors
        self.centroids, labels = kmeans(vectors, n_lists, seed=seed)
        self.lists = [np.flatnonzero(labels == c) for c in range(n_lists)]

    def search(self, query: np.ndarray, k: int, n_probe: int = 1) -> tuple[list[int], int]:
        """Search the `n_probe` closest lists. Returns (rows best first, vectors compared)."""
        probed = [c for c, _ in top_k(query, self.centroids, n_probe)]
        candidates = np.sort(np.concatenate([self.lists[c] for c in probed]))
        rows = [int(candidates[i]) for i, _ in top_k(query, self.vectors[candidates], k)]
        return rows, len(candidates)


def recall(approximate: Sequence[int], exact: Sequence[int]) -> float:
    """The share of the true nearest neighbours that the approximate search found."""
    return len(set(approximate) & set(exact)) / len(exact) if exact else 1.0


def synthetic_vectors(n: int, dimensions: int = 64, topics: int = 50, seed: int = 0) -> np.ndarray:
    """Clustered unit vectors, shaped roughly like embeddings of documents on `topics` themes."""
    rng = np.random.default_rng(seed)
    centers = normalize(rng.normal(size=(topics, dimensions)))
    noise = rng.normal(scale=0.12, size=(n, dimensions))
    return normalize(centers[rng.integers(topics, size=n)] + noise)


def main() -> None:
    store = VectorStore(HashEmbedder(), "hash-512")
    store.upsert(
        ["refunds", "shipping", "passwords"],
        [
            "Refunds are paid to the original card within 5 days.",
            "Orders ship within 24 hours from our Leeds warehouse.",
            "Reset your password from the sign-in page.",
        ],
        [{"team": "billing"}, {"team": "logistics"}, {"team": "accounts"}],
    )
    for hit in store.search("when is my refund paid", k=2):
        print(f"{hit.score:.3f}  {hit.id:<10} {hit.text}")

    vectors = synthetic_vectors(20_200)
    corpus, queries = vectors[:20_000], vectors[20_000:]
    index = IVFIndex(corpus, n_lists=100)
    exact = [[row for row, _ in top_k(q, corpus, 10)] for q in queries]
    print(f"\n{'n_probe':>7} {'recall@10':>10} {'compared':>9}")
    for n_probe in (1, 2, 4, 8, 16, 100):
        results = [index.search(q, 10, n_probe) for q in queries]
        found = np.mean([recall(rows, e) for (rows, _), e in zip(results, exact, strict=True)])
        compared = np.mean([n for _, n in results]) / len(corpus)
        print(f"{n_probe:>7} {found:>10.3f} {compared:>9.1%}")


if __name__ == "__main__":
    main()
