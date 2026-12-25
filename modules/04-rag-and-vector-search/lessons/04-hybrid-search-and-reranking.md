# Lesson 04: Hybrid search and reranking

## The problem: every search method is blind somewhere

A user of our fictional backup product types "app shows LK-4210". There is a help passage that begins "Error LK-4210 means". Among 48 passages, a real embedding model
(MiniLM) puts it in place **16**. Above it are LK-5002, LK-5004, LK-4041 and other codes that look, to the model, just like it.

Another user asks "how do I get my money back". The embedding model finds the refund passage at once. Keyword search does not return it at all, because the two share no useful word.

Neither method is broken. They are blind in different places. This lesson builds the second method, combines the two, and adds a careful reader at the end:

```mermaid
flowchart LR
  Q[query] --> K[keyword search: top 20]
  Q --> V[vector search: top 20]
  K --> F[fuse rankings]
  V --> F
  F -->|top 10| R[reranker reads query + passage]
  R -->|top 3| M[model]
```

## Keyword search, properly: BM25

Counting shared words is a start, but three refinements turn it into the method that has carried search engines for decades: **BM25**.

**1. Rare words matter more.** In "app shows LK-4210", the code settles everything. Each word gets a weight called **inverse document frequency (IDF)**. With `N` passages, `n` of which
contain the word:

$$
\text{idf}(w) = \ln\left(1 + \frac{N - n + 0.5}{n + 0.5}\right)
$$

From the lab corpus with $N = 48$: `lk-4210` appears once and gets 3.49, `app` appears twice and gets 2.98, `backup` gets 1.75.

**2. Repetition saturates.** A passage that says "backup" ten times is not ten times as relevant as one that says it once. With `f` occurrences, the contribution is $f(k_1+1)/(f+k_1)$. For
$k_1 = 1.5$: one occurrence gives 1.0, two give 1.43, ten give 2.17, and no number of repetitions can exceed 2.5.

**3. Long passages are discounted.** They contain more words, so they match more by accident. The parameter `b` sets how strongly length counts, from 0 (ignored) to 1 (fully).

Together:

$$
\text{score}(q, d) = \sum_{w \in q} \text{idf}(w) \cdot \frac{f_w (k_1 + 1)}{f_w + k_1 \left(1 - b + b \cdot \frac{|d|}{\text{avgdl}}\right)}
$$

Let us calculate one. Two passages: "red red blue" and "green", so the average length is 2. Query: "red". One of two passages has it, so idf is $\ln(1 + 1.5/1.5) = 0.693$. It
occurs twice in a passage of length 3. The length factor is $1 - 0.75 + 0.75 \cdot 3/2 = 1.375$. The score is $0.693 \cdot (2 \cdot 2.5) / (2 + 1.5 \cdot 1.375) = 0.853$.

```python
import math


def bm25_term(f, length, average, n, N, k1=1.5, b=0.75):
    idf = math.log(1 + (N - n + 0.5) / (n + 0.5))
    return idf * f * (k1 + 1) / (f + k1 * (1 - b + b * length / average))


print(round(bm25_term(f=2, length=3, average=2, n=1, N=2), 3))
print([round(bm25_term(f, 10, 10, 1, 48), 2) for f in (1, 2, 10, 100)])
```

```text
0.853
[3.49, 4.98, 7.58, 8.59]
```

The second line shows saturation: going from 10 to 100 occurrences adds almost nothing. Defaults differ slightly between engines. Lucene, which powers Elasticsearch, uses `k1=1.2` and `b=0.75`.
Tuning them rarely pays. Tokenizing carefully does.

### Tokenization decides what can match

BM25 matches tokens *exactly*. `encrypted` and `encrypting` are as different as `cat` and `treaty`. **Stemming**, which cuts words to a root, helps with that, and also makes mistakes: a crude stemmer merges *universe* and *university*.

For technical text the splitting matters more:

```python
import re

query = "Error LK-4012 in larkspurd.log"
print(re.findall(r"\w+", query.lower()))
print(re.findall(r"\w+(?:[-._]\w+)*", query.lower()))
```

```text
['error', 'lk', '4012', 'in', 'larkspurd', 'log']
['error', 'lk-4012', 'in', 'larkspurd.log']
```

The first splits the code, so `lk` matches every error passage. The second keeps identifiers whole. **Stop words** such as "how", "is" and "my" are also commonly dropped. Without that, "does it save pictures from my iPhone" finds
the right passage in the lab only through words like "does", "it" and "from". That is luck, not search.

## Combining two rankings

BM25 says 6.83 and the cosine says 0.41. You cannot add those: one is unbounded and changes with the corpus, the other is not. You could rescale both to the range 0 to 1, but then one
extreme score squeezes all the others together.

**Reciprocal rank fusion (RRF)** ignores the scores and uses positions. Each list gives a passage $1/(c + \text{rank})$, and you add up what each passage collected. The constant `c` is 60 by convention, and it is the default in Elasticsearch.

```python
def rrf(rankings, c=60):
    scores = {}
    for ranking in rankings:
        for rank, passage in enumerate(ranking, start=1):
            scores[passage] = scores.get(passage, 0) + 1 / (c + rank)
    return sorted(scores.items(), key=lambda item: -item[1])


keyword = ["e5003", "sso", "external-drives", "cancel"]
vector = ["e5002", "e5003", "e5004", "e4201"]
for passage, score in rrf([keyword, vector])[:3]:
    print(f"{passage:<8} {score:.5f}")
```

```text
e5003    0.03252
e5002    0.01639
sso      0.01613
```

These are the real rankings for "LK-5003 after reinstalling". `e5003` was first in one list and second in the other, so it collects $1/61 + 1/62$ and wins clearly. A passage found by one method only, even in first place, gets about half of that. **RRF rewards agreement.**

The large constant flattens the difference between ranks 1 and 2, so no single list dominates. With `c = 0`, rank 1 would be worth twice rank 2, and one confident mistake would win.

Always fetch more than you need from each side, say 20, before fusing down to 3. A passage ranked sixth by both should beat one ranked third by only one of them. If you fetch only three, you never see it.

## What the numbers say

This is lab 02's corpus: 48 passages, 27 questions, and MiniLM as the embedder. `exact` questions hinge on an identifier, `variant` questions use other forms of the right words, and `paraphrase` questions share no
useful words. The numbers are the share of questions whose right passage came *first*, and MRR (mean reciprocal rank, explained in lesson 06), where higher is better.

| Search | exact | variant | paraphrase | all | MRR |
|---|---:|---:|---:|---:|---:|
| BM25 | 0.90 | 0.29 | 0.20 | 0.48 | 0.52 |
| Vectors (MiniLM) | 0.40 | 0.86 | 0.85 | 0.69 | 0.82 |
| Hybrid (RRF) | 0.90 | 0.86 | **0.45** | 0.72 | 0.85 |
| Hybrid + reranker | 1.00 | 0.86 | 0.80 | 0.89 | 0.93 |

Look at the third row. Hybrid search rescued the error codes, 0.40 to 0.90. It also *damaged* paraphrases, 0.85 to 0.45. You can watch it happen with "how do I get my money back":

- Vectors: `refund`, `restore-file`, `e5031`, ...
- BM25: `restore-file`, `e4013`, `phones`. They contain "get" or "back", as in "get a single file back" and "plug it back in".
- Fused: `restore-file`, `e4013`, `refund`. The correct answer dropped to third.

When one side is guessing, fusion gives its guesses equal votes. So "hybrid is better" is not a law. It depends on your mix of questions. What to do about it:

- **Look at top 3 or 10, not only top 1**, if a later step reorders or reads them all. At recall@3, hybrid scored 1.00 on every kind of question here, against 0.96 for vectors alone.
- **Weight the lists.** Give the vector ranking 0.7 and keywords 0.3, tuned on one set of questions and checked on another.
- **Drop hopeless keyword matches**, for example when only common words matched.
- **Add a reranker**, next.

## Reranking: read before you rank

An embedding model compresses a passage *before* any question exists. It has to guess what will matter. This is a **bi-encoder**: query and passage are encoded separately and compared by a dot product. That is why you can index in advance, and why
details get lost.

A **cross-encoder** reads the query and the passage *together*, word against word, and outputs one relevance score. It is far more accurate and cannot be prepared in advance: every query needs one model run per passage. The Sentence-BERT paper gives the scale:
finding the most similar pair among 10,000 sentences takes some 50 million runs, about 65 hours, with a cross-encoder, against seconds with a bi-encoder.

So you use both. Cheap search narrows millions to a few dozen. The expensive reader orders those.

In the table, the reranker (`ms-marco-MiniLM-L6-v2`, small and free) reads the 10 fused candidates and brings paraphrases back to 0.80 while keeping codes at 1.00. For "how do I get my money back" it moves `refund` from third to first.

You have three options:

| Reranker | Speed | Notes |
|---|---|---|
| Small local cross-encoder | tens of ms on a CPU for ten short passages | free; mostly English; trained on web search |
| Hosted rerank API | a network call | stronger, multilingual; priced per search |
| A general LLM | slowest | follows instructions such as "prefer newer documents"; no training needed |

An LLM is the easiest to try. Number the candidates, ask for the order, and validate the reply:

```python
from pydantic import BaseModel

from aiprep import FakeLLM


class Ranking(BaseModel):
    order: list[int]


candidates = {
    "restore-file": "To get a single file back, open the Restore tab ...",
    "e4013": "Error LK-4013 means the backup disk was disconnected ...",
    "refund": "Cancel within 30 days of your first payment and we return the full amount ...",
}
ids = list(candidates)
numbered = "\n".join(f"[{n}] {text}" for n, text in enumerate(candidates.values(), start=1))

llm = FakeLLM([Ranking(order=[3, 3, 9])])  # a sloppy but realistic reply
reply = llm.parse(
    f"Question: how do I get my money back\n\n{numbered}",
    Ranking,
    system="Order the passages by how directly they answer the question.",
)
chosen = [ids[n - 1] for n in reply.order if 1 <= n <= len(ids)]
print(list(dict.fromkeys(chosen + ids)))
```

```text
['refund', 'restore-file', 'e4013']
```

The reply repeated 3 and invented 9. The last two lines survive that, and also put anything omitted back at the end. A reranker should never be able to *lose* results.

### What a reranker cannot do

It cannot find what retrieval missed. If the right passage is 40th and you pass on 10, it is gone. This gives you a clear way to divide the work: **the first stage is judged on recall, the reranker on order.** Give it enough candidates.
Anthropic's experiments retrieved 150 and kept 20.

It is also not infallible. Given the four sentences from lesson 01, the same cross-encoder ranked "How do I get my old laptop back?" *above* "Refunds are returned to the card you used" for the money question. Test it on your data like everything else.

## Improving the query

Sometimes the query is the weak part. Three fixes, cheapest first:

- **Rewrite follow-ups.** "And how much for Team?" is unsearchable alone. Before retrieval, have a model turn the conversation into a standalone question: "How much does the Larkspur Team plan cost?" In a chat product this is not optional.
- **Expand.** Generate two or three phrasings, search with each, and fuse them with RRF, which takes any number of lists.
- **Route.** If the query contains something shaped like `LK-\d{4}`, look the code up directly. Boring rules are fast, free and right.

Each model call before retrieval adds delay to every question. Measure whether it earns it.

## An order of work

1. Build a test set of real questions (lesson 06). Without one you are decorating.
2. Start with either BM25 or vectors alone, and record the scores.
3. Read the failures and sort them: identifiers, vocabulary, missing content, bad chunks.
4. Add hybrid if failures are about exact terms. Add a reranker if the right passage is found but too low.
5. Keep each part only if it improved the score by more than chance.

## When not to use this

A small corpus with questions in natural language may need only vectors. A code or log search may need only BM25, or plain `grep`. And if step 3 shows that the answers are not in the documents, no ranking will help. Write the documentation.

## Check yourself

1. A passage is third in both of two lists. Another is first in one and absent from the other. With `c = 60`, which wins? Which wins with `c = 0`?
2. Recall@10 of your first stage is 0.70. A vendor promises that its reranker will bring answer quality to 0.90. What do you tell them?
3. Your product catalogue has part numbers such as `AX-100-B`. Name one tokenizer decision that could ruin BM25, and one that could help customers who type `ax100b`.
4. Why does hybrid search hurt paraphrases on this corpus, and why might it hurt less with 100,000 passages of normal length?

<details>
<summary>Answers</summary>

1. With 60: 2/63 = 0.0317 against 1/61 = 0.0164, so the one in both lists wins. With 0: 2/3 against 1/1, so the first-place one wins. The constant decides how much agreement is worth.
2. A reranker only reorders. In 30% of cases the right passage is not among the candidates, so 0.70 is the ceiling. Improve first-stage recall, or pass on more candidates.
3. Splitting on hyphens gives `ax`, `100`, `b`, which match unrelated parts. To help, also index a normalized form with punctuation removed, and normalize queries the same way.
4. The passages are so short that BM25 often has only incidental words such as "back" to match, and it returns those with full voting power. Longer passages give keyword search more real evidence. That is a guess, though. Measure it.

</details>

**Next:** build all of this in [Lab 02: hybrid search you can measure](../labs/lab02_hybrid_search/README.md), then continue with
[Lesson 05: Grounded generation and citations](05-grounded-generation-and-citations.md)

## Further reading

- [Reciprocal Rank Fusion outperforms Condorcet and individual Rank Learning Methods](https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf) (Cormack, Clarke and Büttcher, 2009): two pages, and the source of 60.
- [Elasticsearch: reciprocal rank fusion](https://www.elastic.co/docs/reference/elasticsearch/rest-apis/reciprocal-rank-fusion) and
  [Lucene's BM25Similarity](https://lucene.apache.org/core/10_0_0/core/org/apache/lucene/search/similarities/BM25Similarity.html): how production engines do it.
- [Sentence-BERT](https://arxiv.org/abs/1908.10084): bi-encoders and cross-encoders compared.
- [ColBERT](https://arxiv.org/abs/2004.12832) (Khattab and Zaharia, 2020): a middle way that keeps one vector per token.
