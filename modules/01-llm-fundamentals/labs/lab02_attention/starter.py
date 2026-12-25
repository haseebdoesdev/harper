"""Lab 01.2: self-attention in numpy, up to multi-head attention with a KV cache."""

from dataclasses import dataclass, field

import numpy as np


def softmax(x: np.ndarray) -> np.ndarray:
    """Turn scores into probabilities along the last axis, without overflowing."""
    raise NotImplementedError("Step 1: subtract the max, then exponentiate and normalize")


def causal_mask(queries: int, keys: int) -> np.ndarray:
    """Boolean (queries, keys) array, True where a position MAY look.

    With a cache there are more keys than queries: the queries are the last positions.
    """
    raise NotImplementedError("Step 2: allow each query its own position and the past")


def attention(
    q: np.ndarray, k: np.ndarray, v: np.ndarray, mask: np.ndarray | None = None
) -> tuple[np.ndarray, np.ndarray]:
    """Scaled dot-product attention. Return (output, weights).

    q is (..., queries, d), k and v are (..., keys, d), and weights are (..., queries, keys).
    """
    raise NotImplementedError("Step 3: score, scale, mask, softmax, mix the values")


@dataclass
class KVCache:
    """Keys and values already computed, each (heads, positions, head_dim)."""

    k: np.ndarray | None = field(default=None)
    v: np.ndarray | None = field(default=None)

    def append(self, k: np.ndarray, v: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Add new positions and return everything held so far."""
        raise NotImplementedError("Step 5: concatenate along the positions axis")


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
        raise NotImplementedError("Step 4: reshape, then move the heads axis to the front")

    def join(self, x: np.ndarray) -> np.ndarray:
        """(heads, positions, head_dim) to (positions, dim). The inverse of `split`."""
        raise NotImplementedError("Step 4: undo split")

    def __call__(self, x: np.ndarray, cache: KVCache | None = None) -> np.ndarray:
        """Map (positions, dim) to (positions, dim).

        With a cache, `x` holds only the new positions; earlier ones come from the cache.
        """
        raise NotImplementedError(
            "Step 4: project, split, attend, join, project. Step 5: use the cache"
        )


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
