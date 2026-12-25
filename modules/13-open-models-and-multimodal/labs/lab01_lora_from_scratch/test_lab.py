import numpy as np
import pytest


def numeric_grad(f, array, eps=1e-6):
    """Central differences: slow but independent of your derivation."""
    grad = np.zeros_like(array)
    for i in np.ndindex(array.shape):
        old = array[i]
        array[i] = old + eps
        up = f()
        array[i] = old - eps
        down = f()
        array[i] = old
        grad[i] = (up - down) / (2 * eps)
    return grad


def make_layer(lab):
    rng = np.random.default_rng(1)
    return lab.LoRALinear(rng.normal(size=(5, 4)), r=2, alpha=6, rng=rng)


def test_new_adapter_changes_nothing_but_can_learn(lab):
    layer = make_layer(lab)
    x = np.random.default_rng(2).normal(size=(3, 4))
    assert np.allclose(layer.forward(x), x @ layer.weight.T)
    assert np.all(layer.B == 0) and np.any(layer.A != 0), "if both are zero, no gradient flows"


def test_forward_uses_alpha_over_r(lab):
    layer = make_layer(lab)
    rng = np.random.default_rng(3)
    layer.B[:] = rng.normal(size=layer.B.shape)
    x = rng.normal(size=(3, 4))
    expected = x @ (layer.weight + (6 / 2) * layer.B @ layer.A).T
    assert np.allclose(layer.forward(x), expected)


def test_layer_gradients_match_numerical_ones(lab):
    layer = make_layer(lab)
    rng = np.random.default_rng(4)
    layer.B[:] = rng.normal(size=layer.B.shape)
    x, target = rng.normal(size=(3, 4)), rng.normal(size=(3, 5))

    def loss():
        return float((layer.forward(x) * target).sum())

    loss()
    grad_x = layer.backward(target)
    grad_a, grad_b = layer.grad_A.copy(), layer.grad_B.copy()
    assert np.allclose(grad_a, numeric_grad(loss, layer.A), atol=1e-5)
    assert np.allclose(grad_b, numeric_grad(loss, layer.B), atol=1e-5)
    assert np.allclose(grad_x, numeric_grad(loss, x), atol=1e-5)


def test_backward_replaces_old_gradients(lab):
    layer = make_layer(lab)
    x, g = np.ones((2, 4)), np.ones((2, 5))
    layer.forward(x)
    layer.backward(g)
    first = layer.grad_B.copy()
    layer.forward(x)
    layer.backward(g)
    assert np.allclose(layer.grad_B, first), "gradients must not accumulate between batches"


def test_cross_entropy_value_and_gradient(lab):
    loss, _ = lab.cross_entropy(np.zeros((2, 4)), np.array([0, 3]))
    assert loss == pytest.approx(np.log(4))
    logits, labels = np.random.default_rng(5).normal(size=(3, 4)), np.array([1, 0, 2])
    _, grad = lab.cross_entropy(logits, labels)
    numeric = numeric_grad(lambda: lab.cross_entropy(logits, labels)[0], logits)
    assert np.allclose(grad, numeric, atol=1e-5)


def test_cross_entropy_leaves_its_inputs_alone(lab):
    logits = np.ones((2, 4))
    lab.cross_entropy(logits, np.array([0, 1]))
    assert np.all(logits == 1)


def test_training_learns_the_new_task_and_keeps_the_base_frozen(lab):
    w1, w2, train_set, test_set = lab.make_task()
    before = w1.copy(), w2.copy()
    model = lab.Classifier(w1, w2, r=2, alpha=2)
    start = model.accuracy(*test_set)
    history = lab.train(model, *train_set)
    assert len(history) == 40 and history[-1] < history[0] / 3
    assert model.accuracy(*test_set) > start + 0.3
    assert np.array_equal(w1, before[0]) and np.array_equal(w2, before[1])


def test_merge_is_equivalent_and_does_not_touch_the_base(lab):
    layer = make_layer(lab)
    layer.B[:] = 1.0
    original = layer.weight.copy()
    x = np.random.default_rng(6).normal(size=(3, 4))
    assert np.allclose(x @ layer.merged_weight().T, layer.forward(x))
    assert np.array_equal(layer.weight, original)
    assert layer.trainable_parameters() == 2 * 4 + 5 * 2


def test_rank_two_is_enough_for_a_rank_two_change(lab):
    results = lab.rank_sweep([1, 2])
    assert list(results) == [1, 2]
    assert results[2] > results[1] + 0.05
