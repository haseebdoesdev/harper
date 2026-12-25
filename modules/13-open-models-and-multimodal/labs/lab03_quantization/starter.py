"""Lab 03: quantize weights to 8 and 4 bits, measure the damage, and size hardware."""

from dataclasses import dataclass

import numpy as np
from quant_task import make_network, predict

# The 16 values of the NF4 data type, as listed in the bitsandbytes source. They are spaced
# like the quantiles of a normal distribution: dense near zero, sparse at the ends.
NF4 = np.array(
    [
        -1.0, -0.6961928009986877, -0.5250730514526367, -0.39491748809814453,
        -0.28444138169288635, -0.18477343022823334, -0.09105003625154495, 0.0,
        0.07958029955625534, 0.16093020141124725, 0.24611230194568634, 0.33791524171829224,
        0.44070982933044434, 0.5626170039176941, 0.7229568362236023, 1.0,
    ],
    dtype=np.float32,
)  # fmt: skip


@dataclass
class Quantized:
    """Small integers plus one float scale per group. Groups run along the last axis."""

    codes: np.ndarray  # (groups, group_size), int8
    scales: np.ndarray  # (groups, 1), float32
    shape: tuple[int, ...]


def to_groups(weights: np.ndarray, group_size: int | None) -> np.ndarray:
    """View the weights as (groups, group_size). None means one group for the whole tensor."""
    size = group_size or weights.size
    if group_size and weights.shape[-1] % group_size:
        raise ValueError(f"last axis {weights.shape[-1]} is not a multiple of {group_size}")
    return weights.reshape(-1, size)


def quantize(weights: np.ndarray, bits: int, group_size: int | None = None) -> Quantized:
    """Symmetric integer quantization: round(w / scale), with scale = max|w| / largest code."""
    raise NotImplementedError("Step 1: one scale per group, then round and clip")


def dequantize(q: Quantized) -> np.ndarray:
    raise NotImplementedError("Step 1: codes times scales, in the original shape")


def quantize_nf4(weights: np.ndarray, group_size: int | None = None) -> Quantized:
    """Scale each group into [-1, 1], then store the index of the nearest NF4 value."""
    raise NotImplementedError("Step 4: index of the nearest NF4 value")


def dequantize_nf4(q: Quantized) -> np.ndarray:
    raise NotImplementedError("Step 4: look the values up and rescale")


def pack_4bit(codes: np.ndarray) -> np.ndarray:
    """Store two signed 4-bit codes (-8..7) per byte, the first in the low half."""
    raise NotImplementedError("Step 3: two codes per byte")


def unpack_4bit(packed: np.ndarray) -> np.ndarray:
    """Undo `pack_4bit`, restoring negative codes."""
    raise NotImplementedError("Step 3: split the bytes and restore the sign")


def bits_per_weight(bits: int, group_size: int, scale_bits: int = 16) -> float:
    """The real storage cost, counting each group's scale."""
    raise NotImplementedError("Step 3: the codes plus a share of the scale")


def relative_error(original: np.ndarray, restored: np.ndarray) -> float:
    """Size of the error relative to the size of the weights."""
    raise NotImplementedError("Step 2: norm of the error over norm of the weights")


@dataclass(frozen=True)
class ModelSpec:
    """The numbers you need from a model's config.json."""

    parameters: float
    layers: int
    kv_heads: int
    head_dim: int


@dataclass(frozen=True)
class Memory:
    """Gigabytes, meaning 1e9 bytes."""

    weights: float
    kv_cache: float
    overhead: float

    @property
    def total(self) -> float:
        return self.weights + self.kv_cache + self.overhead


def estimate_memory(
    spec: ModelSpec,
    bpw: float,
    context: int,
    concurrency: int = 1,
    kv_bits: int = 16,
    overhead: float = 0.1,
) -> Memory:
    """Memory to serve a model. `overhead` is a rule-of-thumb share for buffers and runtime."""
    raise NotImplementedError("Step 5: weights, KV cache, overhead")


def main() -> None:
    w1, w2, x = make_network()
    expected = predict(w1, w2, x)
    schemes = {
        "int8, whole tensor": lambda w: dequantize(quantize(w, 8)),
        "int8, groups of 32": lambda w: dequantize(quantize(w, 8, 32)),
        "int4, whole tensor": lambda w: dequantize(quantize(w, 4)),
        "int4, groups of 32": lambda w: dequantize(quantize(w, 4, 32)),
        "nf4,  groups of 32": lambda w: dequantize_nf4(quantize_nf4(w, 32)),
        "int2, groups of 32": lambda w: dequantize(quantize(w, 2, 32)),
    }
    print(f"{'scheme':<20}{'error, normal weights':>22}{'same prediction':>17}")
    for name, scheme in schemes.items():
        r1, r2 = scheme(w1), scheme(w2)
        error = relative_error(w1[:, 1:], r1[:, 1:])  # leave the outlier column out
        same = (predict(r1, r2, x) == expected).mean()
        print(f"{name:<20}{error:>22.1%}{same:>17.1%}")

    q = quantize(w1, 4, 32)
    stored = pack_4bit(q.codes).nbytes + q.scales.astype(np.float16).nbytes
    print(f"\nW1: {w1.nbytes:,} bytes -> {stored:,} ({stored * 8 / w1.size} bits per weight)")

    qwen3_8b = ModelSpec(parameters=8.19e9, layers=36, kv_heads=8, head_dim=128)
    print("\nQwen3-8B, 32k context      weights  kv cache  total (GB)")
    for bpw, users in [(16, 1), (bits_per_weight(8, 32), 1), (4.89, 1), (4.89, 8)]:
        m = estimate_memory(qwen3_8b, bpw, context=32_768, concurrency=users)
        label = f"{bpw} bits, {users} user{'s' * (users > 1)}"
        print(f"{label:<26}{m.weights:>8.1f}{m.kv_cache:>10.1f}{m.total:>7.1f}")


if __name__ == "__main__":
    main()
