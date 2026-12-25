# Lesson 03: Chunking and ingestion

## The problem: what exactly goes into the index?

Retrieval returns whatever you put in, so the unit you index is the unit your model will read. A **chunk** is that unit. **Ingestion** is everything
that turns source files into indexed chunks, and keeps them in step when the files change.

It is the least glamorous part of RAG and the one where most quality is won or lost. No embedding model, index or prompt can recover a table that the PDF
parser scrambled, or a sentence that was separated from the heading that gave it meaning.

## Why split at all?

Three pressures:

1. **Dilution.** One vector must represent the whole text. In lesson 01, burying a refund passage among four others cut its similarity from 0.43 to 0.26.
2. **Limits.** Embedding models have a maximum input and may cut silently.
3. **Attention and cost.** Every retrieved token is paid for on every call, and models use long contexts unevenly. The study "Lost in the Middle" found
   that models did best with relevant information at the start or end of the input, and worse with it in the middle.

The opposite pressure is **context**. Cut too small and a chunk says "This does not apply to the Team plan", with nobody able to tell what "this" is.

So the goal is not a magic size. It is this: **a chunk should make sense to someone who has read nothing else, and be about one thing.**

## Measuring the trade-off

Take the 48 help passages from lab 02 and pretend their boundaries were lost: one stream of 1,018 words. Cut it into fixed windows, embed them with MiniLM, and for each of the 27
test questions, fetch as many chunks as fit in a budget of 250 words. How much of the passage that holds the answer comes back?

| Chunk size (words) | Overlap | Chunks fetched | Share of the answer retrieved |
|---:|---:|---:|---:|
| 15 | 0 | 16 | 0.82 |
| 30 | 0 | 8 | 0.90 |
| 30 | 8 | 8 | **0.96** |
| 60 | 0 | 4 | 0.83 |
| 60 | 15 | 4 | 0.86 |
| 125 | 0 | 2 | 0.79 |
| 250 | 0 | 1 | 0.58 |

The best size is close to the length of a passage in this corpus (about 21 words on average), which is no coincidence. Tiny chunks split
answers in pieces. Huge ones spend the whole budget on one guess. Overlap helped at 30 and 60 words, and did nothing at 125 (0.78 with 30 words of overlap).

Do not take away "30 words". These passages are unusually short, and in normal prose good sizes tend to be a few hundred tokens. Take away the *method*: fix the context budget, vary
the size, and measure. Comparing "top 5" at different sizes without fixing the budget is unfair, because larger chunks get to show the model more text.

## Strategy 1: fixed windows

Slide a window of `size` words along the text, stepping by `size - overlap`:

```python
def fixed_windows(text, size, overlap=0):
    words = text.split()
    if len(words) <= size:
        return [" ".join(words)]
    step = size - overlap
    return [" ".join(words[i : i + size]) for i in range(0, len(words) - overlap, step)]


policy = (
    "Refunds are paid to the original card. They take five working days. "
    "Refunds are not available for gift cards. Contact support for help."
)
for chunk in fixed_windows(policy, size=10, overlap=3):
    print("-", chunk)
```

```text
- Refunds are paid to the original card. They take five
- They take five working days. Refunds are not available for
- not available for gift cards. Contact support for help.
```

**Overlap** repeats the end of one chunk at the start of the next, so that a sentence cut at a border survives whole in one of them. The cost is more storage and near-duplicate
results, which can crowd out other passages.

Look at the second chunk above. It contains "Refunds are not available for", without what for. Fixed windows are blind to meaning. Their virtue is that they work on anything, including
transcripts and logs that have no structure.

## Strategy 2: recursive splitting

Better: split at the largest natural boundary that keeps pieces under the limit. Try paragraphs. If a paragraph is still too long, try its sentences. If
a sentence is too long, fall back to words. Then merge small neighbours so you are not left with crumbs.

```python
import re

BOUNDARIES = [r"\n\s*\n", r"(?<=[.!?])\s+", r"\s+"]  # paragraphs, sentences, words
JOINERS = ["\n\n", " ", " "]


def split_recursive(text, max_words, level=0):
    text = text.strip()
    if len(text.split()) <= max_words or level == len(BOUNDARIES):
        return [text] if text else []
    chunks, current = [], ""
    for part in re.split(BOUNDARIES[level], text):
        joined = f"{current}{JOINERS[level]}{part}" if current else part
        if len(joined.split()) <= max_words:
            current = joined
            continue
        if current:
            chunks.append(current)
        # The part may be too long by itself: try the next, finer boundary.
        *finished, current = split_recursive(part, max_words, level + 1) or [""]
        chunks += finished
    return chunks + ([current] if current else [])


for chunk in split_recursive(policy, max_words=14):
    print("-", chunk)
```

```text
- Refunds are paid to the original card. They take five working days.
- Refunds are not available for gift cards. Contact support for help.
```

Every chunk is now made of whole sentences. This is the sensible default for prose without headings, and it is what most frameworks call a "recursive" text splitter.

## Strategy 3: follow the document's structure

Authors already divided the document into topics and labelled them. Use that. In Markdown and HTML, split at headings. In code, split at functions and classes. In a FAQ, keep each question with its answer.
In a contract, split at clauses. In a chat log, split at conversations.

Then keep the labels, because the text beneath a heading usually assumes you read it. This is a real chunk from lab 03:

> The backup disk is full. Remove old exports or move the cache folder to a larger drive, then press Retry.

Which error is this? Only the heading knows: *Troubleshooting > Error LK-4012*. Here is where that chunk ranks among 12 for the query "what does error LK-4012 mean", with
and without the heading path placed in front before embedding:

| Embedder | Text only | Heading path + text |
|---|---|---|
| MiniLM | rank 2, score 0.23 | rank 1, score 0.54 |
| `HashEmbedder` | rank 9 | rank 1 |

One line of code, more improvement than most model upgrades. Keep two versions of each chunk: `text` exactly as written, for quoting and display, and the text you embed, which has the
heading path in front.

## Strategy 4: write the context in

What if there are no useful headings? A quarterly report says "Revenue grew 3% over the previous quarter". Whose revenue? Which quarter?

**Contextual retrieval**, described by Anthropic, asks a cheap model to write a short note situating each chunk in its document. The note is placed in front of the
chunk before both embedding and keyword indexing. In code, it is one call per chunk:

```python
from aiprep import FakeLLM

PROMPT = """<document>
{document}
</document>

Here is a chunk from that document:
<chunk>
{chunk}
</chunk>

In one or two sentences, say what this chunk is about and where it belongs in the document,
to help a search engine find it. Reply with only that context."""


def situate(llm, document, chunk):
    context = llm.complete(PROMPT.format(document=document, chunk=chunk)).text
    return f"{context}\n\n{chunk}"


llm = FakeLLM(["From ACME's Q2 2026 report, section on revenue. The previous quarter is Q1 2026."])
print(situate(llm, "ACME Q2 2026 report ...", "Revenue grew 3% over the previous quarter."))
```

```text
From ACME's Q2 2026 report, section on revenue. The previous quarter is Q1 2026.

Revenue grew 3% over the previous quarter.
```

They reported that the share of cases where the right chunk was missing from the top 20 fell from 5.7% to 3.7% with contextual embeddings, to 2.9% with contextual keyword search as well, and to 1.9%
with a reranker on top. Because the document is repeated in every call, prompt caching is what makes this affordable: they estimated 1.02 dollars per million document tokens at the time.

Treat these numbers as evidence that it can work, not as a promise for your data. Try heading paths first. They are free.

## Small to search, large to read

Search prefers small, focused chunks. Models prefer enough surroundings to reason. You can have both: **index small pieces, return their parents**. Embed sentences or short passages,
but store a pointer to the enclosing section. When a piece matches, hand over the section, once, even if three of its pieces matched. It is sometimes called *parent document* or
*small-to-big* retrieval.

## Getting text out of files

Before chunking there is parsing, and it fails quietly.

- **PDF** describes where glyphs sit on a page, not paragraphs. Two-column layouts get interleaved, and headers and page numbers land in mid-sentence.
- **Tables** lose their meaning when flattened. "12 14 9" is useless without row and column names. Convert tables to Markdown, or write each row as a sentence: "Team plan, price per machine: 11 dollars".
- **Scans** contain no text at all until you run optical character recognition. A naive pipeline indexes an empty string and reports success.
- **Web pages** repeat navigation and cookie banners on every page. Remove them, or your index fills with near-identical chunks.

Today's vision-capable models can read a page image and return clean Markdown, tables included. That is slower and costs money per page, but often worth it for the documents that matter.
[Module 13](../../13-open-models-and-multimodal/README.md) covers it.

Whatever you use, do this before anything clever: **print 20 random chunks and read them.** Ten minutes of reading finds more than a week of tuning. Also log how many characters each file
yields. A 40-page PDF with 200 characters is a scan.

## Metadata: decide now, or re-ingest later

Store with every chunk at least: a stable id, the source path or URL, the title and heading path, the document's date and version, who may see it, and the embedding model's name.
You need these to cite, filter, debug, delete and enforce permissions. Adding a field afterwards means processing everything again.

## Keeping the index true

A demo ingests once. A product ingests forever: pages are edited, moved and deleted. Three kinds of change need three responses.

```python
import hashlib


def fingerprint(text):
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def plan_sync(indexed, current):
    """Compare {source: fingerprint} already indexed with {source: text} on disk now."""
    new = {source: fingerprint(text) for source, text in current.items()}
    return {
        "add": sorted(new.keys() - indexed.keys()),
        "replace": sorted(s for s in new.keys() & indexed.keys() if new[s] != indexed[s]),
        "delete": sorted(indexed.keys() - new.keys()),
    }


yesterday = {"refunds.md": "30 days.", "pricing.md": "6 dollars.", "beta.md": "Try our beta!"}
indexed = {source: fingerprint(text) for source, text in yesterday.items()}
today = {"refunds.md": "14 days.", "pricing.md": "6 dollars.", "sso.md": "Use SAML."}
print(plan_sync(indexed, today))
```

```text
{'add': ['sso.md'], 'replace': ['refunds.md'], 'delete': ['beta.md']}
```

`pricing.md` costs nothing, because it did not change. `beta.md` is the case everybody forgets. Without the delete step, a withdrawn offer stays searchable, and your assistant keeps promising it.

When replacing a document, remove *all* its old chunks, then insert the new ones, in one transaction if your store has them. If you only upsert by id, a page that shrank from five chunks to three
leaves chunks 4 and 5 behind as ghosts.

Two more rules make the pipeline boring, in the good sense:

- **Repeatable.** Running it twice must give the same index as running it once.
- **Versioned.** Include the chunker's settings and the embedding model in the fingerprint. If you change the chunk size, unchanged files need processing again, and nothing about the files themselves will tell you.

## When not to bother

If each item is already small and self-contained, such as a product description or a support answer, index it whole. If the entire corpus fits in the prompt, skip retrieval. And if the content is really a
database (prices, stock, orders), give the model a query tool ([module 03](../../03-tools-and-agent-loop/README.md)) rather than turning rows into prose and hoping.

## Check yourself

1. You double the chunk size, keep `k=5`, and answers improve. A colleague concludes that larger chunks are better. What did they fail to control for?
2. A chunk reads: "The latter is limited to 10 per user." List two ways to make it findable and usable.
3. After an update to the refund page, the assistant sometimes quotes the old policy, though the new one is in the index. What happened, and how do you fix the pipeline?
4. Why store the original text separately from the text you embedded?

<details>
<summary>Answers</summary>

1. The amount of text. Five chunks of double size give the model twice the context. Fix the token budget and compare again.
2. Embed the heading path with it, have a model write a sentence of context, overlap or merge it with the preceding paragraph, or return the parent section when it matches. Any two.
3. The new version was added without removing the old one, or old chunks with higher numbers were left behind. Delete all chunks of a source before inserting its new ones, and reconcile deletions on every run.
4. Quotes must be checked against, and shown as, the author's real words. The embedded version contains headings or generated notes that nobody wrote in the document.

</details>

**Next:** [Lesson 04: Hybrid search and reranking](04-hybrid-search-and-reranking.md)

## Further reading

- [Contextual Retrieval](https://www.anthropic.com/news/contextual-retrieval) (Anthropic, 2024): the method and the measurements quoted above.
- [Lost in the Middle](https://arxiv.org/abs/2307.03172) (Liu et al., 2023): why more context is not always better.
