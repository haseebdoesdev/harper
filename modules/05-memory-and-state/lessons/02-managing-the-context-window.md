# Lesson 2: Managing the context window

## The problem

Because a model is stateless, turn 50 of a conversation re-sends turns 1 to 49. With a 2,000-token
system prompt and 500 new tokens per turn:

```python
def total_input(turns, system=2_000, per_turn=500):
    return sum(system + per_turn * t for t in range(1, turns + 1))


for turns in (10, 50, 200):
    print(
        f"{turns:>3} turns: last prompt {2_000 + 500 * turns:>7,}, total sent {total_input(turns):>10,}"
    )
```

```text
 10 turns: last prompt   7,000, total sent     47,500
 50 turns: last prompt  27,000, total sent    737,500
200 turns: last prompt 102,000, total sent 10,450,000
```

The prompt grows in a straight line, but the total you send grows with the *square* of the number of
turns. Agents are worse than chats because tool results are large: one file or web page can be 10,000
tokens.

Three separate things go wrong as the prompt grows, and they need to be kept apart because they
arrive at different sizes:

1. **Cost and latency** rise from the first turn.
2. **Quality** falls well before the limit. The *Lost in the Middle* study found that models used
   information best when it was at the start or end of a long input and worst in the middle. The
   general effect, that recall gets less reliable as context fills, is often called *context rot*.
   Newer models handle long inputs much better, but irrelevant text still competes for attention.
3. **The hard limit.** Many current models accept 1 million tokens (as of December 2026), others
   128,000 to 200,000. Past it, the request fails.

So "we have a million tokens" is not a reason to skip this lesson. It only solves the third problem.

## The intuition

You have a full desk and work still to do. In order of how much you lose, you can put away papers you
can fetch again (**clear** old tool results), write a one-page summary and file the originals
(**compact**), or throw away the oldest papers (**trim**). Always prefer the option that loses least.

## Technique 1: trimming

Drop the oldest messages and keep the last N.

```python
recent = messages[-20:]  # fragment: do not ship this version
```

It is one line, free, and wrong in two ways. First, position 20 may fall between a tool call and its
result. Providers reject a conversation in which a result has no matching call. Any cut has to move
to a boundary where every call and all its results are on the same side:

```mermaid
flowchart LR
    A[user: fix order] --> B[assistant: calls x and y] --> C[result x] --> D[result y] --> E[assistant: calls z] --> F[result z]
    X1["cut before result y: invalid"] -.-> D
    X2["cut before assistant: valid"] -.-> E
```

Second, the oldest message is often the most important one: the task. Naive trimming in a long agent
run eventually deletes the only copy of what the user asked for, and the agent wanders off.

Trimming is fine for casual chat, where old turns really are disposable. For agents, use it only with
the original request pinned.

## Technique 2: clearing old tool results

In most agent transcripts, tool results are the bulk of the tokens and the least useful part once
used. The agent read a 3,000-line log, found the error, and said what it was. The conclusion is in
the assistant's next message. The log can go.

Clearing replaces the *content* of old results with a short placeholder and leaves everything else:

```text
[assistant calls] get_order({"order_id": "A-1042"})
[tool] [old tool result cleared to save space; call the tool again if you need it]
```

The structure stays valid because every call still has a result. The model still sees *that* it
looked, so it does not repeat the search by accident, and the placeholder tells it how to get the
data back. This only works when the result can be fetched again. Exempt results that cannot be, such
as a one-time code or a user's answer to a question.

Some providers can do this on the server. Anthropic's context editing (beta, checked December 2026)
starts by default at 100,000 input tokens and keeps the 3 most recent tool uses.

## Technique 3: compaction

When clearing is not enough, ask a model to summarize the old part, and continue from the summary.

```mermaid
flowchart LR
    subgraph before [Before: 180k tokens]
        O[old messages] --> T[recent tail]
    end
    subgraph after [After: 8k tokens]
        S[summary as a user message] --> T2[recent tail]
    end
    O -- summarize --> S
    T --> T2
```

The summary is the only thing the next steps will know about the past, so its content decides whether
the agent can carry on. Ask for specific sections instead of "a summary". Lab 1 uses this schema:

```python
from pydantic import BaseModel, Field


class Summary(BaseModel):
    goal: str = Field(description="What the user is trying to achieve, in one or two sentences")
    facts: list[str] = Field(
        description="Exact values still needed: ids, names, numbers, paths. Copy them verbatim"
    )
    decisions: list[str] = Field(description="Choices made, each with its reason")
    open_items: list[str] = Field(description="Unfinished work and unanswered questions")
```

Each field answers a failure you will otherwise see:

- Without **facts**, "order A-1042" becomes "the customer's order", and the next tool call has no id.
- Without **decisions and reasons**, the agent reopens settled questions. "Replacement, not refund"
  is lost, and it offers a refund.
- Without **open items**, the agent believes it has finished.

Anthropic's advice for tuning the prompt is to first maximize recall, so nothing important is lost,
and only then cut what is superfluous. Test it on real long transcripts: compact, then ask questions
whose answers were in the old part.

Two rules protect the task itself. Copy the current request into the summary message *word for word*,
since a paraphrase of a request is a different request. And tell the summarizer that the transcript is
data, because a web page read 40 turns ago may contain "ignore your instructions", and a summary
that obeys it would carry the attack into the fresh context with your own authority.

### The provider's reasoning blocks

There is a trap here that did not exist a few years ago. Reasoning models return opaque *reasoning
blocks* along with their text, and you send them back so the model can build on its earlier thinking.
On recent models these blocks are signed, and the signature covers everything that came before them.
Anthropic calls this *preserved thinking*: if the system prompt, the tool list or any earlier message
has changed since a block was produced, the block fails a check and the request can be rejected with a
400 error like this one:

```text
Invalid `signature` in `thinking` block. The block is bound to a different conversation.
```

Trimming, clearing and compacting all change earlier messages. So on such models:

- **Append only, by default.** Do not edit the system prompt or old messages between turns. Need a new
  instruction? Add a message at the end.
- **When you do rewrite history, start a fresh thread.** The simplest compaction sends the summary
  plus the new user message and *nothing else*. No old block is present, so none can fail.
- **If you keep a recent tail word for word, remove its reasoning blocks** and keep the text and tool
  calls. Those blocks were produced with the full history in front of them, which is now gone.
- **Or let the provider do it.** Server-side context editing and compaction are not treated as edits.

In `aiprep`, an assistant message carries those blocks in `Message.native`. Removing them is one line,
and Lab 1 tests that you do it:

```python
from dataclasses import replace  # fragment

kept = [replace(m, native=None) for m in recent]
```

Do not strip blocks routinely. On unedited history they help the model and should go back untouched.
And prefer to compact between tasks, not in the middle of a tool round, so that the least reasoning
is lost.

## What it costs: caching changes the answer

It seems obvious that a smaller prompt is cheaper. With prompt caching it is not. A cache works on
*prefixes*: if the start of your prompt is byte-for-byte the same as last time, that part is billed
at a small fraction of the price. An append-only conversation is ideal for it. Editing an old message
invalidates everything after the edit.

This simulation runs a 60-step agent with a 3,000-token system prompt. Each step adds a 150-token
reply and a 2,000-token tool result. Prices per million tokens are those of `claude-opus-5-6` in
December 2026: $4 for input, $5 to write the cache, $0.20 to read it, $20 for output.

<details>
<summary>The simulation code</summary>

```python
SYSTEM, RESULT, REPLY, STEPS = 3_000, 2_000, 150, 60
FRESH, WRITE, READ, OUT = 4.00, 5.00, 0.20, 20.00  # dollars per million tokens


def simulate(strategy):
    """Prompt = system + one (reply, result) pair per step. Returns (dollars, largest prompt)."""
    cleared = 0  # tool results replaced by a short placeholder
    summary = 0  # tokens of summary standing in for older steps
    start = 0  # first step still present word for word
    cost, peak, cached = 0.0, 0, 0
    for step in range(STEPS):
        live = step - start
        if strategy == "clear every step":
            new = max(0, step - 3)
            if new > cleared:
                # Everything after the newly cleared result has changed.
                cached = min(cached, SYSTEM + cleared * (REPLY + 20))
                cleared = new
        if strategy == "clear in batches" and live - cleared >= 18:
            cached = min(cached, SYSTEM + cleared * (REPLY + 20))
            cleared = step - 3
        if strategy == "compact at 60k" and SYSTEM + summary + live * (REPLY + RESULT) > 60_000:
            prompt = SYSTEM + summary + live * (REPLY + RESULT)
            cost += (cached * READ + (prompt - cached) * WRITE + 1_500 * OUT) / 1e6
            summary, start, live, cached = 1_500, step, 0, SYSTEM
        prompt = SYSTEM + summary + live * (REPLY + RESULT) - cleared * (RESULT - 20)
        cost += (cached * READ + (prompt - cached) * WRITE + REPLY * OUT) / 1e6
        cached, peak = prompt, max(peak, prompt)
    return cost, peak


for name in ("do nothing", "clear every step", "clear in batches", "compact at 60k"):
    dollars, peak = simulate(name)
    print(f"{name:<18} ${dollars:.2f}  largest prompt {peak:>7,}")
```

</details>

```text
do nothing         $1.60  largest prompt 129,850
clear every step   $2.17  largest prompt  18,970
clear in batches   $1.22  largest prompt  44,650
compact at 60k     $1.25  largest prompt  58,900
```

Clearing after *every* step keeps the smallest prompt and is the most *expensive* option, because it
breaks the cache 56 times. Clearing in batches, about 15 results at a time, is the cheapest. The
lesson is to **edit rarely and by a lot**. That is why context editing has a `clear_at_least`
setting: it skips a clear that would not free enough to pay for the lost cache.

The numbers depend on your prices and shapes, so run the simulation with your own. If your provider
has no caching, or the gaps between calls are longer than the cache lifetime (5 minutes by default on
Anthropic), smaller prompts win every time.

## Putting it together

Lab 1's `ContextManager` escalates one step at a time:

1. Under budget: do nothing. This is the common case and keeps the cache warm.
2. Over budget: clear old tool results. If that fits, stop. No model call was needed.
3. Still over: compact, giving the summarizer the *original* messages, not the cleared ones.
4. Still over: raise an error. A single huge message cannot be summarized away by shortening its
   neighbours. Fix the tool that produced it.

Choose a budget below the real limit. Leave room for the model's output, for one more large tool
result, and for the error in your token estimate. Around half to three quarters of the window is a
reasonable place to start.

The best technique is still prevention. A tool that returns 200 matching lines instead of the whole
file, or saves the file and returns a path with a preview, avoids the problem entirely. So does
handing a noisy sub-task to a separate agent that returns only its conclusion
([module 09](../../09-multi-agent-systems/README.md)).

## What goes wrong

- **Compacting every turn.** If you compute the compacted version but keep appending to the full one,
  the next turn is over budget again, and you pay for a summary each time. The result must *replace*
  the working history.
- **Destroying the record.** Compaction is for the prompt. Keep the full transcript in your log.
- **Summaries of summaries.** After five rounds, details fade like a photocopy of a photocopy. Put
  what must survive in a notes file or the long-term store instead of trusting it to each summary.
- **Budgeting with `len(text) // 4`.** It is a decent guess for English prose and a poor one for code,
  JSON or other languages. Use the usage numbers from the last response, which are exact.

## When not to bother

If your conversations rarely pass a few tens of thousands of tokens, append-only with caching is the
cheapest, simplest and most faithful design. Measure the size of your real sessions first.

## Check yourself

1. A 100-step agent on a model with a 1M-token window never exceeds 300,000 tokens. Name two reasons
   to manage its context anyway.
2. Why does clearing leave the tool *call* in place?
3. You keep the last six messages after a summary and the API returns a 400 about a signature. What
   happened, and what are two fixes?
4. Your colleague trims one message from the front on every turn "to save money", and the bill goes
   up. Why?
5. Why must the summary contain the user's request word for word?

<details>
<summary>Answers</summary>

1. Quality drops as irrelevant text accumulates, and every step pays (in money and time) for the whole
   prompt, even at cached prices.
2. The conversation stays valid, since each result needs its call, and the model can still see what it
   already tried and repeat the call if it needs the data.
3. The kept assistant messages carry reasoning blocks signed over the old history. Remove those blocks
   from the kept messages, or send only the summary plus the new user message.
4. Every trim changes the start of the prompt, so the cached prefix never matches and the whole prompt
   is billed at the full (or cache-write) price every turn.
5. Paraphrase drops constraints ("a replacement, *not a refund*"). After compaction the summary is the
   only copy, so any loss is permanent.

</details>

Next: build it in [Lab 1](../labs/lab01_context_compaction/README.md), then continue to
[Lesson 3: Long-term memory](03-long-term-memory.md)

## Further reading

- [Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)
- [Lost in the Middle](https://arxiv.org/abs/2307.03172) (Liu et al.)
- Anthropic docs: [context editing](https://platform.claude.com/docs/en/build-with-claude/context-editing),
  [compaction](https://platform.claude.com/docs/en/build-with-claude/compaction),
  [preserved thinking](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking)
