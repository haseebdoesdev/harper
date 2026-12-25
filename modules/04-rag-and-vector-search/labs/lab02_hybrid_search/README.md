# Lab 02: hybrid search you can measure

Larkspur (a fictional backup product) has 48 help passages and 27 test questions with known answers.
You will build keyword search, combine it with vector search, add a reranker, and find out from
numbers, not intuition, which of them helps on which kind of question.

**Time:** 3 hours. **Before you start:** [lesson 04](../../lessons/04-hybrid-search-and-reranking.md).

```bash
uv run pytest modules/04-rag-and-vector-search/labs/lab02_hybrid_search
```

Open `corpus.json` first and read ten passages and all the questions. Each question has a `kind`:

| Kind | Example | What makes it hard |
|---|---|---|
| `exact` | `what is error LK-4201` | One identifier decides it, and LK-4210, LK-4021 and LK-4012 look alike |
| `variant` | `encrypting uploads` | The passage says "encrypted" and "upload": same words, different forms or typos |
| `paraphrase` | `how do I get my money back` | The passage shares no useful word with the question |

A *searcher* throughout this lab is a function `(query, k) -> list of passage ids, best first`. Because
every searcher has the same shape, anything can be compared, fused or wrapped.

## Step 1: metrics before search

Write `recall_at_k`, `reciprocal_rank` and `evaluate` first. You cannot improve what you cannot score,
and doing it now stops you from tuning by looking at two favourite queries.

`evaluate` must ask the searcher for at least 10 results even when `k` is 1. Mean reciprocal rank needs
to see where the right passage landed, not only whether it made the cut.

**It works when** `-k "recall or reciprocal or averages"` passes.

## Step 2: BM25

1. `tokenize`: lowercase, drop `STOP_WORDS`, and keep `lk-4012` as *one* token. A plain `\w+` splits it into
   `lk` and `4012`, and then every error passage matches on `lk`.
2. `__init__`: per-passage word counts and lengths, the average length, and `postings`: a map from
   each word to the passages containing it. Postings are why keyword search is fast. A query
   touches only passages that share a word with it.
3. `idf` and `scores`, from the formula in lesson 04:

$$
\text{idf}(w) = \ln\left(1 + \frac{N - n_w + 0.5}{n_w + 0.5}\right) \qquad
\text{score} = \sum_{w \in q} \text{idf}(w) \cdot \frac{f_w (k_1 + 1)}{f_w + k_1 (1 - b + b \cdot |d| / \text{avgdl})}
$$

One test compares your score with a calculation done by hand. If it fails, do the arithmetic in the
test's comment yourself and print your intermediate values.

**It works when** `-k "tokenize or idf or bm25"` passes.

## Step 3: fuse two rankings

BM25 scores are unbounded and cosines sit between -1 and 1, so adding them is meaningless. Reciprocal
rank fusion throws scores away and uses positions: each list contributes `1 / (c + position)`.

In `hybrid_searcher`, fetch `depth` results from every searcher, *then* fuse, *then* cut to `k`. If you
fetch only `k`, a passage ranked 6th by both can never win, though agreement is the very signal you
are fusing for.

**It works when** `-k "vector or fusion or hybrid"` passes.

## Step 4: rerank with a model

A retriever scores passages without ever reading question and passage together. A reranker does read
them together. It is slower and better, so it only sees the shortlist.

Ask the model for a `Ranking` of passage *numbers*. Models handle small integers more reliably than
ids. Then distrust what comes back: numbers out of range, repeats, omissions, refusals, broken JSON.
`rerank` must return every candidate exactly once whatever happens, and fall back to the original order
when the answer is unusable. A reranker is an improvement, so its failure should not break search.

Watch Python's negative indexing. `ids[n - 1]` with `n = 0` quietly returns the last passage.

**It works when** `-k rerank` passes.

## Step 5: read the table

Write `main` and run it. With the offline `HashEmbedder` you should see:

```text
recall@3         exact     variant  paraphrase         all         MRR
bm25              1.00        0.43        0.20        0.56        0.52
vector            1.00        0.86        0.40        0.74        0.66
hybrid            1.00        0.86        0.40        0.74        0.69
```

`HashEmbedder` matches spelling, not meaning, so nothing here solves paraphrases. Below is the same code
and corpus with a real embedding model (`all-MiniLM-L6-v2`), and a small cross-encoder
(`ms-marco-MiniLM-L6-v2`) as the reranker over 10 candidates:

```text
recall@1         exact     variant  paraphrase         all         MRR
bm25              0.90        0.29        0.20        0.48        0.52
minilm            0.40        0.86        0.85        0.69        0.82
hybrid            0.90        0.86        0.45        0.72        0.85
hyb+rerank        1.00        0.86        0.80        0.89        0.93
```

Answer these before moving on:

- The embedding model puts the right passage first for only 40% of `exact` questions. Why are error codes
  so hard for it?
- Hybrid *hurt* paraphrases (0.85 to 0.45) while rescuing codes. Where does the damage come from? What
  did the reranker undo?
- `how do I get my money back` never surfaces `refund` offline. Can any reranker fix that?
- 27 questions is few. How many have to flip to move an overall score by 0.04?

## Stretch goals

1. **Semantic embeddings.** Pass `OpenAIEmbedder()` to `vector_searcher` (or an Ollama embedding model via
   `base_url`), then add a reranked row with a real model from `get_llm()`.
2. **Weighted fusion.** Give each ranking a weight. Tune it on half the questions, report on the other half.
3. **Query-aware routing.** If the query contains something shaped like `LK-\d+`, use BM25 alone. Does that
   beat fusion? What does it cost you later?
4. **Harder data.** Write 20 more questions the way a frustrated customer would. Do your conclusions hold?
