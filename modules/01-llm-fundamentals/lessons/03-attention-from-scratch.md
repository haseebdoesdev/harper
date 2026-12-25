# 3. Attention from scratch

## The problem

Read these two sentences:

- "The agent called the tool because **it** needed data."
- "The agent called the tool because **it** was fast."

In the first, "it" is the agent, and in the second, the tool. You worked that out by looking at other words. A model has to do the same. Lesson 1 said that each token becomes a
vector, but the vector for "it" is the same in both sentences. Something has to mix in information from the surroundings, and *which* surroundings matter differs in every
sentence.

That something is **attention**. It is the core idea of the transformer. Knowing it also pays off in practice: it explains context cost, prompt caching, and why input order
matters.

## The intuition: a soft dictionary

A Python dictionary compares your key with the stored keys, finds the one that matches exactly, and returns its value. Attention is a dictionary with two changes. The match is a *degree of
similarity* and not yes or no. And instead of one value, you get a *blend* of all values, weighted by how well their keys match.

Every token produces three vectors, each by multiplying its embedding by a learned matrix:

- a **query**: what am I looking for?
- a **key**: what do I offer?
- a **value**: what do I hand over if chosen?

For "it", the query might mean something like "looking for a noun that could need data". The key of "agent" says "noun, animate, subject". They match well, so much of the value of "agent" flows
into "it".

The descriptions are only a help for us. Nobody writes these meanings. Training finds matrices that lower the loss.

## The mechanism, with numbers

Take three words with two-dimensional vectors, small enough to check by hand:

```python
import numpy as np

words = ["the", "agent", "it"]
q = np.array([[1.0, 0.0], [0.0, 1.0], [0.0, 3.0]])   # what each word is looking for
k = np.array([[1.0, 0.0], [0.0, 2.0], [0.0, 0.5]])   # what each word offers
v = np.array([[1.0, 0.0], [0.0, 1.0], [0.5, 0.5]])   # what each word hands over

scores = q @ k.T / np.sqrt(2)
scores[np.triu_indices(3, k=1)] = -np.inf            # no looking ahead
weights = np.exp(scores) / np.exp(scores).sum(axis=1, keepdims=True)
print("scores for 'it': ", scores[2].round(2))
print("weights for 'it':", weights[2].round(3))
print("output for 'it': ", (weights @ v)[2].round(3))
```

```text
scores for 'it':  [0.   4.24 1.06]
weights for 'it': [0.014 0.947 0.039]
output for 'it':  [0.033 0.967]
```

Step by step for "it", whose query is `[0, 3]`:

**1. Score.** Take the dot product with each key. A dot product multiplies matching entries and adds them up, and it is large when two vectors point the same way.

```text
with "the":   0*1 + 3*0   = 0
with "agent": 0*0 + 3*2   = 6
with "it":    0*0 + 3*0.5 = 1.5
```

**2. Scale.** Divide by the square root of the vector length: √2 ≈ 1.41, giving 0, 4.24 and 1.06. In high dimensions, dot products of random vectors grow with that square root. Without the
correction, softmax would put nearly all weight on one item, and training would stall because the gradients vanish.

**3. Softmax.** Turn the scores into weights that sum to 1: 0.014, 0.947, 0.039.

**4. Mix.** Add up the values, weighted: 0.014·[1, 0] + 0.947·[0, 1] + 0.039·[0.5, 0.5] ≈ [0.033, 0.967].

The new vector for "it" is now 95% the value of "agent". "It" has been resolved.

Written for all tokens at once, this is the famous formula:

```text
Attention(Q, K, V) = softmax(Q Kᵀ / √d) V
```

If you have n tokens, `Q @ K.T` is an n × n table: every token against every other. That is where the **quadratic cost** comes from. Twice the context means four times as many comparisons.

## The causal mask

The model is trained to predict the next token. If a position could look at later ones, it would simply copy the answer. So positions are forbidden to look ahead: before the softmax, all scores
for later positions are set to minus infinity. Since e⁻∞ = 0, their weight becomes exactly 0.

```text
          the  agent   it
the        ok     -     -
agent      ok    ok     -
it         ok    ok    ok
```

Setting the *weights* to zero after the softmax would be wrong. The remaining weights would no longer sum to 1, and information about the hidden tokens would already have leaked into the
normalization.

The mask has a consequence that you will use often. **The result for a token depends only on that token and the ones before it.** Adding text at the end never changes what was computed for the
beginning.

## Many heads

One set of matrices finds one kind of relationship. Language has many at once: which noun a pronoun refers to, which verb belongs to the subject, which bracket is open. So the model runs several
attentions side by side, called **heads**, each with its own matrices.

To keep the cost constant, the vector is divided among them. With 4,096 dimensions and 32 heads, each head works on 128. The results are concatenated and passed through one more matrix, which
mixes them.

```mermaid
flowchart LR
    X["x<br/>(n, 4096)"] --> S["project, split"]
    S --> H1["head 1<br/>(n, 128)"]
    S --> H2["head 2<br/>(n, 128)"]
    S --> H3["..."]
    S --> H32["head 32<br/>(n, 128)"]
    H1 --> J["join, project"]
    H2 --> J
    H3 --> J
    H32 --> J
    J --> Y["output<br/>(n, 4096)"]
```

Researchers have looked at what individual heads do. Some have a clear role, such as attending to the previous token, or finding an earlier occurrence of the current word and copying what came after it. Many do
nothing that we can name.

## The rest of the block

Attention is one part of a transformer layer. A layer looks like this:

```text
x = x + attention(normalize(x))
x = x + mlp(normalize(x))
```

- The **MLP** (multi-layer perceptron) processes each position separately. Attention moves information between positions, and the MLP does something with it. In many models it holds most of the parameters.
- **`x +`** is a **residual connection**. Each layer adds a correction instead of replacing everything. Without this, networks with dozens of layers can hardly be trained.
- **Normalization** keeps the numbers in a reasonable range.

One thing is still missing. Attention by itself does not know the *order* of tokens: shuffle the keys and values together, and the blend is the same. "Dog bites man" and "man bites dog" would look alike to a query. So
position has to be added. The original paper added a position vector to each embedding. Most current models use **rotary position embeddings** (RoPE), which rotate queries and keys by an angle that depends on
their position, so that the dot product depends on the distance between them.

Stack 30 to 100 of these layers, and that is the model.

## The KV cache

During generation, the model produces one token, appends it, and computes the next. Doing it naively means that for the 1,000th token, it recomputes the keys and values for the other 999.

But we just saw that adding to the end changes nothing before it. So keep the keys and values, and compute them only for the new token:

```text
without cache:  step n computes K and V for n tokens
with cache:     step n computes K and V for 1 token, and reuses n - 1
```

For a 1,000-token generation, that is 1,000 key and value computations instead of 1 + 2 + ... + 1,000 = 500,500. Every serving system does this. The new token still has to *compare* itself with all earlier keys, so later
tokens cost a little more than earlier ones.

### Prompt caching is a KV cache that outlives the request

Now lesson 2's caching rule explains itself. A provider keeps the KV cache of your prompt for some minutes. If your next request starts with the same tokens, the stored keys and values are valid, and it continues from there.

If a token differs at position 50, then the keys and values from position 50 on were computed from different input and are all useless. The stored values before position 50 are still good. That is why caching works on
**prefixes**, and why you put stable content first. It is not an arbitrary rule by the provider. It follows from the causal mask.

### Memory

The cache takes space. For each token, every layer stores a key and a value for each head:

```text
bytes per token = 2 x layers x heads x head dimension x bytes per number
```

For a model with 32 layers, 32 heads, a head dimension of 128 and 2-byte numbers, that is 2 · 32 · 32 · 128 · 2 = 524,288 bytes, or half a megabyte *per token*. A 32,000-token conversation needs 16 GB, possibly more than the
model's own weights. This is why long contexts are expensive to serve, and why newer models let several query heads share one key and value head (**grouped-query attention**). With 8 key and value heads instead of 32, the cache
shrinks to a quarter. You will use this formula in [module 13](../../13-open-models-and-multimodal/README.md) to work out whether a model fits on your hardware.

## What goes wrong

**In the code:**

- *Softmax overflow.* `np.exp(1000)` is infinity, and infinity divided by infinity is `nan`. Subtract the maximum first. The result is mathematically identical.
- *Splitting heads with the wrong reshape.* `x.reshape(heads, n, d)` runs without an error and scrambles positions and features. You need `x.reshape(n, heads, d).transpose(1, 0, 2)`. Shapes match in both cases, so only a
  test on values reveals it.
- *Mask the wrong way round.* The model attends only to the future. During training, the loss falls suspiciously fast, because it is reading the answers.

**In interpretation:** attention weights look like an explanation ("the model looked at this word"), and people present them as one. Be careful. There are many layers and heads, the information has already been mixed by the time later layers see it, and high weight does not prove influence on the output.

## When you need this, and when not

You will probably never implement attention at work, because libraries do it with highly optimized GPU code. You need the *consequences* all the time:

| Fact about attention | Consequence for you |
|---|---|
| every token is compared with all earlier ones | long contexts cost time and money |
| the past never changes when you append | stable prefix first; append instead of editing history |
| weights sum to 1 across the context | irrelevant text competes with relevant text |
| the cache takes memory per token | a serving system trades context length against number of users |

## Check yourself

1. In the worked example, what would the weights for "it" be if all three scores were equal?
2. Why is the mask applied before the softmax and not after?
3. You have a cached 10,000-token conversation. You fix a typo in the second message. What does the next request cost? And if you add a correction at the end instead?
4. Attention lets each position gather information from others. What is left for the MLP to do?
5. Compute the size of the KV cache for 8,000 tokens in a model with 40 layers, 8 key and value heads, head dimension 128, and 2 bytes per number.

<details>
<summary>Answers</summary>

1. One third each. "It" would become the plain average of the three values.
2. Softmax normalizes over everything it sees. Masking before it makes the visible weights sum to 1 and keeps the future out completely. Masking after it does neither.
3. Everything after the typo has to be computed again, so nearly 10,000 tokens at the full input price. If you append, almost all 10,000 come from the cache.
4. It transforms each position's gathered information by itself. Without it, the network would only be able to blend values that are already there.
5. 2 · 40 · 8 · 128 · 2 = 163,840 bytes per token. Times 8,000 is about 1.3 GB.

</details>

## Next

[Lab 02: attention in numpy](../labs/lab02_attention/README.md), then
[Lesson 4: Model APIs, streaming and errors](04-model-apis-streaming-and-errors.md)

## Further reading

- [The Illustrated Transformer](https://jalammar.github.io/illustrated-transformer/), Jay Alammar. The best-known visual explanation.
- [The Annotated Transformer](https://nlp.seas.harvard.edu/annotated-transformer/), Harvard NLP. The paper with working code beside it.
- [Attention Is All You Need](https://arxiv.org/abs/1706.03762) (2017).
- [RoFormer](https://arxiv.org/abs/2104.09864) (2021), rotary position embeddings.
- [GQA](https://arxiv.org/abs/2305.13245) (2023), grouped-query attention.
