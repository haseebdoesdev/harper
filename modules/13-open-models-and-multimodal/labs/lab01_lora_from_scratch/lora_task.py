"""The frozen base model and the two tasks. You do not need to edit this file.

The "base model" is a two-layer classifier that already solves an old task. The new task uses
the same inputs with labels from a teacher whose first layer differs by a rank-2 change, which
stands in for "the same skills, applied slightly differently".
"""

import numpy as np

INPUTS, HIDDEN, CLASSES = 32, 32, 4


def softmax(logits: np.ndarray) -> np.ndarray:
    shifted = np.exp(logits - logits.max(axis=1, keepdims=True))
    return shifted / shifted.sum(axis=1, keepdims=True)


def make_task(seed: int = 0, n_train: int = 2000, n_test: int = 1000):
    """Return (W1, W2, train, test): frozen weights, then (x, labels) pairs for the new task."""
    rng = np.random.default_rng(seed)
    w1 = rng.normal(0, 1 / np.sqrt(INPUTS), (HIDDEN, INPUTS))
    w2 = rng.normal(0, 1, (CLASSES, HIDDEN))
    change = rng.normal(size=(HIDDEN, 2)) @ rng.normal(size=(2, INPUTS))
    change *= 2.0 * np.linalg.norm(w1) / np.linalg.norm(change)
    x = rng.normal(size=(n_train + n_test, INPUTS))
    y = (np.tanh(x @ (w1 + change).T) @ w2.T).argmax(axis=1)
    return w1, w2, (x[:n_train], y[:n_train]), (x[n_train:], y[n_train:])
