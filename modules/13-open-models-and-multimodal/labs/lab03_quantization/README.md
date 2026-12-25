# Lab 03: Quantize a model

You will compress weights to 8 and 4 bits, watch a single outlier ruin the simple approach, fix it
the way real formats do, and build the calculator that tells you which GPU to rent.

**Before you start:** [Quantization and hardware sizing](../../lessons/02-quantization-and-hardware.md).
**Time:** 90 minutes.

Edit `starter.py`, then run the tests:

```bash
uv run pytest modules/13-open-models-and-multimodal/labs/lab03_quantization
```

`quant_task.py` supplies a small network with one planted outlier: a feature with tiny inputs and
weights 25 times larger than the rest.

## Step 1: symmetric integer quantization

Write `quantize` and `dequantize`. `to_groups` is done for you: it reshapes the weights to
`(groups, group_size)`. For each group:

- the largest code is `2**(bits-1) - 1`, which is 127 for 8 bits and 7 for 4 bits
- `scale = max(|w|) / largest`
- `code = round(w / scale)`, clipped to `[-largest, largest]`

A group of zeros has scale 0, and dividing by it fills your model with NaN. Use 1 instead.

**It works when** no weight moves by more than half a step.

## Step 2: measure the damage

`relative_error` is the norm of the difference over the norm of the original. An error of 0% is
perfect and 100% is as bad as deleting the weights.

## Step 3: real 4-bit storage

numpy has no 4-bit type, so your codes still occupy a byte each. Pack two per byte, first code in
the low half. Negative codes are the trap: `-1` as `int8` is `11111111`, and its upper bits will
overwrite the neighbour unless you mask with `& 0x0F`. When unpacking, values above 7 were
negative.

Then write `bits_per_weight`, which adds each group's share of its scale. 8 bits in groups of 32
with a 16-bit scale costs 8.5 bits, which is what llama.cpp reports for its `Q8_0` format.

## Step 4: NF4

Integer codes are evenly spaced, but trained weights are not evenly distributed: most sit near
zero. NF4, the format QLoRA uses, spends its 16 values where the weights are. Scale each group to
`[-1, 1]` and store the index of the nearest entry in the `NF4` table.

**It works when** NF4 beats 4-bit integers on normally distributed weights.

## Step 5: size the hardware

Write `estimate_memory`:

- weights: `parameters * bits_per_weight / 8`
- KV cache per token: `2 * layers * kv_heads * head_dim * kv_bits / 8` (2 for key and value)
- the cache is multiplied by context length and by concurrent users, the weights by neither
- overhead: a share of the sum of the two

Use `kv_heads`, not the number of attention heads. Mixing them up overstates Qwen3-8B's cache four
times.

## What you should see

```text
scheme               error, normal weights  same prediction
int8, whole tensor                   18.7%            84.9%
int8, groups of 32                    2.2%            98.8%
int4, whole tensor                  100.0%            17.4%
int4, groups of 32                   25.9%            77.8%
nf4,  groups of 32                   20.3%            81.5%
int2, groups of 32                   70.6%            39.9%

W1: 131,072 bytes -> 18,432 (4.5 bits per weight)

Qwen3-8B, 32k context      weights  kv cache  total (GB)
16 bits, 1 user               16.4       4.8   23.3
8.5 bits, 1 user               8.7       4.8   14.9
4.89 bits, 1 user              5.0       4.8   10.8
4.89 bits, 8 users             5.0      38.7   48.0
```

Read it closely:

- One outlier sets the scale for the whole tensor. At 4 bits every normal weight rounds to zero,
  and the network is guessing. Even 8 bits with one scale does worse than you would expect.
- Groups confine the damage to the 32 weights that share the outlier's group.
- NF4 beats 4-bit integers at the same size.
- 2 bits is too few here, whatever the grouping.
- With eight users, an 8B model at 4.89 bits needs far more memory for its cache than for its
  weights. Quantizing the weights further would barely help.

The "same prediction" column is harsher than real life. This network is random, so many of its
decisions are near ties that any nudge will flip. Trained models are more robust, but the ranking
of the schemes carries over. Always measure your own task.

## Stretch goals

1. Sweep the group size over 16, 32, 64, 128 and 256. Plot error against bits per weight.
2. Add asymmetric quantization with a zero point. When does it beat symmetric?
3. Instead of the maximum, search for the scale that minimises squared error in each group.
4. Quantize a real model with llama.cpp at two levels, and compare them on your own evaluation set.
