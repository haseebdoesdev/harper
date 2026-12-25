# Module 04: RAG and vector search

A language model knows what was in its training data. It does not know your documents, and it will often fill the gap with something plausible. **Retrieval-augmented generation (RAG)** closes that gap: find the relevant text, put it in the prompt, and
make the model answer from it, with sources.

A demo takes twenty lines. A system people can rely on takes the rest of this module: chunks that make sense, search that finds both meanings and part numbers, answers whose citations are checked by code, and measurements that tell you which change helped.

## What you will be able to do

- Explain what an embedding captures, and predict where it will fail
- Build a vector store with updates, filters and persistence, and an approximate index whose recall you have measured
- Turn messy documents into chunks that make sense alone, and keep the index in step with its sources
- Combine keyword and vector search, add a reranker, and show with numbers whether each part earns its place
- Produce answers with verified citations, and have the system decline when the documents do not say
- Find out whether a wrong answer is the fault of ingestion, retrieval or generation
- Decide when to hand retrieval to an agent, and what that costs

## Before you start

You need [module 01](../01-llm-fundamentals/README.md) (tokens, context windows), [module 02](../02-prompt-and-context-engineering/README.md) (structured outputs) and [module 03](../03-tools-and-agent-loop/README.md) (tools and the agent loop). The labs use numpy.
If matrix multiplication is hazy, know this much: `vectors @ query` computes the dot product of every row with `query`.

**Time:** about 18 to 22 hours. Lessons take 5 to 6, labs 8 to 10, and the rest goes to stretch goals and the quiz.

## Lessons

| # | Lesson | Question it answers |
|---|---|---|
| 01 | [Embeddings](lessons/01-embeddings.md) | How can a computer tell that "money back" means "refund"? |
| 02 | [Vector search and indexes](lessons/02-vector-search-and-indexes.md) | How do you search millions of vectors without looking at them all? |
| 03 | [Chunking and ingestion](lessons/03-chunking-and-ingestion.md) | What exactly should go into the index, and how does it stay true? |
| 04 | [Hybrid search and reranking](lessons/04-hybrid-search-and-reranking.md) | Why does vector search miss error codes, and what fixes it? |
| 05 | [Grounded generation and citations](lessons/05-grounded-generation-and-citations.md) | How do you know that the answer came from the sources? |
| 06 | [Evaluating RAG](lessons/06-rag-evaluation.md) | Did that change help, and which part is broken? |
| 07 | [Agentic RAG](lessons/07-agentic-rag.md) | What if one search is not enough? |

## Labs

| Lab | You build | After lesson | Time |
|---|---|---|---|
| [01: vector store](labs/lab01_vector_store/README.md) | Exact search with upsert, filters and persistence, then an IVF index and its recall curve | 02 | 2 to 3 h |
| [02: hybrid search](labs/lab02_hybrid_search/README.md) | BM25, rank fusion, an LLM reranker, and a benchmark that compares them | 04 | 3 h |
| [03: cited RAG](labs/lab03_cited_rag/README.md) | A question answering system that checks its own quotes, then an agent on the same index | 07 | 3 to 4 h |

Finish with the [quiz](quiz.md).

## About the numbers

Everything in the labs runs offline with `HashEmbedder`, which compares spelling, not meaning. Where a lesson shows what a *real* model does, the figures were measured for this module in December 2026 with two small open models,
`all-MiniLM-L6-v2` (embeddings) and `ms-marco-MiniLM-L6-v2` (reranking), on the lab corpus. That corpus is tiny and fictional. The patterns carry over to other data. The exact figures do not, which is why lesson 06 matters most.

**Next module:** [05: memory and state](../05-memory-and-state/README.md)
