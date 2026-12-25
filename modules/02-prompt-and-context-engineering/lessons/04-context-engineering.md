# Lesson 04: Context engineering

A prompt is something you write. Context is everything the model sees when it generates the next
token: your prompt, plus tool definitions, retrieved documents, earlier turns, and the results of
every tool call so far. In a chat, you write most of it. In an agent on its thirtieth step, you may
have written 3%. The rest was put there by your code.

**Context engineering** is deciding what goes in, what stays out, and in what order.

## The problem

You build an assistant that answers questions about company policy. It works on ten documents. The
model accepts a million tokens, so you load all 400 and skip the trouble of searching. Then:

- answers get slower, because the model processes everything before its first word;
- each question costs a few dollars rather than a few cents;
- it quotes the 2023 travel policy, because both versions are in there;
- it misses a sentence that it found without difficulty when there were ten documents.

The first two you would expect. The last is the surprise, and the reason this lesson exists.

## The intuition: attention is a budget

Module 01 showed that each token attends to every earlier one, and that the attention weights add up
to one. Add more tokens and the same total is spread across more candidates. A relevant sentence has
to win against everything that looks a little like it.

A person with a stack of 400 documents has the same difficulty. The answer is in there. Having it on
the desk is not the same as having it in mind.

### What has been measured

**Position matters.** Liu and colleagues gave models a question and a set of documents, only one of
which held the answer, and moved it around. Performance was often best with the answer at the
beginning or end and clearly worse in the middle, even for models built for long contexts. They
called it *lost in the middle* (2023).

**Length matters, even when nothing else changes.** Chroma tested 18 models in 2025, among them
GPT-4.1, Claude 4 and Gemini 2.5. Performance fell unevenly as input grew, on tasks as simple as
copying repeated words. It fell faster when the question and the answer shared little wording, and
when the text contained *distractors*, passages that look relevant and are not. On questions about
long conversations, models did notably better with a focused prompt of about 300 tokens than with the
full 113,000. This is known as **context rot**.

Newer models do better, and they will improve further. But the direction has held across every
generation so far, and the cost argument doesn't depend on it at all.

So the goal, in the words of Anthropic's engineering team, is "the smallest possible set of
high-signal tokens that maximize the likelihood of some desired outcome". Note that it says
smallest *possible*. Leaving out something necessary is still the worse mistake: a model can
sometimes ignore noise, but it can't use what it never saw.

## What fills a context window

```mermaid
flowchart TB
    subgraph stable["Stable: identical on every call"]
        T[Tool definitions] --> S[System prompt] --> E[Examples]
    end
    subgraph session["Grows during a session"]
        H[Earlier turns] --> R[Tool results]
    end
    subgraph now["New on this call"]
        D[Retrieved documents] --> Q[The request]
    end
    stable --> session --> now
```

Stable things come first so that they can be cached. The request comes last, where it gets the most
attention.

Each part goes wrong in its own way:

| Part | Typical problem | What to do |
|---|---|---|
| Tools | 40 tools with overlapping purposes | Fewer, clearly distinct tools; load rare ones on demand |
| System prompt | Rules for cases that aren't happening | Keep what applies to every call |
| Examples | Twenty, for a task that needs three | Prune by testing |
| History | The whole conversation, forever | Trim, summarise, clear |
| Tool results | 8,000 tokens of raw JSON for one needed field | Return less |
| Documents | Everything with the right keyword | Rank, take a few, deduplicate |

## Four strategies

### 1. Select: put in only what this call needs

Give each source a budget, rank its contents, and stop when the budget is spent. Here is a small
assembler:

```python
from dataclasses import dataclass


@dataclass
class Doc:
    source: str
    date: str
    text: str
    score: float


def tokens(text: str) -> int:
    """Rough: about four characters per token in English. Use your provider's counter for real."""
    return len(text) // 4 + 1


def select(docs: list[Doc], budget: int, min_score: float = 0.3) -> tuple[list[Doc], list[str]]:
    """The best documents that fit, and a note on why each other one was left out."""
    chosen, dropped, seen, used = [], [], set(), 0
    for doc in sorted(docs, key=lambda d: (d.score, d.date), reverse=True):
        size = tokens(doc.text)
        if doc.score < min_score:
            dropped.append(f"{doc.source}: score {doc.score}")
        elif doc.text in seen:
            dropped.append(f"{doc.source}: duplicate")
        elif used + size > budget:
            dropped.append(f"{doc.source}: {size} tokens, {budget - used} left")
        else:
            chosen.append(doc)
            seen.add(doc.text)
            used += size
    return chosen, dropped


docs = [
    Doc("travel-2026.md", "2026-01-10", "Hotels: up to $220 a night. " * 10, 0.91),
    Doc("travel-copy.md", "2025-12-01", "Hotels: up to $220 a night. " * 10, 0.91),
    Doc("handbook.pdf", "2024-03-02", "Our values and history. " * 200, 0.55),
    Doc("expenses.md", "2026-02-01", "Submit receipts within 30 days. " * 5, 0.48),
    Doc("parking.md", "2025-06-01", "Parking is free on weekends.", 0.12),
]
chosen, dropped = select(docs, budget=300)
print("in: ", [d.source for d in chosen])
print("out:", *dropped, sep="\n  ")
```

```text
in:  ['travel-2026.md', 'expenses.md']
out:
  travel-copy.md: duplicate
  handbook.pdf: 1201 tokens, 229 left
  parking.md: score 0.12
```

Two details matter here. The function skips a document that doesn't fit and keeps going, since a
smaller one further down may still be useful. And it returns what it dropped. When someone asks "why
didn't it know about X?", the answer is often in that list, so log it.

Notice what is missing too: nothing here catches the *2023* travel policy with a high score and
different wording. Two documents that contradict each other are worse than either alone. Either
filter outdated material when you index it, or include the dates and tell the model that the newest
wins.

### 2. Just in time: give references, not contents

You don't have to choose everything in advance. Give the model a list of what exists and a tool to
open it:

```
Available documents (use read_document to open one):
- travel-2026.md      Travel and hotel limits, updated 2026-01-10
- expenses.md         How to claim, deadlines
- handbook.pdf        Values, history, office rules (long)
```

That costs 60 tokens rather than 60,000. Anthropic calls the general pattern *progressive
disclosure*: the model sees names and sizes, opens what looks relevant, and learns from it what to
open next. Coding agents work this way. They don't load the repository. They list, search and read.

The price is extra round trips, and the risk that the model doesn't look. A mixture is common: put
the two documents that nearly every question needs into the prompt, and leave the rest behind a tool.

Descriptions decide whether this works. `doc_17_final_v2.pdf` tells the model nothing.

### 3. Compress: keep the meaning, drop the bulk

- **Trim tool results at the source.** If a tool returns a 200-field customer record and the agent
  needs four fields, change the tool. This is the cheapest saving there is.
- **Clear old tool results.** Once the model has read a file and acted on it, the raw text from 20
  steps ago has done its job. Replace it with "[result cleared, call the tool again if needed]".
- **Summarise.** Near the limit, replace the older history with a summary. This is **compaction**.
  It loses detail, and you can't know in advance which detail will matter.

Module [05](../../05-memory-and-state/README.md) builds all three.

### 4. Isolate: give side work its own window

Finding one fact may take reading 50,000 tokens. Hand that to a sub-agent with a fresh context, and
have it return 200 tokens of findings. The main agent never sees the mess. Module
[09](../../09-multi-agent-systems/README.md) covers when that is worth the overhead.

## What a growing context costs

An agent resends its whole history on every step, because the API keeps no state for it. Take an
agent with 3,000 tokens of tools and instructions, where each step adds 1,500 tokens (a tool call and
its result), running for 20 steps:

```python
START, PER_STEP, STEPS = 3_000, 1_500, 20
FRESH, CACHED, WRITE = 4.00, 0.20, 5.00  # $ per million input tokens, claude-opus-5-6, Dec 2026

sent = [START + PER_STEP * step for step in range(STEPS)]
no_cache = sum(sent) * FRESH / 1e6

# With caching, each step rereads the previous prompt cheaply and writes only what is new.
written = START + PER_STEP * (STEPS - 1)
reread = sum(sent[:-1])
with_cache = (written * WRITE + reread * CACHED) / 1e6

print(f"last prompt: {sent[-1]:,} tokens, total sent: {sum(sent):,}")
print(f"no cache ${no_cache:.2f}, with cache ${with_cache:.2f}")
```

```text
last prompt: 31,500 tokens, total sent: 345,000
no cache $1.38, with cache $0.22
```

The final context is only 31,500 tokens, yet you paid to send 345,000. The total grows with the
*square* of the number of steps: double the steps and you roughly quadruple the bill. Caching cuts
it to about a sixth here.

That sets up a real tension. Trimming the history shortens the prompt, but **any edit to earlier
messages changes the prefix, and everything after the edit is processed again at the higher rate.**
Tidying the history a little on every step can cost more than leaving it alone. So:

- Append. Don't rewrite.
- When you do have to cut, cut a lot at once, and rarely.
- Never put changing values (time, counters, status) near the top.
- Keep tool definitions fixed for the whole session. They come before everything else.

Some providers go further. Reasoning blocks from recent Claude models are tied to the exact
conversation that produced them, and editing earlier turns can make the API reject the request.
Append-only is a good default for more reasons than cost.

## Debugging a context

When an agent does something foolish, resist rewriting the prompt. First, dump the exact context for
the failing step and read it from the top, as the model did. Then ask:

1. **Was the needed fact there?** If not, this is a selection problem.
2. **Was it there twice, with different values?** Then the model had to guess.
3. **Was it buried?** Move it closer to the end, or remove what surrounds it.
4. **Was there a wrong statement early on?** A mistaken conclusion at step 3 will be treated as fact
   at step 30. This is *context poisoning*, and the fix is to start again from a clean state.
5. **Could you have answered, given only this text?** If not, no wording will help.

Then test your diagnosis. Rerun the step with a hand-made ideal context. If the model now succeeds,
the model is fine and your selection isn't. This single experiment settles most arguments about
whether to buy a bigger model.

## What goes wrong

- **"The window is big enough."** The limit says what the model will accept, not what it will use
  well.
- **Retrieval by keyword alone.** The Chroma results suggest that near-misses do more harm than
  random text. Five excellent passages beat five excellent ones plus fifteen vaguely related.
- **Silent truncation.** Code that cuts a document at 10,000 characters without saying so produces
  confident answers based on half a contract. Tell the model: "[truncated, 40 more pages]".
- **Saving too hard.** Dropping the one paragraph that defined a term saves 80 tokens and loses the
  answer. Measure quality and cost together.

## When not to bother

If your task is one call with a two-page input, lesson 01 is all you need. If all your material fits
in, say, 20,000 tokens, putting it all in a cached prefix is simple and often better than building
retrieval. Context engineering pays off when inputs are long, sessions are long, or volume is high.

## Check yourself

1. A chatbot shows the current time in its system prompt, "so that it's always correct". The history
   averages 20,000 tokens. What does this do?

   <details><summary>Answer</summary>

   The prefix changes on each request, so the cache never matches past that point and all 20,000
   tokens of history are processed at full price every turn. Put the time in the newest user
   message, where it changes nothing before it.
   </details>

2. An agent sometimes answers from an old price list. The new one is also in its context. A
   colleague suggests adding "ALWAYS use the latest prices". What would you do?

   <details><summary>Answer</summary>

   Keep the old list out of the context. If both must be available, label them with dates, and
   explain which applies when. The instruction alone fails if nothing in the text tells the model
   which list is the latest.
   </details>

3. In the cost example, what would happen if a "helpful" change removed the oldest tool result on
   every step?

   <details><summary>Answer</summary>

   Each removal changes the text near the start, so everything after it misses the cache. Prompts
   get shorter, but nearly all tokens are billed at the write or full rate instead of the cached
   one, up to 20 to 25 times more per token. Clear in large, infrequent batches instead.
   </details>

4. How would you tell whether a wrong answer comes from the model or from the context?

   <details><summary>Answer</summary>

   Rerun the same request with a hand-picked, minimal context that contains the answer. Success
   points at your context assembly. Failure points at the instructions, or at the model's ability.
   </details>

## Further reading

- [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents), Anthropic
- [Lost in the Middle](https://arxiv.org/abs/2307.03172) (Liu et al., 2023)
- [Context Rot](https://www.trychroma.com/research/context-rot) (Chroma, 2025)

**Next:** [Lesson 05: Prompt iteration and versioning](05-prompt-iteration-and-versioning.md)
