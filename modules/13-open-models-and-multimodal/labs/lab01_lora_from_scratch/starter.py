"""Lab 01: train a LoRA adapter with nothing but numpy."""

import numpy as np
from lora_task import CLASSES, make_task, softmax  # noqa: F401 - softmax is for step 3


class LoRALinear:
    """A frozen linear layer `x @ W.T` plus a trainable low-rank update.

    The effective weight is `W + scale * B @ A` with A of shape (r, in) and B of shape (out, r).
    """

    def __init__(self, weight: np.ndarray, r: int, alpha: float, rng: np.random.Generator):
        out_features, in_features = weight.shape
        self.weight = weight
        self.scale = alpha / r
        # Step 1: set self.A (random, std 1/sqrt(in_features)) and self.B (which start value?).
        self.A = np.empty((r, in_features))
        self.B = np.empty((out_features, r))
        self.grad_A = np.zeros_like(self.A)
        self.grad_B = np.zeros_like(self.B)
        self._x = np.empty(0)
        raise NotImplementedError("Step 1: initialise A and B")

    def forward(self, x: np.ndarray) -> np.ndarray:
        """Map (batch, in) to (batch, out), remembering x for the backward pass."""
        raise NotImplementedError("Step 1: base output plus the scaled low-rank path")

    def backward(self, grad_out: np.ndarray) -> np.ndarray:
        """Given dLoss/d(output), set grad_A and grad_B and return dLoss/d(input)."""
        raise NotImplementedError("Step 2: apply the chain rule to both paths")

    def merged_weight(self) -> np.ndarray:
        """The single matrix that gives the same outputs as base plus adapter."""
        raise NotImplementedError("Step 5: fold the adapter into the weight")

    def trainable_parameters(self) -> int:
        raise NotImplementedError("Step 5: count the numbers you trained")


def cross_entropy(logits: np.ndarray, labels: np.ndarray) -> tuple[float, np.ndarray]:
    """Mean cross-entropy over the batch, and its gradient with respect to the logits."""
    raise NotImplementedError("Step 3: loss and gradient")


class Classifier:
    """The frozen base network with one LoRA adapter on its first layer."""

    def __init__(self, w1: np.ndarray, w2: np.ndarray, r: int, alpha: float, seed: int = 0):
        self.layer1 = LoRALinear(w1, r, alpha, np.random.default_rng(seed))
        self.w2 = w2
        self._hidden = np.empty(0)

    def forward(self, x: np.ndarray) -> np.ndarray:
        self._hidden = np.tanh(self.layer1.forward(x))
        return self._hidden @ self.w2.T

    def backward(self, grad_logits: np.ndarray) -> None:
        grad_hidden = grad_logits @ self.w2
        self.layer1.backward(grad_hidden * (1 - self._hidden**2))

    def accuracy(self, x: np.ndarray, y: np.ndarray) -> float:
        return float((self.forward(x).argmax(axis=1) == y).mean())


def train(
    model: Classifier,
    x: np.ndarray,
    y: np.ndarray,
    epochs: int = 40,
    lr: float = 0.01,
    batch_size: int = 64,
    seed: int = 0,
) -> list[float]:
    """Train only A and B with Adam. Returns the mean loss of each epoch."""
    raise NotImplementedError("Step 4: minibatches, forward, backward, Adam update")


def rank_sweep(ranks: list[int]) -> dict[int, float]:
    """Test accuracy on the new task after training an adapter of each rank."""
    raise NotImplementedError("Step 6: train one adapter per rank")


def main() -> None:
    w1, w2, train_set, test_set = make_task()
    model = Classifier(w1, w2, r=2, alpha=2)
    print(f"base model on the new task: {model.accuracy(*test_set):.1%} (chance {1 / CLASSES:.0%})")
    history = train(model, *train_set)
    print(f"loss: {history[0]:.3f} -> {history[-1]:.3f}")
    print(f"rank-2 adapter:             {model.accuracy(*test_set):.1%}")
    n = model.layer1.trainable_parameters()
    print(f"trained {n} parameters; the frozen layer has {w1.size}")

    merged = np.tanh(test_set[0] @ model.layer1.merged_weight().T) @ w2.T
    print(f"merged weights give the same logits: {np.allclose(merged, model.forward(test_set[0]))}")

    print("\nrank  test accuracy")
    for r, acc in rank_sweep([1, 2, 4, 8, 16]).items():
        print(f"{r:>4}  {acc:.1%}")


if __name__ == "__main__":
    main()
