import numpy as np
import pytest


def weights(shape=(8, 64), seed=0):
    return np.random.default_rng(seed).normal(size=shape).astype(np.float32)


def test_known_values(lab):
    q = lab.quantize(np.array([[0.7, -0.35, 0.1, 0.0]], dtype=np.float32), bits=4)
    assert q.scales.item() == pytest.approx(0.1)
    assert q.codes.dtype == np.int8
    assert q.codes.ravel().tolist() in ([7, -3, 1, 0], [7, -4, 1, 0])  # -3.5 may round either way


@pytest.mark.parametrize("bits", [2, 4, 8])
def test_error_is_at_most_half_a_step(lab, bits):
    w = weights()
    q = lab.quantize(w, bits, 32)
    restored = lab.dequantize(q)
    assert restored.shape == w.shape and restored.dtype == np.float32
    assert np.abs(q.codes).max() <= 2 ** (bits - 1) - 1
    step = np.repeat(q.scales, 32, axis=1).reshape(w.shape)
    assert np.all(np.abs(w - restored) <= step / 2 + 1e-6)


def test_all_zero_group_does_not_divide_by_zero(lab):
    w = weights((2, 32))
    w[0] = 0
    for restored in (
        lab.dequantize(lab.quantize(w, 4, 32)),
        lab.dequantize_nf4(lab.quantize_nf4(w, 32)),
    ):
        assert np.isfinite(restored).all() and np.all(restored[0] == 0)


def test_groups_contain_an_outlier(lab):
    w = weights((4, 128))
    w[0, 0] = 100
    clean = slice(1, None)
    whole = lab.dequantize(lab.quantize(w, 4))
    grouped = lab.dequantize(lab.quantize(w, 4, 32))
    assert np.all(whole[clean] == 0), "one scale for everything rounds normal weights to zero"
    assert lab.relative_error(w[clean], grouped[clean]) < 0.2


def test_group_size_must_divide_the_last_axis(lab):
    with pytest.raises(ValueError):
        lab.quantize(weights((4, 30)), 4, 32)


def test_relative_error(lab):
    w = np.array([3.0, 4.0])
    assert lab.relative_error(w, w) == 0
    assert lab.relative_error(w, np.zeros(2)) == pytest.approx(1)
    assert lab.relative_error(w, np.array([3.0, 3.0])) == pytest.approx(0.2)


def test_pack_layout_and_round_trip(lab):
    codes = np.array([1, 2, -1, -8], dtype=np.int8)
    packed = lab.pack_4bit(codes)
    assert packed.dtype == np.uint8 and packed.tolist() == [0x21, 0x8F]
    every = np.arange(-8, 8, dtype=np.int8)
    restored = lab.unpack_4bit(lab.pack_4bit(every))
    assert restored.dtype == np.int8 and restored.tolist() == every.tolist()
    with pytest.raises(ValueError):
        lab.pack_4bit(codes[:3])


def test_bits_per_weight_counts_the_scales(lab):
    assert lab.bits_per_weight(8, 32) == 8.5
    assert lab.bits_per_weight(4, 32) == 4.5
    assert lab.bits_per_weight(4, 64) == 4.25


def test_nf4_picks_the_nearest_value(lab):
    w = np.array([[2.0, -2.0, 0.17, 0.0]], dtype=np.float32)
    q = lab.quantize_nf4(w)
    assert q.codes.ravel().tolist() == [15, 0, 8, 7]
    assert lab.dequantize_nf4(q)[0, 2] == pytest.approx(2 * 0.0795803, rel=1e-4)


def test_nf4_beats_int4_on_normal_weights(lab):
    w = weights((256, 64))
    nf4 = lab.relative_error(w, lab.dequantize_nf4(lab.quantize_nf4(w, 64)))
    int4 = lab.relative_error(w, lab.dequantize(lab.quantize(w, 4, 64)))
    assert nf4 < int4


def test_memory_estimate(lab):
    spec = lab.ModelSpec(parameters=8e9, layers=36, kv_heads=8, head_dim=128)
    m = lab.estimate_memory(spec, bpw=16, context=1000, overhead=0)
    assert m.weights == pytest.approx(16)
    assert m.kv_cache == pytest.approx(147_456 * 1000 / 1e9)
    assert m.total == pytest.approx(m.weights + m.kv_cache)

    busy = lab.estimate_memory(spec, bpw=4, context=1000, concurrency=8, kv_bits=8)
    assert busy.weights == pytest.approx(4), "users share one copy of the weights"
    assert busy.kv_cache == pytest.approx(4 * m.kv_cache), "but each has their own cache"
    assert busy.overhead == pytest.approx(0.1 * (busy.weights + busy.kv_cache))
