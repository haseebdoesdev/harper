"""Lab 01.2: self-attention in numpy, up to multi-head attention with a KV cache."""

from dataclasses import dataclass, field

import numpy as np


def softmax(x: np.ndarray) -> np.ndarray:
    """Turn scores into probabilities along the last axis, without overflowing."""
    shifted = x - x.max(axis=-1, keepdims=True)
    e = np.exp(shifted)
    return e / e.sum(axis=-1, keepdims=True)


def causal_mask(queries: int, keys: int) -> np.ndarray:
    """Boolean (queries, keys) array, True where a position MAY look.

    With a cache there are more keys than queries: the queries are the last positions.
    """
    past = keys - queries
    return np.tril(np.ones((queries, keys), dtype=bool), k=past)


def attention(
    q: np.ndarray, k: np.ndarray, v: np.ndarray, mask: np.ndarray | None = None
) -> tuple[np.ndarray, np.ndarray]:
    """Scaled dot-product attention. Return (output, weights).

    q is (..., queries, d), k and v are (..., keys, d), and weights are (..., queries, keys).
    """
    scores = q @ np.swapaxes(k, -1, -2) / np.sqrt(q.shape[-1])
    if mask is not None:
        scores = np.where(mask, scores, -np.inf)
    weights = softmax(scores)
    return weights @ v, weights


@dataclass
class KVCache:
    """Keys and values already computed, each (heads, positions, head_dim)."""

    k: np.ndarray | None = field(default=None)
    v: np.ndarray | None = field(default=None)

    def append(self, k: np.ndarray, v: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Add new positions and return everything held so far."""
        if self.k is None:
            self.k, self.v = k, v
        else:
            self.k = np.concatenate([self.k, k], axis=1)
            self.v = np.concatenate([self.v, v], axis=1)
        return self.k, self.v


class MultiHeadAttention:
    """Causal multi-head self-attention with random, untrained weights."""

    def __init__(self, dim: int, heads: int, seed: int = 0):
        if dim % heads:
            raise ValueError(f"dim {dim} is not divisible by {heads} heads")
        rng = np.random.default_rng(seed)
        self.heads = heads
        self.head_dim = dim // heads
        self.wq, self.wk, self.wv, self.wo = rng.normal(0, dim**-0.5, (4, dim, dim))

    def split(self, x: np.ndarray) -> np.ndarray:
        """(positions, dim) to (heads, positions, head_dim)."""
        return x.reshape(len(x), self.heads, self.head_dim).transpose(1, 0, 2)

    def join(self, x: np.ndarray) -> np.ndarray:
        """(heads, positions, head_dim) to (positions, dim). The inverse of `split`."""
        return x.transpose(1, 0, 2).reshape(x.shape[1], -1)

    def __call__(self, x: np.ndarray, cache: KVCache | None = None) -> np.ndarray:
        """Map (positions, dim) to (positions, dim).

        With a cache, `x` holds only the new positions; earlier ones come from the cache.
        """
        q, k, v = self.split(x @ self.wq), self.split(x @ self.wk), self.split(x @ self.wv)
        if cache is not None:
            k, v = cache.append(k, v)
        out, _ = attention(q, k, v, causal_mask(q.shape[1], k.shape[1]))
        return self.join(out) @ self.wo


def main() -> None:
    words = ["the", "cat", "sat"]
    q = np.array([[1.0, 0.0], [0.0, 1.0], [2.0, 2.0]])
    k = np.array([[1.0, 0.0], [0.0, 2.0], [0.0, 0.0]])
    _, weights = attention(q, k, k, causal_mask(3, 3))
    print("How much each word attends to each earlier word:")
    print("      " + "".join(f"{w:>7}" for w in words))
    for word, row in zip(words, weights, strict=True):
        print(f"{word:>6}" + "".join(f"{w:7.2f}" for w in row))

    layer = MultiHeadAttention(dim=16, heads=4)
    x = np.random.default_rng(1).normal(size=(6, 16))
    cache = KVCache()
    one_at_a_time = np.vstack([layer(row[None], cache) for row in x])
    print("\nCached output equals full output:", np.allclose(one_at_a_time, layer(x)))


if __name__ == "__main__":
    main()
