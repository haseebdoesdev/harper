# Module 05: Memory and state

A model remembers nothing between calls. Everything an agent appears to "know" about its past is
text your code chose to send again. This module is about making that choice well: what stays in the
context window, what gets compressed, what moves to a database, and what must survive a crash.

## What you will be able to do

- Explain which kind of memory a feature needs, and which it does not
- Keep a long-running agent inside a token budget, and predict what each technique costs
- Compact a conversation without breaking tool calls or a provider's reasoning blocks
- Build long-term memory that updates, expires, and keeps users apart
- Make an agent that can be killed at any moment, or paused for a human, and resume correctly

## Prerequisites

- [Module 02](../02-prompt-and-context-engineering/README.md): context engineering, structured outputs
- [Module 03](../03-tools-and-agent-loop/README.md): the agent loop. Every lab here extends it
- [Module 04](../04-rag-and-vector-search/README.md): embeddings and similarity search
- Basic SQL. The labs use `sqlite3` from the standard library

**Time:** 10 to 13 hours. About 3 for the lessons, 7 to 10 for the labs.

## Lessons

| # | Lesson | You will learn |
|---|---|---|
| 1 | [Kinds of memory](lessons/01-kinds-of-memory.md) | Working, episodic, semantic and procedural memory, and where each lives |
| 2 | [Managing the context window](lessons/02-managing-the-context-window.md) | Trimming, tool-result clearing, compaction, and what they cost |
| 3 | [Long-term memory](lessons/03-long-term-memory.md) | Extract, reconcile, retrieve, forget, and defend |
| 4 | [Sessions, checkpoints and resuming](lessons/04-sessions-checkpoints-and-resuming.md) | Logs, crash recovery, idempotency, pausing for people |

## Labs

| Lab | You will build | After lesson |
|---|---|---|
| [lab01_context_compaction](labs/lab01_context_compaction/README.md) | A context manager that clears, then compacts, and never orphans a tool result | 2 |
| [lab02_long_term_memory](labs/lab02_long_term_memory/README.md) | A per-user memory store and an assistant that recalls across sessions | 3 |
| [lab03_durable_agent](labs/lab03_durable_agent/README.md) | An agent that survives a crash mid-refund without refunding twice | 4 |

Finish with the [quiz](quiz.md). Next: [Module 06: Workflows and patterns](../06-workflows-and-patterns/README.md).
