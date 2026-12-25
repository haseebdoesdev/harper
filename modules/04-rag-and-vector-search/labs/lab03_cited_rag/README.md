# Lab 03: answers with citations that are checked

Most RAG demos paste some passages into a prompt and hope. You will build one that a support team could
put in front of customers: it answers only from the documents, shows where each sentence came from,
*verifies* those references in code, and says "I could not find that" when it should. Then you will
hand the same index to an agent and see what changes.

**Time:** 3 to 4 hours. **Before you start:** lessons [03](../../lessons/03-chunking-and-ingestion.md),
[05](../../lessons/05-grounded-generation-and-citations.md) and [07](../../lessons/07-agentic-rag.md).

```bash
uv run pytest modules/04-rag-and-vector-search/labs/lab03_cited_rag
```

```mermaid
flowchart LR
  D["Markdown docs"] --> C[chunk_markdown] --> I[(DocIndex)]
  Q[question] --> I
  I -->|no chunks| N["no answer"]
  I -->|chunks| M[model drafts claims + quotes]
  M --> V{check_claim}
  V -->|all pass| R[render]
  V -->|problems, once| M
  V -->|still failing| X[drop claim] --> R
```

## Step 1: chunk Markdown by structure

Write `pack_paragraphs`, then `chunk_markdown`.

A chunk that says "The backup disk is full. Remove old exports" is useless if nobody knows it belongs to
error LK-4012. So track the *path* of headings above each piece. When you meet a level-2 heading, drop every
earlier heading of level 2 or deeper from the path, then add the new one.

Traps the tests check: text before the first heading, a heading with no text, and `# comment` lines inside
a fenced code block.

**It works when** `-k "packing or chunk or code"` passes.

## Step 2: index the heading, store the text

Embed `heading + "\n" + text`, but keep `chunk.text` as the document's exact words. Searching needs the
context. Checking quotes in step 4 needs the original.

`min_score` drops hopeless matches. Print some scores before you trust it: with `HashEmbedder`, the
unanswerable "Do you support Windows 7?" scores 0.203 on its best chunk, while the answerable "How do refunds work?"
gets 0.147. A threshold removes junk. It does not decide whether a question can be answered.

**It works when** `-k "heading_is or low_scores"` passes.

## Step 3: build the context safely

Number the sources from 1 and wrap each in a tag. Escape the text with `html.escape`. Without that, a document containing
`</source></sources>` ends its own quotation and whatever follows looks like your instructions. Escaping
stops that trick; it does not stop a document that simply *asks* the model to misbehave.
[Module 11](../../../11-safety-and-security/README.md) covers the rest.

**It works when** `-k "context or break_out"` passes.

## Step 4: check every citation

`Claim` asks the model for a sentence plus exact quotes. That turns "is this grounded?" from a matter of
opinion into a substring test.

`_plain` removes differences that do not matter: line wraps, case, curly quotes, `&gt;` for `>`. `check_claim` then
rejects missing sources, quotes that are absent and quotes too short to prove anything. Two
Python traps: `chunks[0 - 1]` is a valid index, and `"" in text` is always true.

The message you return goes back to the model in step 5, so make it specific.

**It works when** `-k "differences or bad_citations or spoils"` passes.

## Step 5: put it together

`CitedRAG.ask`:

1. Retrieve. If nothing comes back, return `NO_ANSWER` without calling the model.
2. Get a `Draft` with `llm.parse`.
3. If any claim fails, send the draft and the problems back **once**.
4. Keep only claims that pass. `render` them, or `NO_ANSWER` if none survived.

Why once? Each retry costs a full call, and a model that misquotes twice rarely has the evidence. Dropping an
unsupported sentence is better than showing it.

**It works when** `-k "markers or draft or check_is or still_fail or no_answer"` passes. Then run
`uv run python starter.py`. With no key, the scripted model misquotes the refund policy on purpose, and the repair
step fixes it.

## Step 6: let an agent drive

"My laptop died. What do I need, and what if I lost the recovery key?" needs two passages from two
documents. One search with the whole sentence dilutes both topics.

Write a `search_docs` tool and give it to `aiprep.Agent`. The docstring is the tool's interface: tell the
model what to type and what to do when results are poor. Record every chunk returned in `seen`. Afterwards, extract
ids like `[billing.md#1]` from the answer and raise `LLMError` if one was never retrieved.

**It works when** all tests pass.

This check is weaker than step 4. It proves that the passage exists, not that it supports the sentence.
Which would you use for a legal assistant? For an internal wiki?

## Stretch goals

1. **Catch true quotes with false claims.** "Refunds take 30 days" can cite the real quote "within 30 days".
   Add an LLM judge that sees only the claim and its quote. [Lesson 06](../../lessons/06-rag-evaluation.md) shows how.
2. **Follow-up questions.** After "How do refunds work?", the user asks "and after that?". Rewrite the question
   using the conversation before searching.
3. **Hybrid search.** Put your BM25 from lab 02 behind `DocIndex.search` and test error codes.
4. **Keep code blocks whole.** `pack_paragraphs` can split a fenced block that contains a blank line. Fix it,
   test first.
5. **Your documents.** Point `load_docs` at a real folder. Write 20 questions, 5 of them unanswerable, and count
   right answers, wrong answers and correct refusals.
