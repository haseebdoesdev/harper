"""A small network to quantize. You do not need to edit this file.

One input feature is tiny and has a correspondingly huge weight. Trained language models have
such outliers too, and they are what makes low-bit quantization hard.
"""

import numpy as np

INPUTS, HIDDEN, CLASSES = 256, 128, 8


def make_network(seed: int = 0, n: int = 2000):
    """Return (W1, W2, x): two float32 weight matrices and some inputs."""
    rng = np.random.default_rng(seed)
    w1 = rng.normal(0, 1 / np.sqrt(INPUTS), (HIDDEN, INPUTS)).astype(np.float32)
    w2 = rng.normal(0, 1, (CLASSES, HIDDEN)).astype(np.float32)
    x = rng.normal(size=(n, INPUTS)).astype(np.float32)
    w1[:, 0] *= 25
    x[:, 0] /= 25
    return w1, w2, x


def predict(w1: np.ndarray, w2: np.ndarray, x: np.ndarray) -> np.ndarray:
    return (np.tanh(x @ w1.T) @ w2.T).argmax(axis=1)
