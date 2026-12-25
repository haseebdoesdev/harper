# Lab 02: attention in numpy

**Time:** about 2 hours. **You need:** [lesson 3](../../lessons/03-attention-from-scratch.md) and basic numpy.

You will build the operation at the heart of every current LLM, and then the KV cache that makes generation affordable. The last test proves that the cache changes the amount of work and not the result.

Work in `starter.py`. From the course root:

```bash
uv run pytest modules/01-llm-fundamentals/labs/lab02_attention -k step1
```

Tip: shapes are where attention code goes wrong. When stuck, print `.shape` after each line.

## Step 1: softmax

Write `softmax(x)`. It works along the **last** axis, so that a matrix gives one distribution per row.

Subtract each row's maximum before exponentiating. The result is mathematically the same, and `exp(1000)` no longer overflows. Use `keepdims=True` so that shapes line up.

## Step 2: the causal mask

Write `causal_mask(queries, keys)`. It returns a boolean array of that shape, `True` where looking is **allowed**.

With equal numbers this is a lower triangle: position 0 sees itself, position 1 sees 0 and 1, and so on.

From step 5 on, there are more keys than queries, because old keys come from the cache. The queries are then the *last* positions. Two queries and four keys give:

```text
query 0 (position 2):  True True True False
query 1 (position 3):  True True True True
```

*Hint:* look up the `k` argument of `np.tril`.

## Step 3: attention

Write `attention(q, k, v, mask)`. Return the output and the weights.

1. Scores: `q` times the transpose of `k`. Swap only the last two axes (`np.swapaxes(k, -1, -2)`), so that it also works with a heads axis in front.
2. Divide by the square root of the size of the last axis of `q`.
3. Where the mask is `False`, set the score to `-np.inf`.
4. Softmax gives the weights. The weights times `v` give the output.

*Check:* a test uses a query that matches exactly one key. The output should be that key's value.

## Step 4: many heads

Write `split`, `join` and `__call__` in `MultiHeadAttention`. The weight matrices already exist.

- `split` goes from `(positions, dim)` to `(heads, positions, head_dim)`. Reshape to `(positions, heads, head_dim)` first, then transpose. Going directly to the final shape runs without error and scrambles the data.
- `join` is the exact inverse.
- `__call__` multiplies `x` by `wq`, `wk` and `wv`, splits each, applies attention with a causal mask, joins, and multiplies by `wo`. Ignore `cache` for now.

*It works when* changing position 3 leaves the outputs of positions 0 to 2 untouched. That is causality.

## Step 5: the KV cache

Write `KVCache.append`. Join the new keys and values to the stored ones along the **positions** axis, store the result and return everything.

In `__call__`, if there is a cache, pass the new `k` and `v` through it. The mask must now be made for the number of queries *and* the number of keys.

*It works when* feeding tokens one at a time gives the same result as feeding them all at once, and also when you feed three and then two. This is exactly what a server does: prefill the prompt, then decode token by token.

## See it work

```bash
uv run python modules/01-llm-fundamentals/labs/lab02_attention/starter.py
```

## If you are stuck

| Symptom | Likely cause |
|---|---|
| `nan` in the output | a mask that hides *everything* in a row, or softmax overflow |
| split and join test fails, shapes are right | missing transpose |
| steps 1 to 4 pass, step 5 is off by a little | mask built from the number of queries only |

## Stretch goals

1. **Count the work.** Time the generation of 500 positions one by one, with the cache and without it (recomputing everything at every step). Plot both.
2. **Add positions.** Without the mask, shuffle the input rows and show that the output rows are merely shuffled. Then add position information and show that this no longer holds.
3. **Share keys.** Implement grouped-query attention: 4 query heads and 2 key and value heads. By how much does the cache shrink?
4. **Make a whole block.** Add normalization, residual connections and an MLP, and stack two blocks. All that is missing for a language model is an embedding table, an output layer and training.
