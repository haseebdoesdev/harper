"""Text to vectors. Every row returned has unit length, so a dot product is cosine similarity."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from typing import Any, Protocol

import numpy as np


class Embedder(Protocol):
    def embed(self, texts: Sequence[str]) -> np.ndarray:
        """Return an array of shape (len(texts), dimensions)."""
        ...


def _normalize(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / np.where(norms == 0, 1, norms)


class HashEmbedder:
    """Offline, deterministic embedder built from hashed words and character trigrams.

    It matches on shared spelling, NOT meaning: "car" and "automobile" are unrelated to
    it. That is enough to build and test retrieval code without a key.
    """

    def __init__(self, dimensions: int = 512):
        self.dimensions = dimensions

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dimensions))
        for row, text in enumerate(texts):
            for word in re.findall(r"\w+", text.lower()):
                self._add(out[row], word, 1.0)
                padded = f"#{word}#"
                for i in range(len(padded) - 2):
                    self._add(out[row], padded[i : i + 3], 0.3)
        return _normalize(out)

    def _add(self, vector: np.ndarray, feature: str, weight: float) -> None:
        # hashlib, not hash(): Python randomizes hash() between runs.
        h = int.from_bytes(hashlib.blake2b(feature.encode(), digest_size=8).digest(), "big")
        vector[h % self.dimensions] += weight if (h >> 63) else -weight


class OpenAIEmbedder:
    """Semantic embeddings from OpenAI, or a compatible server such as Ollama."""

    def __init__(
        self,
        model: str = "text-embedding-3-small",
        client: Any = None,
        *,
        base_url: str = "",
        api_key: str = "",
    ):
        import openai

        self.model = model
        self.client = client or openai.OpenAI(base_url=base_url or None, api_key=api_key or None)

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        response = self.client.embeddings.create(model=self.model, input=list(texts))
        return _normalize(np.array([d.embedding for d in response.data]))
