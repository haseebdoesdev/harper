# 2. Quantization and hardware sizing

## The problem

Qwen3-8B has 8.19 billion parameters. Published as 16-bit numbers, that is 16.4 GB of weights, which
does not fit on a 12 GB graphics card. The same model stored at just under 5 bits per weight is
5 GB, and it does.

**Quantization** means storing numbers with fewer bits. It is why capable models run on laptops. This
lesson explains how it works and what it costs, then answers the question you will be asked
constantly: *what hardware do we need?*

## Numbers in a model

Weights are usually trained and published in `bf16`, a 16-bit floating point format, at 2 bytes each.
The useful rule is:

> gigabytes of weights = billions of parameters x bits per weight / 8

| Format | Bits | 8.19B parameters |
|---|---|---|
| fp32 | 32 | 32.8 GB |
| bf16 / fp16 | 16 | 16.4 GB |
| 8-bit | about 8.5 | 8.7 GB |
| 4-bit (Q4_K_M) | about 4.9 | 5.0 GB |

Why "about 8.5" for 8-bit? Because the integers are not the whole story.

## How quantization works

Take four weights and squeeze them into 4-bit signed integers. We use the range -7 to 7:

1. Find the largest magnitude: 0.70.
2. Compute a **scale** so that it maps to 7: 0.70 / 7 = 0.10.
3. Divide each weight by the scale and round.
4. Store the integers and the scale. To use a weight, multiply back.

```python
import numpy as np

weights = np.array([0.70, -0.32, 0.11, 0.04])
scale = np.abs(weights).max() / 7
codes = np.round(weights / scale).astype(int)
print("scale   ", round(scale, 3))
print("codes   ", codes.tolist())
print("restored", (codes * scale).round(2).tolist())

weights[0] = 7.0  # one outlier
scale = np.abs(weights).max() / 7
print("with an outlier", (np.round(weights / scale) * scale).round(2).tolist())
```

```text
scale    0.1
codes    [7, -3, 1, 0]
restored [0.7, -0.3, 0.1, 0.0]
with an outlier [7.0, -0.0, 0.0, 0.0]
```

The first result is close. The error is at most half a scale step per weight. The second is a
disaster: one large value stretched the scale until everything else rounded to zero.

Trained models contain outliers like that. The standard fix is to give every small **group** of
weights its own scale, so an outlier only spoils its neighbours. With groups of 32 and a 16-bit scale,
each weight pays 16/32 = 0.5 extra bits. Hence 8.5.

In [lab 03](../labs/lab03_quantization/README.md) you build this and measure it on a small network.
Grouping turns 4-bit quantization from useless (the network guesses) into usable.

### Better ways to spend 4 bits

Even spacing wastes codes, since most trained weights sit near zero. Real formats improve on it:

- **NF4** places its 16 values where a normal distribution has its mass. QLoRA uses it for training
  on top of a frozen model.
- **K-quants**, the `Q4_K_M` family in llama.cpp, use nested groups and give sensitive layers more
  bits.
- **GPTQ and AWQ** use sample text to decide which errors matter. They take longer to produce and
  target GPU serving.
- **Low-bit floating point**, such as MXFP4, is used when a model is *trained* knowing it will be
  quantized. OpenAI's gpt-oss models were post-trained this way, and all their published evaluations
  used the 4-bit weights. For these there is no "full precision original" to prefer.

You rarely run a quantizer yourself, because popular models are published already quantized. When you
do, with llama.cpp, it takes two commands (from its documentation, not run here):

```bash
python convert_hf_to_gguf.py --outfile model-bf16.gguf --outtype bf16 ./my-model
./build/bin/llama-quantize model-bf16.gguf model-Q4_K_M.gguf Q4_K_M
```

**GGUF** is a single file containing weights, tokenizer and chat template. The llama.cpp documentation
measures these sizes for Llama-3.1-8B:

| Type | Bits per weight | Size (GiB) | Use it when |
|---|---|---|---|
| Q8_0 | 8.50 | 7.95 | You have room and want to stop worrying |
| Q6_K | 6.56 | 6.14 | A careful middle |
| Q5_K_M | 5.70 | 5.33 | |
| Q4_K_M | 4.89 | 4.58 | The usual default |
| Q3_K_M | 4.00 | 3.74 | Only if 4-bit does not fit |
| Q2_K | 3.16 | 2.95 | Consider a smaller model instead |

### What quality do you lose?

There is no honest single number. As rough guidance, 8-bit is usually hard to tell from the original,
4-bit has a small loss that some tasks notice, and quality falls quickly below that. Losses show up
first in long reasoning, exact formats, code, and less common languages, and hardly at all in casual
chat. This is dangerous, because casual chat is how people test.

Two rules hold up well:

- **A larger model at 4 bits usually beats a smaller one at 16 bits** in the same memory. Try it on
  your own evaluation set.
- **Evaluate the exact file you will deploy.** Scores from the model card belong to a different
  artefact.

## The memory everyone forgets: the KV cache

Weights are only part of the bill. While generating, a transformer stores a **key** vector and a
**value** vector for every token it has seen, in every layer, so that it does not have to recompute
them (see [module 01](../../01-llm-fundamentals/README.md) on attention). This **KV cache** grows with
every token of every conversation.

> bytes per token = 2 x layers x key-value heads x head dimension x bytes per number

Qwen3-8B's `config.json` says 36 layers, 8 key-value heads and a head dimension of 128. At 16 bits:

```python
layers, kv_heads, head_dim, bytes_each = 36, 8, 128, 2
per_token = 2 * layers * kv_heads * head_dim * bytes_each
print(f"{per_token:,} bytes per token")
for context in (4_096, 32_768):
    for users in (1, 8):
        print(f"{context:>6} tokens x {users} users = {per_token * context * users / 1e9:.1f} GB")
```

```text
147,456 bytes per token
  4096 tokens x 1 users = 0.6 GB
  4096 tokens x 8 users = 4.8 GB
 32768 tokens x 1 users = 4.8 GB
 32768 tokens x 8 users = 38.7 GB
```

Read the last line again. Eight people with long conversations need 39 GB of cache for a model whose
4-bit weights are 5 GB. Agents make this worse than chat, because their histories fill with tool
output. When a server runs out of memory in production but worked in the demo, this is nearly always
why.

Note the **key-value heads**. This model has 32 attention heads but only 8 key-value heads, since
groups of heads share them. That one design choice cuts the cache by four. Newer architectures go
further with sliding windows and compressed attention, so for them this formula is an upper bound.

You can reduce the cache by:

- shortening contexts, which you should do anyway (see
  [module 05](../../05-memory-and-state/README.md))
- quantizing the cache. In Ollama, `OLLAMA_KV_CACHE_TYPE=q8_0` halves it, with little quality loss
  according to its documentation
- sharing it. If every request starts with the same system prompt, servers can store that prefix
  once
- limiting concurrency and queueing the rest

## A sizing recipe

1. Weights: parameters x bits per weight / 8.
2. Cache: bytes per token x context x **concurrent** users.
3. Add 10 to 20% for buffers and the runtime. This is a rule of thumb, so measure.
4. Compare with the memory of the card, and leave some room.

For Qwen3-8B with 32k contexts, the calculator from lab 03 gives:

| Setup | Weights | KV cache | Total with 10% | Fits on |
|---|---|---|---|---|
| 16-bit, 1 user | 16.4 | 4.8 | 23.3 GB | 24 GB, barely |
| 8.5-bit, 1 user | 8.7 | 4.8 | 14.9 GB | 16 GB, barely |
| 4.89-bit, 1 user | 5.0 | 4.8 | 10.8 GB | 12 GB |
| 4.89-bit, 8 users | 5.0 | 38.7 | 48.0 GB | 80 GB |

If the model does not fit, runtimes such as llama.cpp can keep some layers on the CPU. It works, but
the slow part sets the pace. If it does not fit on one GPU, servers can split it across several.

## How fast will it be?

Two phases have different limits:

- **Prefill** processes the prompt. All prompt tokens are handled together, so it is limited by raw
  compute. It decides the time to the first token.
- **Decode** produces one token at a time. Each token has to read every active weight from memory, so
  it is limited by **memory bandwidth**. It decides the streaming speed.

This gives a simple ceiling for decode speed for one user:

> tokens per second is at most memory bandwidth / gigabytes of active weights

```python
models = {
    "8B dense, 16-bit": 8.19 * 16 / 8,
    "8B dense, 4.89-bit": 8.19 * 4.89 / 8,
    "27.8B dense, 4.89-bit": 27.8 * 4.89 / 8,
    "21B MoE, 3.6B active, 4.89-bit": 3.6 * 4.89 / 8,
}
print(f"{'':<32}{'80 GB/s':>9}{'400 GB/s':>10}{'1000 GB/s':>11}")
for name, gigabytes in models.items():
    print(
        f"{name:<32}"
        + "".join(f"{b / gigabytes:>{w}.0f}" for b, w in ((80, 9), (400, 10), (1000, 11)))
    )
```

```text
                                  80 GB/s  400 GB/s  1000 GB/s
8B dense, 16-bit                        5        24         61
8B dense, 4.89-bit                     16        80        200
27.8B dense, 4.89-bit                   5        24         59
21B MoE, 3.6B active, 4.89-bit         36       182        454
```

The columns are round numbers in the range of an ordinary laptop, a high-end unified memory machine,
and a high-end consumer GPU. Look up your own. Real speeds are lower than the ceiling.

Three lessons are in that table. Quantizing makes decoding *faster*, not just smaller, because there
is less to read. A mixture-of-experts model decodes like a much smaller one. And a machine with lots
of slow memory can hold a big model, but not run it at a comfortable speed. People read about 5 words
per second, so 10 tokens per second feels fine in chat. It feels terrible in an agent that generates
several thousand tokens before it answers.

With many users, the server batches them. One pass over the weights then produces a token for every
user in the batch, so total throughput rises far above this ceiling while each user's speed falls a
little. That is how hosted providers make money, and why a GPU serving one person is so expensive per
token.

## What goes wrong

- **Sizing for one user.** Always multiply the cache by peak concurrency.
- **Sizing for the average context.** One agent that pastes a log file can evict everyone else.
- **Trusting "it loaded".** The cache may be allocated later, so test with full-length contexts at
  full concurrency.
- **Comparing GB with GiB.** 16 GiB is 17.2 GB. Near the limit, this matters.
- **Quantizing twice.** Converting a 4-bit file to another 4-bit format stacks the errors. Start from
  the original weights.
- **Silent fallback to CPU.** The model runs ten times slower and nobody knows why. `ollama ps` shows
  where a model is loaded.

## When not to quantize

If you have the memory, 8 or 16 bits removes one suspect from every debugging session. Do not
quantize when establishing the baseline that you will compare other versions with, or before
fine-tuning, unless you use a method designed for it such as
[QLoRA](04-lora-and-qlora.md). And before dropping to 3 bits to fit a large model, try the next size
down at 4 or 5 bits.

## Check yourself

1. A 70-billion-parameter model at 4.9 bits per weight: how much memory for the weights?
2. You halve the bits per weight, but the server still runs out of memory under load. Why, and what do
   you change?
3. Why does giving each group of weights its own scale help, and what does it cost?
4. A mixture-of-experts model with 21B total and 3.6B active parameters runs much faster than a dense
   21B model. Does it need less memory?

<details>
<summary>Answers</summary>

1. 70 x 4.9 / 8 = about 43 GB, before any cache.
2. The KV cache is dominating, and it does not shrink with the weights. Reduce context length or
   concurrency, quantize the cache, share prefixes, or add memory.
3. An outlier only stretches the scale of its own group. The cost is the storage for the scales: 0.5
   bits per weight for a 16-bit scale per 32 weights.
4. No. All experts must be in memory, because any of them can be chosen for the next token. Only the
   amount read per token falls.

</details>

## Next

Build it in [lab 03: quantize a model](../labs/lab03_quantization/README.md), or continue to
[When to fine-tune](03-when-to-fine-tune.md).

## Further reading

- [llama.cpp quantization guide](https://github.com/ggml-org/llama.cpp/blob/master/tools/quantize/README.md), with the full size table
- [Ollama FAQ](https://docs.ollama.com/faq): context length, cache types and parallel requests
- [Efficient Memory Management for LLM Serving with PagedAttention](https://arxiv.org/abs/2309.06180)
- [PEFT: quantization](https://huggingface.co/docs/peft/main/en/developer_guides/quantization)
