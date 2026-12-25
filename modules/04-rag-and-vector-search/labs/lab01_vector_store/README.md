# Lab 01: a vector store from scratch

You will build the component every RAG system stands on: something that takes text in and gives
the most similar text back. First an exact store you could ship for a small corpus, then an
approximate index, so that you can see for yourself what "approximate" costs and buys.

**Time:** 2 to 3 hours. **Before you start:** lessons [01](../../lessons/01-embeddings.md) and
[02](../../lessons/02-vector-search-and-indexes.md).

Edit `starter.py`, and run the tests as you go:

```bash
uv run pytest modules/04-rag-and-vector-search/labs/lab01_vector_store
uv run pytest modules/04-rag-and-vector-search/labs/lab01_vector_store -k top_k   # one topic
```

`aiprep` ships a simpler `VectorStore`. Do not read it until you are done.

## Step 1: similarity and top-k

Write `normalize` and `top_k`.

After normalizing, a dot product *is* the cosine, so scoring a query against the whole corpus is one
matrix-vector product: `vectors @ query`. Do not loop over rows in Python; at 20,000 rows the loop
is over a hundred times slower.

Sorting every score to keep five is wasteful. `np.partition` finds the k-th best score in linear
time, and you sort only the winners. Watch what happens to ties: an arbitrary choice among equal
scores makes results change between runs and tests flaky. Return the lowest row first.

**It works when** `-k "normalize or top_k"` passes, including `k` larger than the corpus.

## Step 2: upsert and delete

A document store lives through edits. `add` alone would leave the old version of an edited page
searchable next to the new one, and the model would eventually quote the wrong one. So ids are
stable, and `upsert` replaces.

Three requirements deserve thought:

- **Do not pay twice.** Re-indexing a site nightly should embed only what changed. Return the number
  of texts embedded, so a caller can log it.
- **Fail cleanly.** Embedding is a network call in real life. If it raises, the store must be as it
  was. Do the risky work first and mutate state after.
- **Keep rows aligned.** Ids, texts, metadata and vectors are four parallel structures. After a
  delete, every later row shifts. This is where most bugs in this lab live.

**It works when** `-k "upsert or embedded or embedding or delete"` passes.

## Step 3: filtered search

`where` is a predicate on metadata: "only this customer's documents", "only the current version".
Apply it *before* taking the top k. If you rank first and filter afterwards, a query whose best
matches all belong to somebody else returns nothing, even though good matches exist. When the filter
enforces permissions, doing it first also means forbidden text never leaves the store.

**It works when** `-k "filter or search"` passes.

## Step 4: save, load, and refuse to mix models

Write texts and metadata as JSON and vectors as `.npy`. Loading must not embed anything.

Vectors from two embedding models are not comparable, and nothing crashes if you compare them: both
are arrays of floats, often of the same length. You just get confident nonsense. Store the
`embedder_id` and raise `ValueError` on a mismatch.

**It works when** `-k "round or load"` passes.

## Step 5: an IVF index

Exact search compares the query with everything. An inverted file index clusters the corpus once,
then compares the query with the cluster centres and searches only the `n_probe` closest clusters.

1. `kmeans`: pick starting centroids from the data, assign each vector to the most similar
   centroid, move each centroid to the normalized mean of its members, repeat until assignments stop
   changing. A cluster can end up empty. Taking the mean of nothing gives `nan`, which then spreads.
2. `IVFIndex.__init__`: keep, for each cluster, the array of row numbers in it.
3. `IVFIndex.search`: reuse `top_k` twice, once on centroids and once on candidates. Convert
   candidate positions back to corpus rows. Return the number of vectors compared as well.

**It works when** `-k "kmeans or ivf"` passes.

## Step 6: measure it

An approximate index without a recall number is a guess. Write `recall`, then a `main` that builds a
20,000-vector corpus with `synthetic_vectors`, runs 200 queries, and prints recall@10 and the share of
the corpus compared for several values of `n_probe`. The reference solution prints:

```text
n_probe  recall@10  compared
      1      0.742      1.3%
      2      0.936      2.2%
      4      1.000      4.0%
      8      1.000      8.1%
     16      1.000     16.3%
    100      1.000    100.0%
```

Before moving on, write down an answer to each of these:

- Which neighbours does `n_probe=1` miss, and why would a query near a cluster boundary suffer most?
- This data has neat clusters. What do you expect on data with none? Raise the noise `scale` in
  `synthetic_vectors` to 0.5 and check.
- `n_probe=100` is exact but slower than plain `top_k`. Where does the extra time go?

## Stretch goals

1. **Quantize.** Store vectors as `int8` (scale by 127), search with those, then re-score the best 50
   with full precision. Measure memory and recall.
2. **Filtered IVF.** Add a filter to `IVFIndex.search`. With a filter that keeps 1% of rows, how many
   lists must you probe to find 10 results? Lesson 02 describes how databases handle this.
3. **Real embeddings.** Swap `HashEmbedder` for `OpenAIEmbedder`, or point it at a local Ollama
   embedding model, and repeat the recall table on your own notes.
4. **Compare with a library.** Build an HNSW index with `faiss` or `hnswlib` over the same data and
   plot recall against queries per second for both.
