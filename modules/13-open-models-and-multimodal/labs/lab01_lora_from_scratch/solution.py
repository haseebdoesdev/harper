"""Lab 01: train a LoRA adapter with nothing but numpy."""

import numpy as np
from lora_task import CLASSES, make_task, softmax


class LoRALinear:
    """A frozen linear layer `x @ W.T` plus a trainable low-rank update.

    The effective weight is `W + scale * B @ A` with A of shape (r, in) and B of shape (out, r).
    """

    def __init__(self, weight: np.ndarray, r: int, alpha: float, rng: np.random.Generator):
        out_features, in_features = weight.shape
        self.weight = weight
        self.scale = alpha / r
        self.A = rng.normal(0, 1 / np.sqrt(in_features), (r, in_features))
        self.B = np.zeros((out_features, r))
        self.grad_A = np.zeros_like(self.A)
        self.grad_B = np.zeros_like(self.B)
        self._x = np.empty(0)

    def forward(self, x: np.ndarray) -> np.ndarray:
        """Map (batch, in) to (batch, out), remembering x for the backward pass."""
        self._x = x
        return x @ self.weight.T + self.scale * (x @ self.A.T) @ self.B.T

    def backward(self, grad_out: np.ndarray) -> np.ndarray:
        """Given dLoss/d(output), set grad_A and grad_B and return dLoss/d(input)."""
        self.grad_B = self.scale * grad_out.T @ (self._x @ self.A.T)
        self.grad_A = self.scale * (grad_out @ self.B).T @ self._x
        return grad_out @ self.weight + self.scale * (grad_out @ self.B) @ self.A

    def merged_weight(self) -> np.ndarray:
        """The single matrix that gives the same outputs as base plus adapter."""
        return self.weight + self.scale * self.B @ self.A

    def trainable_parameters(self) -> int:
        return self.A.size + self.B.size


def cross_entropy(logits: np.ndarray, labels: np.ndarray) -> tuple[float, np.ndarray]:
    """Mean cross-entropy over the batch, and its gradient with respect to the logits."""
    rows = np.arange(len(labels))
    probs = softmax(logits)
    loss = float(-np.log(probs[rows, labels] + 1e-12).mean())
    grad = probs.copy()
    grad[rows, labels] -= 1
    return loss, grad / len(labels)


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
    rng = np.random.default_rng(seed)
    layer = model.layer1
    params = [layer.A, layer.B]
    m = [np.zeros_like(p) for p in params]
    v = [np.zeros_like(p) for p in params]
    history, step = [], 0
    for _ in range(epochs):
        losses = []
        order = rng.permutation(len(x))
        for start in range(0, len(x), batch_size):
            batch = order[start : start + batch_size]
            loss, grad = cross_entropy(model.forward(x[batch]), y[batch])
            model.backward(grad)
            losses.append(loss)
            step += 1
            for i, g in enumerate((layer.grad_A, layer.grad_B)):
                m[i] = 0.9 * m[i] + 0.1 * g
                v[i] = 0.999 * v[i] + 0.001 * g**2
                m_hat = m[i] / (1 - 0.9**step)
                v_hat = v[i] / (1 - 0.999**step)
                params[i] -= lr * m_hat / (np.sqrt(v_hat) + 1e-8)  # in place, so the layer sees it
        history.append(float(np.mean(losses)))
    return history


def rank_sweep(ranks: list[int]) -> dict[int, float]:
    """Test accuracy on the new task after training an adapter of each rank."""
    w1, w2, train_set, test_set = make_task()
    results = {}
    for r in ranks:
        model = Classifier(w1, w2, r=r, alpha=r)
        train(model, *train_set)
        results[r] = model.accuracy(*test_set)
    return results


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
