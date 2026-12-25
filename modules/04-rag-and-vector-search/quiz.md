# Module 04 quiz

Answer before you unfold. For most questions the reasoning matters more than the verdict. Eight or more right, and you are ready for [module 05](../05-memory-and-state/README.md).

**1.** With MiniLM, "Refunds are available after 30 days" and "Refunds are not available after 30 days" have a similarity of 0.95. What does this tell you about using embeddings to detect contradictions between documents?

<details><summary>Answer</summary>

That they are the wrong tool. Embeddings mostly encode topic, and both sentences share one. High similarity can find *candidates* that discuss the same thing. A model then has to read both to decide whether they conflict. (Lesson 01)

</details>

**2.** You have 2 million chunks with 1,024-dimension `float32` embeddings. How much memory do the vectors need, and what are two ways to reduce it?

<details><summary>Answer</summary>

2,000,000 × 1,024 × 4 bytes = 8.2 GB, plus the index. Quantize to `int8` (2 GB) or to bits, and rescore the best candidates with full vectors. Or use fewer dimensions with a model trained for shortening, normalizing again afterwards. (Lessons 01, 02)

</details>

**3.** A search over all tenants returns the top 10, and code then removes rows of other tenants. Name a quality problem and a security problem.

<details><summary>Answer</summary>

Quality: a small tenant may get zero results though it has good matches, since others took all 10 places. Security: other tenants' text has already left the store, and one forgotten filter, log line or error message exposes it. Filter inside the search. (Lesson 02)

</details>

**4.** In HNSW and IVF, which setting do you change at query time to trade speed for recall, and how do you find out what recall you have?

<details><summary>Answer</summary>

`ef_search` for HNSW and `n_probe` for IVF. Take a sample of real queries, compute the true top `k` by exact search, and measure the share that the index returns. (Lesson 02)

</details>

**5.** A chunk reads "It must be enabled by an owner first." It is never retrieved for "how do I turn on single sign-on". What went wrong at ingestion, and what is the cheapest repair?

<details><summary>Answer</summary>

The chunk was separated from the heading or sentence that says what "it" is. Put the heading path ("Team plan > Single sign-on") in front of the text before embedding, and keep the original text for quoting. (Lesson 03)

</details>

**6.** You re-ingest a page that shrank from six chunks to four, using ids `page#0` to `page#3` and upsert. What is wrong with the index now?

<details><summary>Answer</summary>

`page#4` and `page#5` from the old version are still there and searchable. Delete all chunks of a source before inserting its new ones, ideally in one transaction. (Lesson 03)

</details>

**7.** Passage A is first in keyword search and missing from vector search. Passage B is fourth in both. Which does RRF with `c = 60` put on top, and what principle does that show?

<details><summary>Answer</summary>

A gets 1/61 = 0.0164. B gets 2/64 = 0.0313, so B wins. RRF rewards agreement between methods over one method's enthusiasm. (Lesson 04)

</details>

**8.** In lab 02, adding BM25 lifted `exact` questions from 0.40 to 0.90 at rank 1 and lowered `paraphrase` from 0.85 to 0.45. Give two ways to keep the gain without the loss.

<details><summary>Answer</summary>

Any two of: rerank the fused candidates (which restored paraphrases to 0.80), give the keyword ranking a lower weight, ignore keyword hits that match only common words, or route queries that contain a code to keyword search and the rest to vectors. (Lesson 04)

</details>

**9.** Your code verifies that every quote appears word for word in the cited source. Describe an answer that passes and is still wrong.

<details><summary>Answer</summary>

"Refunds take 30 days to arrive", quoting "within 30 days of your first payment". The quote is real, but does not support the claim. Another: the quote is real and the document is outdated. The first needs a judge that compares claim and quote, the second needs version control in the index. (Lesson 05)

</details>

**10.** Faithfulness is 0.97 and correctness is 0.70. Where do you look first?

<details><summary>Answer</summary>

Not at the generation prompt, because the model is sticking to its sources. The sources are the problem: the wrong passages were retrieved, or the right ones are missing or outdated. Check recall@k on the failed questions, then the documents. (Lesson 06)

</details>

**11.** A teammate reports that a new reranker raised MRR by 0.04 on 25 questions: four improved, three got worse. Do you ship it?

<details><summary>Answer</summary>

Not on this evidence. Four against three is what chance produces. A paired bootstrap interval would almost certainly include zero. Collect more questions, look at the results by kind, and weigh the added delay and cost. (Lesson 06)

</details>

**12.** Which of these need an agent rather than a fixed pipeline: (a) "What does LK-4012 mean?", (b) "Refund rules for Starter and for Team?", (c) "Who can delete the account, and can that person also see my files?"

<details><summary>Answer</summary>

(a) needs one lookup, so a pipeline or even a table. (b) needs two independent facts: split the question and search in parallel. (c) is a chain: first learn that it is the owner, then look up what an owner can see. That second search depends on the first result, so an agent, or a workflow with a second round, fits. (Lesson 07)

</details>
