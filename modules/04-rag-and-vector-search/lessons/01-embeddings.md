# Lesson 01: Embeddings

## The problem: computers compare spelling, people compare meaning

A customer types "how do I get my money back". Your help page says "Refunds are returned to the card you
used". To a person that is a perfect match. To `str.find`, SQL `LIKE` or a keyword index, the two share
nothing.

You could write a list of synonyms: refund, money back, reimbursement. Then someone writes "I was charged
twice and want that fixed", and the list has failed again. What you want is a function that turns any text
into something you can do arithmetic on, so that texts with similar meaning land close together. That function
is an **embedding model**, and its output is an **embedding**: a fixed-length list of numbers.

It is the foundation of semantic search, and of the pattern this module is about.
**Retrieval-augmented generation (RAG)** means finding relevant text first and putting it in the prompt, so
the model answers from your documents instead of from what it memorized in training. Everything downstream
depends on that finding step.

## The intuition: a map of meaning

Think of a city map. Every address becomes two numbers, and those numbers let you ask "what is near here?"
without knowing any street names. An embedding does the same for text, with hundreds or thousands of
coordinates instead of two.

No single coordinate means "is about refunds". Meaning is spread across all of them, so you cannot read an
embedding. You can only compare it with others *from the same model*. Two models draw two unrelated maps. A
position on one tells you nothing about the other, even when both use the same number of coordinates.

Where does the map come from? Modern embedding models are transformers
([module 01](../../01-llm-fundamentals/README.md)) trained on pairs that belong together: a question and its
answer, a title and its article. Training pulls the vectors of each pair together and pushes other
texts in the batch away. This is **contrastive learning**. The model never receives a definition of
similarity. It absorbs whatever "belongs together" meant in its training pairs, and you will see below that
this is not always what you mean.

## The mechanism: measuring closeness

Given two vectors, the usual measure is **cosine similarity**, the cosine of the angle between them:

$$
\cos(a, b) = \frac{a \cdot b}{\lVert a \rVert \, \lVert b \rVert}
$$

The numerator is the dot product: multiply matching coordinates and add up. The denominator divides out the
lengths, so only direction counts. The result runs from -1 (opposite) through 0 (unrelated) to 1 (same
direction).

Do one by hand, with $a = (3, 4)$ and $b = (4, 3)$. The dot product is $3 \cdot 4 + 4 \cdot 3 = 24$. Both
lengths are $\sqrt{9 + 16} = 5$. So the cosine is $24 / 25 = 0.96$.

If you scale every vector to length 1 in advance, the denominator is always 1 and **the dot product is the
cosine**. That is why `aiprep` embedders return unit vectors, and why a search over a whole corpus is one
matrix multiplication:

```python
import numpy as np

a, b = np.array([3.0, 4.0]), np.array([4.0, 3.0])
print(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))

unit_a, unit_b = a / np.linalg.norm(a), b / np.linalg.norm(b)
print(round(float(unit_a @ unit_b), 2))
```

```text
0.96
0.96
```

You will also meet **Euclidean distance**, the straight-line distance between points. For unit vectors
it carries the same information, since $\lVert a - b \rVert^2 = 2 - 2\cos(a, b)$. Ranking by smallest distance and
ranking by largest cosine give the same order. The choice only matters if your vectors are not normalized.

## Two embedders: one fake, one real

The labs use `HashEmbedder`, which needs no key and no download. It hashes each word and each group of three
letters to a coordinate and counts them. It is deterministic and honest about being shallow: it sees spelling.

```python
from aiprep import HashEmbedder

sentences = [
    "Refunds are returned to the card you used.",
    "Reset your password from the sign-in page.",
    "How do I get my old laptop back?",
    "Our office is closed on Sundays.",
]
embedder = HashEmbedder()
query = embedder.embed(["how do I get my money back"])[0]
for score, sentence in zip(embedder.embed(sentences) @ query, sentences):
    print(f"{score:6.2f}  {sentence}")
```

```text
  0.00  Refunds are returned to the card you used.
  0.03  Reset your password from the sign-in page.
  0.79  How do I get my old laptop back?
 -0.01  Our office is closed on Sundays.
```

It loves the laptop sentence because the words match, and gives the right answer exactly zero.

Now a real model. `all-MiniLM-L6-v2` is small, free, and runs on a laptop CPU. It turns each text into 384 numbers.
The library is not part of this course's environment, so add this below the previous block and run the file with
`uv run --with sentence-transformers python your_file.py` (the first run downloads PyTorch and the model):

```python
# Needs sentence-transformers
from sentence_transformers import SentenceTransformer

model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
query = model.encode(["how do I get my money back"], normalize_embeddings=True)
print((model.encode(sentences, normalize_embeddings=True) @ query[0]).round(2))
```

```text
[0.53 0.31 0.4  0.1 ]
```

The refund sentence now wins at 0.53, with no important word in common. That is the entire reason embeddings
matter. Notice also the runner-up: the laptop sentence still scores 0.40. The gap between right and wrong
is 0.13, not the chasm you might expect.

## What embeddings get wrong

Here are more scores, measured with the same two embedders. Cover the last two columns and guess first.

| Text A | Text B | MiniLM | Hash |
|---|---|---:|---:|
| Refunds are available after 30 days. | You can get your money back once a month has passed. | 0.65 | 0.00 |
| Refunds are available after 30 days. | Refunds are **not** available after 30 days. | **0.95** | 0.91 |
| The dog bit the man. | The man bit the dog. | **0.98** | 1.00 |
| Error LK-4012 | Error LK-4021 | **0.69** | 0.68 |
| Error LK-4012 | The backup disk is full | 0.18 | -0.06 |
| She sat on the river bank. | She rested beside the water. | 0.59 | 0.44 |
| She sat on the river bank. | She deposited cash at the bank. | 0.55 | 0.55 |
| car | automobile | 0.86 | 0.00 |
| car | carpet | 0.39 | 0.34 |

Each surprising row is a production bug waiting for you.

**Negation barely registers.** A policy and its exact opposite score 0.95, higher than a true paraphrase
(0.65). To the model, both sentences are "about refund availability after 30 days", and topic is mostly what
an embedding captures. If your corpus contains an old policy and the new one that reverses it, both will be retrieved.
Handle that with metadata (keep only the current version) and by letting the language model read the text. Never
decide agreement or contradiction from a similarity score.

**Who did what to whom barely registers** either. 0.98 for the dog and the man.

**Identifiers blur.** Two unrelated error codes score 0.69, while a code and its own explanation score 0.18.
Codes, part numbers and surnames carry little meaning the model could have learned. Lesson 04 fixes this with keyword search.

**Scores have no absolute meaning.** With this model, two random help passages from the lab 02 corpus have a
median similarity of 0.15, but one pair in twenty exceeds 0.58, which is more than the correct answer to
the refund question scored. Another model puts everything between 0.7 and 0.9. So "accept if similarity is above 0.8", copied from a
blog post, is meaningless for you. Use scores to *rank*. If you need a cutoff, measure it on your own data,
and expect it to only filter out junk.

## Long text: one vector must summarize everything

An embedding has the same size for a word and for a page. The more topics you put in, the more each one is
diluted. Take the refund passage from the lab corpus, then bury it among four unrelated passages, and compare both with
"can I get a refund":

| Text embedded | Similarity |
|---|---:|
| The refund passage alone | 0.43 |
| Five passages, one of them about refunds | 0.26 |

Same words, same answer inside, nearly half the signal gone. There is also a hard limit. This model cuts its input
off after 256 tokens and says nothing. OpenAI's current models accept up to 8,192 tokens. Text past a silent cut-off
is simply not searchable, and you will not get an error. Both facts lead to **chunking**, the subject of lesson 03.

## Queries and documents are not alike

A question and its answer have different shapes: one is short and interrogative, the other long and declarative. Many
embedding models are trained with this asymmetry in mind, and expect you to say which one you are embedding,
through a parameter or a prefix such as `query:` and `passage:`. Skipping it does not fail. It just makes search worse.
Read the model card of whatever you choose, and look for exactly this.

A related trick is **HyDE** (hypothetical document embeddings): ask a language model to write a made-up answer,
then search with *that*. The invented facts may be wrong, but its shape and vocabulary resemble the real
document's. It costs one model call per query, so try it when queries are terse and plain search is failing.

## Choosing a model

What matters, roughly in order:

1. **Quality on your data.** Public leaderboards such as MTEB (Massive Text Embedding Benchmark) are a way to build a shortlist, not to
   pick a winner. They average across tasks you may not care about. Lab 02 shows how to test on your own questions, which takes an
   afternoon.
2. **Languages and domain.** An English-only model on Portuguese support tickets fails quietly.
3. **Maximum input length**, and whether longer input raises an error or is cut.
4. **Where it runs.** With a hosted API your documents leave your network. With a local model, you run the servers.
5. **Dimensions.** More numbers cost more memory and time on every search. One million vectors of 1,536 32-bit
   floats take $10^6 \times 1536 \times 4$ bytes, about 6.1 GB, before any index.

As a reference point, OpenAI documents these two (checked December 2026):

| Model | Dimensions | Max input | MTEB score |
|---|---:|---:|---:|
| `text-embedding-3-small` | 1,536 | 8,192 tokens | 62.3% |
| `text-embedding-3-large` | 3,072 | 8,192 tokens | 64.6% |

Twice the storage buys 2.3 points on an average benchmark. For most projects the small one is the right start.

Some models let you **shorten** vectors. They are trained so that the first coordinates carry the most information,
an idea called Matryoshka representation learning after the nested dolls. You keep the first 256 of 3,072
numbers and lose surprisingly little. Two rules: only do it with models trained for it, and *normalize again*
after cutting, because a truncated unit vector no longer has length 1.

```python
rng = np.random.default_rng(0)
full = rng.normal(size=1024)
full /= np.linalg.norm(full)
short = full[:256]
print(f"length after cutting: {np.linalg.norm(short):.2f}")
short = short / np.linalg.norm(short)
print(f"after normalizing:    {np.linalg.norm(short):.2f}")
```

```text
length after cutting: 0.52
after normalizing:    1.00
```

## The commitment you are making

Embedding a corpus is cheap. *Changing your mind* is less so. Because vectors from different models are
incomparable, switching models means re-embedding every document and swapping the whole index in one step. Plan for it from the first day:

- Store the original text next to each vector. A vector cannot be turned back into its text.
- Record the model name, version and dimensions with the index, and refuse to query on a mismatch. You will build this check in lab 01.
- Build the new index beside the old one, compare them on your test questions, then switch traffic.

Treat stored vectors as sensitive data too. [Researchers have shown](https://arxiv.org/abs/2310.06816) that
much of the original text can be reconstructed from an embedding, so "we only store vectors" is not a privacy argument.

## When not to use embeddings

- **Exact lookups.** For an order number or email address, use a database index.
- **Filters.** "Invoices above 500 euros from March" is a SQL query. An embedding cannot count or compare amounts.
- **A small corpus.** If all your text fits comfortably in the prompt, put it there. Anthropic suggests this for knowledge bases under about
  200,000 tokens, roughly 500 pages, since prompt caching makes it affordable. Try it as your baseline before building anything.
- **Decisions about truth.** Similar is not the same as correct, current or consistent.

Embeddings do have good uses beyond search: grouping similar tickets, finding near-duplicates, recommending related
articles, spotting outliers, and routing a message to the category whose examples it most resembles.

## Check yourself

1. A colleague swaps the embedding model for a better one with the same number of dimensions. New documents use the new model, old ones are left
   alone. Nothing crashes. What will users notice?
2. Your corpus holds the 2024 and the 2026 parental leave policies, which contradict each other. Why will embeddings not help
   you pick the right one, and what will?
3. Why does `HashEmbedder` give "The dog bit the man" and "The man bit the dog" a score of exactly 1.00?
4. Someone proposes rejecting any answer whose best chunk scores under 0.75. How would you respond?

<details>
<summary>Answers</summary>

1. Search over new documents works. Similarities between new-style query vectors and old document vectors are essentially noise, so old
   documents show up randomly or not at all. Fix it by re-embedding everything and storing the model's identity with the index.
2. Both are about the same topic, so both score high. Date and status are metadata, not meaning. Filter on "current version" before ranking.
3. It counts words and letter groups and ignores order. Both sentences contain exactly the same words. In search, this is called a bag of words.
4. Ask where 0.75 came from. Score ranges differ between models, and even between kinds of question. In this lesson a correct match scored 0.53.
   Plot scores for answerable and unanswerable questions from your own data. If the groups overlap, as they usually do, no threshold will
   separate them, and the model has to judge from the text (lesson 05).

</details>

**Next:** [Lesson 02: Vector search and indexes](02-vector-search-and-indexes.md)

## Further reading

- [Sentence-BERT](https://arxiv.org/abs/1908.10084) (Reimers and Gurevych, 2019): why comparing sentences needs a dedicated model.
- [Efficient Estimation of Word Representations in Vector Space](https://arxiv.org/abs/1301.3781) (Mikolov et al., 2013): word2vec, where
  the idea took off.
- [Matryoshka Representation Learning](https://arxiv.org/abs/2205.13147) (Kusupati et al., 2022): vectors you can shorten.
- [Precise Zero-Shot Dense Retrieval without Relevance Labels](https://arxiv.org/abs/2212.10496) (Gao et al., 2022): HyDE.
- [OpenAI embeddings guide](https://developers.openai.com/api/docs/guides/embeddings) and the
  [all-MiniLM-L6-v2 model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2).
