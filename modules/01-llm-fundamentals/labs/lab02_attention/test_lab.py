import numpy as np
import pytest


@pytest.fixture
def x():
    return np.random.default_rng(3).normal(size=(5, 12))


def test_step1_softmax(lab):
    p = lab.softmax(np.array([[1.0, 2.0, 3.0], [0.0, 0.0, 0.0]]))
    np.testing.assert_allclose(p.sum(axis=-1), 1)
    np.testing.assert_allclose(p[0], [0.0900, 0.2447, 0.6652], atol=1e-4)
    np.testing.assert_allclose(p[1], 1 / 3)


def test_step1_softmax_survives_large_scores(lab):
    np.testing.assert_allclose(lab.softmax(np.array([1000.0, 1000.0])), [0.5, 0.5])


def test_step2_causal_mask(lab):
    assert lab.causal_mask(3, 3).tolist() == [
        [True, False, False],
        [True, True, False],
        [True, True, True],
    ]


def test_step2_causal_mask_with_cached_keys(lab):
    # Two new positions after two cached ones.
    assert lab.causal_mask(2, 4).tolist() == [[True, True, True, False], [True] * 4]


def test_step3_attention_picks_the_matching_key(lab):
    keys = np.eye(3) * 50
    values = np.array([[1.0], [2.0], [3.0]])
    out, weights = lab.attention(np.array([[0.0, 50.0, 0.0]]), keys, values)
    np.testing.assert_allclose(weights, [[0, 1, 0]], atol=1e-9)
    np.testing.assert_allclose(out, [[2.0]])


def test_step3_attention_scales_by_square_root_of_dimension(lab):
    q = np.array([[1.0, 1.0, 1.0, 1.0]])
    k = np.array([[1.0, 1.0, 1.0, 1.0], [0.0, 0.0, 0.0, 0.0]])
    _, weights = lab.attention(q, k, k)
    # Scores are 4 and 0, scaled by sqrt(4) to 2 and 0.
    np.testing.assert_allclose(weights, [[0.8808, 0.1192]], atol=1e-4)


def test_step3_mask_hides_the_future(lab):
    q = np.ones((3, 2))
    _, weights = lab.attention(q, q, q, lab.causal_mask(3, 3))
    np.testing.assert_allclose(weights, [[1, 0, 0], [1 / 2, 1 / 2, 0], [1 / 3] * 3])


def test_step4_split_and_join_are_inverse(lab, x):
    layer = lab.MultiHeadAttention(dim=12, heads=3)
    heads = layer.split(x)
    assert heads.shape == (3, 5, 4)
    # Head 0 sees the first four features of every position, not a scrambled mix.
    np.testing.assert_array_equal(heads[0], x[:, :4])
    np.testing.assert_array_equal(layer.join(heads), x)


def test_step4_output_shape_and_causality(lab, x):
    layer = lab.MultiHeadAttention(dim=12, heads=3)
    before = layer(x)
    assert before.shape == x.shape
    changed = x.copy()
    changed[3] += 10
    after = layer(changed)
    np.testing.assert_allclose(after[:3], before[:3])
    assert not np.allclose(after[3:], before[3:])


def test_step4_rejects_uneven_heads(lab):
    with pytest.raises(ValueError):
        lab.MultiHeadAttention(dim=10, heads=3)


def test_step5_cache_gives_the_same_answer(lab, x):
    layer = lab.MultiHeadAttention(dim=12, heads=3)
    full = layer(x)

    cache = lab.KVCache()
    single_steps = np.vstack([layer(row[None], cache) for row in x])
    np.testing.assert_allclose(single_steps, full)
    assert cache.k.shape == (3, 5, 4)

    # Prefill three positions at once, then add the other two: how real servers work.
    cache = lab.KVCache()
    np.testing.assert_allclose(np.vstack([layer(x[:3], cache), layer(x[3:], cache)]), full)
