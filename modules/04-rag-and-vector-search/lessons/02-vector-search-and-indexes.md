# Lesson 02: Vector search and indexes

## The problem: comparing with everything

You have a vector for every chunk of text and one for the query. You want the `k` chunks with the highest cosine
similarity. The honest way is to compare the query with all of them:

```python
import numpy as np

rng = np.random.default_rng(0)


def unit(x):
    return x / np.linalg.norm(x, axis=-1, keepdims=True)


# 5,000 vectors in 100 loose groups: roughly how documents on 100 topics behave.
centers = rng.normal(size=(100, 64))
corpus = unit(centers[rng.integers(100, size=5_000)] + rng.normal(scale=0.7, size=(5_000, 64)))
query = unit(centers[7] + rng.normal(scale=0.7, size=64))


def exact_search(query, corpus, k):
    scores = corpus @ query
    return np.argsort(-scores)[:k]


truth = exact_search(query, corpus, 5)
print(truth, (corpus[truth] @ query).round(2))
```

```text
[2727 3708 1511 4420    5] [0.81 0.8  0.78 0.77 0.77]
```

This is **exact search**, also called *flat* or *brute-force* search. It is always right, needs no index to build or tune, and new
vectors are searchable at once. Its cost grows in a straight line with the corpus: twice the chunks, twice the time.

Do not dismiss it. For 20,000 vectors of 64 numbers, the matrix product takes about 0.1 ms on an ordinary machine. (A Python loop over the
same rows takes a hundred times longer, so let numpy do it.) Embedding the query through an API takes far longer than that.
Many company knowledge bases have fewer than 100,000 chunks and never need more than what you have just seen.

Trouble starts at millions of vectors, or at high query rates. Then you need a way to *not* look at most of the corpus.

## The bargain: approximate nearest neighbours

A sorted list lets you skip data because numbers have an order. In hundreds of dimensions there is no order to exploit, and
classic tree structures end up visiting nearly everything. So practical indexes strike a bargain: they look only at
promising places and accept that they will sometimes miss a true neighbour. This is **approximate nearest neighbour
(ANN) search**.

The measure of that miss rate is **recall@k**: of the true top `k`, what share did the index return? If exact search returns
chunks {1, 2, 3, 4} and the index returns {1, 2, 4, 9}, recall@4 is 0.75.

Keep two meanings of "recall" apart. *Index recall* compares an approximate index with exact search. *Retrieval recall*, in lesson 04 and
06, asks whether the chunks that answer the question were found. An index with perfect recall over useless embeddings still finds useless
chunks.

There are two families worth understanding: partition the space, or build a graph through it.

## IVF: search only the right shelves

Imagine a library with books shelved by topic. Looking for a book on bees, you walk to the nature shelves and ignore the other 90%.

An **inverted file index (IVF)** does this:

1. **Build.** Cluster the vectors with k-means into `n_lists` groups. Each group is described by its centre, the *centroid*.
2. **Search.** Compare the query with the centroids. Pick the closest `n_probe` groups. Search exactly, but only inside those.

With 1,000,000 vectors in 1,000 lists and `n_probe = 10`, you make 1,000 comparisons with centroids and about 10,000 with vectors:
1.1% of the work of exact search.

The mistake it makes is easy to picture. If the query sits near the border between two shelves, some of its true neighbours are on the
other side. With `n_probe = 1` you never see them. Raising `n_probe` buys recall with time, smoothly, at query time, without rebuilding
anything. You will build this index in lab 01 and get this:

| `n_probe` (of 100 lists) | recall@10 | vectors compared |
|---:|---:|---:|
| 1 | 0.742 | 1.3% |
| 2 | 0.936 | 2.2% |
| 4 | 1.000 | 4.0% |

One warning. The centroids are fixed at build time. Build the index on 100 test rows and then load a million real ones, and the shelves no longer
match the books. Load data first, build afterwards, and rebuild when the data has changed a lot.

## HNSW: ask for directions

The other family needs no shelves. Connect every vector to some of its nearest neighbours, and you have a graph. To search, start
anywhere and repeatedly move to whichever neighbour is closest to the query. It is like finding someone in a strange town by asking each
person "who do you know that lives nearer to them?"

Pure greed gets stuck: at some point no neighbour is closer, though a better vector exists elsewhere. The remedy is to keep a list of the best
`ef` candidates seen so far, and to keep exploring from all of them until none can improve the list. Here it is in full:

```python
import heapq


def build_graph(corpus, links=8, shortcuts=4):
    """Link each vector to its nearest neighbours, plus a few random far-away ones."""
    scores = corpus @ corpus.T
    np.fill_diagonal(scores, -np.inf)
    near = np.argpartition(-scores, links, axis=1)[:, :links]
    far = rng.integers(len(corpus), size=(len(corpus), shortcuts))
    graph = [set(map(int, row)) for row in np.hstack([near, far])]
    for node, neighbours in enumerate(list(map(set, graph))):
        for other in neighbours:
            graph[other].add(node)  # links work in both directions
    return graph


def graph_search(query, corpus, graph, k, ef, start=0):
    def score(node):
        return float(corpus[node] @ query)

    seen = {start}
    frontier = [(-score(start), start)]  # best unexplored candidate first
    best = [(score(start), start)]  # the ef best so far, worst first
    while frontier:
        negative, node = heapq.heappop(frontier)
        if len(best) == ef and -negative < best[0][0]:
            break  # the best thing left to explore cannot improve the list
        for other in graph[node] - seen:
            seen.add(other)
            s = score(other)
            if len(best) < ef or s > best[0][0]:
                heapq.heappush(frontier, (-s, other))
                heapq.heappush(best, (s, other))
                if len(best) > ef:
                    heapq.heappop(best)
    return [node for _, node in sorted(best, reverse=True)[:k]], len(seen)


graph = build_graph(corpus)
queries = unit(centers[rng.integers(100, size=200)] + rng.normal(scale=0.7, size=(200, 64)))
print(f"{'ef':>4} {'recall@10':>10} {'compared':>9}")
for ef in (10, 20, 50, 100, 200):
    recalls, work = [], []
    for q in queries:
        found, compared = graph_search(q, corpus, graph, k=10, ef=ef)
        recalls.append(len(set(found) & set(exact_search(q, corpus, 10).tolist())) / 10)
        work.append(compared)
    print(f"{ef:>4} {np.mean(recalls):>10.3f} {np.mean(work) / len(corpus):>9.1%}")
```

```text
  ef  recall@10  compared
  10      0.752      4.5%
  20      0.910      6.7%
  50      0.980     11.6%
 100      0.990     20.7%
 200      1.000     36.9%
```

`ef` is the same kind of dial as `n_probe`: a larger list explores more and misses less.

The random `shortcuts` matter. With only near neighbours, clusters become islands and the walk can never leave the one it started in. Real indexes
use something better. **HNSW (hierarchical navigable small world)** stacks several graphs: the bottom layer holds every vector, and each layer above holds a
random, exponentially smaller subset. Search starts at the sparse top, crosses the space in a few long hops, and drops down a layer whenever it can get no closer. Motorways,
then main roads, then streets. That is why its search time grows roughly with the *logarithm* of the corpus size.

HNSW has three dials:

| Parameter | When | Meaning | Raising it |
|---|---|---|---|
| `M` | build | links per vector | better recall, more memory, slower build |
| `ef_construction` | build | list size while inserting | better graph, slower build |
| `ef_search` | query | list size while searching | better recall, slower query |

## Real numbers

Measured with the FAISS library on one CPU thread: 100,000 synthetic clustered vectors of 384 dimensions, 500 queries, top 10. HNSW used `M=16` and
`ef_construction=64`. IVF used 316 lists.

| Index | Build | Setting | recall@10 | Time per query |
|---|---:|---|---:|---:|
| Flat (exact) | none | | 1.000 | 9.4 ms |
| HNSW | 25 s | `ef=10` | 0.818 | 0.06 ms |
| | | `ef=20` | 0.962 | 0.08 ms |
| | | `ef=40` | 0.995 | 0.12 ms |
| | | `ef=80` | 1.000 | 0.23 ms |
| IVF | 8 s | `nprobe=1` | 0.984 | 0.06 ms |
| | | `nprobe=16` | 0.994 | 0.50 ms |
| | | `nprobe=64` | 0.998 | 1.67 ms |

Read it carefully:

- HNSW at `ef=40` is about 75 times faster than exact search and misses one neighbour in 200.
- The last few percent are the expensive ones, for both.
- IVF looks great at `nprobe=1` because this data really is clustered. Do not expect that from real embeddings. Benchmark on *your* vectors.
- Exact search took 9.4 ms for 100,000 vectors. If you serve ten queries a second, you can stop reading and use that.

## Memory

Vectors are usually held in RAM, and RAM is often the largest cost. For raw 32-bit floats:

$$
\text{bytes} = n \times d \times 4
$$

One million 1,536-dimension vectors take 6.1 GB. HNSW links add to that: with `M=16`, the bottom layer allows up to 32 links of 4 bytes, so about 128 bytes per vector, or
0.13 GB per million. The vectors dominate, not the graph.

**Quantization** stores each number in fewer bits:

| Representation | Bytes per 1,536-d vector | Saving |
|---|---:|---:|
| `float32` | 6,144 | |
| `float16` | 3,072 | 2x |
| `int8` | 1,536 | 4x |
| 1 bit per dimension | 192 | 32x |

The usual recipe is **search coarse, then rescore**. Search the small vectors for, say, the top 100, then compute exact similarities for only those
100 with the full vectors kept on disk. You recover most of the lost accuracy for a small fraction of the memory.

## Filtering: the feature that breaks indexes

Real queries carry conditions: this customer, this language, published after March. There are three ways to combine them with vector search.

**Post-filtering** searches first and removes rows that fail. It is simple and quietly wrong. Watch what happens when 1% of the corpus passes the filter:

```python
from aiprep import VectorStore

store = VectorStore()
texts = [f"invoice {n} payment received" for n in range(300)]
store.add(texts, [{"tenant": "acme" if n % 100 == 0 else "other"} for n in range(300)])


def is_acme(metadata):
    return metadata["tenant"] == "acme"


after = [h for h in store.search("payment received", k=10) if is_acme(h.metadata)]
before = store.search("payment received", k=10, where=is_acme)
print("filter after search: ", len(after), "results")
print("filter before search:", len(before), "results")
```

```text
filter after search:  0 results
filter before search: 3 results
```

The customer has three matching documents. Post-filtering found none of them, because the ten best matches overall all belong to other tenants.

**Pre-filtering** finds permitted rows first and ranks only those. It is always correct, and fast when few rows survive. That is what `aiprep.VectorStore` does.

**Filtering during the search** is what serious vector databases do: walk the graph, but count only permitted rows, and keep going until enough are found. In
pgvector (the Postgres extension) this is called an *iterative scan*. According to its documentation, version 1.0 turned it on by default for HNSW. Before that, a selective filter could
return fewer rows than you asked for. Whatever you use, test it with your most selective filter and count the rows.

If the filter enforces *permissions*, it is a security control. Apply it inside the search on the server, from the signed-in identity. Never fetch everything and rely on a
prompt to hide what the user may not see. If tenants are fully separate, separate collections or partitions are safer still.

## Choosing a database

The field changes constantly, but the categories are stable:

| Kind | Examples | Choose it when |
|---|---|---|
| Array in memory | numpy, `aiprep.VectorStore` | under about 100,000 chunks, one process, rebuilt from source |
| Library | FAISS, hnswlib | you want speed and will handle storage, updates and serving yourself |
| Extension to your database | pgvector for Postgres | you already run Postgres, and want joins, transactions and backups |
| Embedded or local | Chroma, LanceDB | prototypes, desktop apps, single-node services |
| Dedicated server | Qdrant, Weaviate, Milvus, Pinecone | very large, high query rate, heavy filtering |
| Search engine | Elasticsearch, OpenSearch | you need mature keyword search beside vectors |

A sound default is **the database you already operate**. Keeping vectors next to the rows they describe removes a whole class of bugs in which two stores disagree about what
exists. Here is a complete setup in Postgres with pgvector (a fragment: it needs a server):

```sql
CREATE EXTENSION vector;

CREATE TABLE chunks (
  id         text PRIMARY KEY,
  tenant_id  bigint NOT NULL,
  body       text NOT NULL,
  embedding  vector(1536) NOT NULL
);

-- Load the data first, then build.
CREATE INDEX ON chunks USING hnsw (embedding vector_cosine_ops)
  WITH (m = 16, ef_construction = 64);

SET hnsw.ef_search = 100;

SELECT id, body, 1 - (embedding <=> $1) AS similarity   -- <=> is cosine distance
FROM chunks
WHERE tenant_id = $2
ORDER BY embedding <=> $1
LIMIT 10;
```

Two traps. The operator in the query must match the one in the index (`vector_cosine_ops` goes with `<=>`), or Postgres silently scans the whole table: check with `EXPLAIN`. And
the `vector` type can only be indexed up to 2,000 dimensions, so 3,072-dimension embeddings need shortening or the half-precision `halfvec` type, which goes up to 4,000.

## What goes wrong

- **Index before you need one.** You take on tuning, rebuilds and missed results to save milliseconds nobody notices.
- **Never measuring recall.** The index returns *something* plausible for every query, so misses are invisible. Keep 200 real queries, compute exact answers once, and compare after every change.
- **Deletes that are not deletes.** Many HNSW implementations only mark rows as deleted. After heavy churn, recall and speed sag until you rebuild or compact. Ask, too, when deleted text actually leaves the disk, because privacy law may care.
- **Mixed metrics.** Vectors that were not normalized, searched with a dot product, favour long vectors over similar ones.
- **Blaming the index.** Bad results usually come from embeddings or chunking. Run the same query with exact search. If the results are still bad, the index is innocent.

## Check yourself

1. You have 40,000 chunks, 1,024 dimensions, and five queries per second. Which index do you pick? Estimate the memory.
2. IVF returns poor results for a few specific queries and good ones for the rest. What do those queries probably have in common, and what is the cheapest fix?
3. Your index recall is 0.99, yet users say search is bad. Is there a contradiction?
4. Why does removing the random shortcuts from `build_graph` hurt recall more than halving the number of near links?

<details>
<summary>Answers</summary>

1. None: exact search. 40,000 × 1,024 × 4 bytes is 164 MB, and a query takes a few milliseconds. You keep perfect recall and instant updates.
2. They lie near borders between clusters, so their neighbours are spread over lists that were not probed. Raise `n_probe`. No rebuild is needed.
3. No. Index recall says the index agrees with exact search over your vectors. If the embeddings or chunks are poor, it faithfully returns poor results. Measure retrieval recall against questions with known answers.
4. Fewer near links make the walk less efficient, but it can still reach everything. Without shortcuts, the graph breaks into disconnected clusters, and a search that starts in the wrong one can never reach the right one. Try it: with `links=4` the table hardly changes, while with `shortcuts=0` recall is 0.035 for *every* `ef`.

</details>

**Next:** build it yourself in [Lab 01: a vector store from scratch](../labs/lab01_vector_store/README.md), then continue with
[Lesson 03: Chunking and ingestion](03-chunking-and-ingestion.md)

## Further reading

- [Efficient and robust approximate nearest neighbor search using HNSW graphs](https://arxiv.org/abs/1603.09320) (Malkov and Yashunin, 2016).
- [Billion-scale similarity search with GPUs](https://arxiv.org/abs/1702.08734) (Johnson, Douze and Jégou, 2017): the FAISS paper, with IVF and compressed vectors.
- [pgvector documentation](https://github.com/pgvector/pgvector): short, practical, and good on filtering.
- [ANN-Benchmarks](https://ann-benchmarks.com/): recall against speed for dozens of indexes.
