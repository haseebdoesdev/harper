# Capstone 1: Deep research agent

Build an agent that takes a broad question, splits it up, researches the parts in parallel, and
writes a report in which every paragraph can be traced to a sentence in a real document.

**Time:** 12 to 20 hours. **Before you start:** modules
[03](../../modules/03-tools-and-agent-loop/README.md),
[04](../../modules/04-rag-and-vector-search/README.md),
[06](../../modules/06-workflows-and-patterns/README.md) and
[10](../../modules/10-evals-and-observability/README.md).

## Scenario

You work for the council of Port Ellery, a (fictional) harbour city. It replaced three diesel ferries
with electric ones and now has to decide whether to do the same on a longer route. The facts
are spread over ten documents that disagree with each other: an optimistic plan, an audit that
corrects it, a specification, a seller's brochure, and a report about another city.

The council wants a report it can defend in public. A fluent report with one invented figure is
worse than no report, because someone will repeat the figure.

The documents are fictional on purpose. A model cannot answer from memory, so anything correct
in the report came through your pipeline, and anything incorrect is your pipeline's fault.

Read the [corpus](corpus) yourself before you write code. It takes five minutes. Then answer
this: *can an E-Class ferry run the Northern Line in winter?* You need three documents and some
arithmetic. The working is at the [end of this page](#the-answer-to-the-warm-up).

## Requirements

Functional:

1. Plan up to four self-contained sub-questions from one question.
2. Research them in parallel, each with its own agent, context and tools.
3. Drop any finding whose quote is not in a document that agent actually read.
4. Run one follow-up round when the first leaves gaps.
5. Write a report whose paragraphs all carry citations, and whose sources are listed.
6. Say so when the corpus does not contain the answer.

Non-functional:

- One failed researcher must not lose the others' work.
- Total spend stays near a token budget, and research can never use up the writer's share.
- Search sits behind an interface, so the corpus can be swapped for the web.
- Quality is measured by an eval suite with a pass or fail gate.

## Architecture

```mermaid
flowchart TD
    Q[Question] --> P[Planner]
    P -->|Q1..Q4| R1[Researcher] & R2[Researcher] & R3[Researcher]
    S[(SearchProvider)] <--> R1 & R2 & R3
    R1 & R2 & R3 --> V{Quote in a document<br/>that was read?}
    V -->|no| X[Rejected, counted]
    V -->|yes| E[Evidence E1..En]
    E --> G{Gaps left and<br/>rounds left?}
    G -->|yes| P
    G -->|no| W[Writer]
    W --> C{Citations valid?}
    C -->|no, once| W
    C -->|yes| M[Markdown report]
```

| File | Role | You write it |
|---|---|---|
| `models.py` | the data that moves between stages | provided |
| `prompts.py` | baseline prompts | provided, improve in milestone 6 |
| `search.py` | corpus, index, `SearchProvider` | milestone 1 |
| `planner.py` | questions and follow-ups | milestone 2 |
| `researcher.py` | tools, agent, quote checks | milestone 3 |
| `orchestrator.py` | concurrency, failures, budget, the pipeline | milestone 4 |
| `writer.py` | evidence, citation checks, rendering | milestone 5 |
| `evals.py` | metrics, runner, gate | milestone 6 |

Four decisions shape the design. Understand them before you build, because you will be asked to
defend them.

**Why several researchers instead of one long agent?** Each one reads whole documents, and those
stay in its context. Splitting the work keeps each context small and on topic, and the
sub-questions do not depend on each other, so they can run at the same time. The cost is
duplicated reading and more tokens overall. For a question that one document answers, a single
agent is cheaper and just as good.

**Why check quotes in code?** Asking a model to be accurate makes invented facts rarer, not
impossible. Asking it for an exact quote turns "is this true?" into a string search, which code
does perfectly and for free. It is not a complete check: a real quote can still be attached to a
claim it does not support. See the first extension.

**Why does code number the evidence?** The writer only ever sees ids that exist, so a citation
to anything else is certainly wrong and easy to catch. Had it been asked to write titles or
links, you would be checking free text.

**Why two budgets?** With a single budget, a researcher that goes round in circles spends
everything, and you have paid for research with no report. Reserving 20% for the lead makes that
impossible.

## Getting started

Work in `starter_app/`. The names your code must export are listed in `starter.py`.

```bash
# from the repository root
uv run pytest capstones/01-deep-research-agent -k Milestone1          # your code
LAB=solution uv run pytest capstones/01-deep-research-agent           # the reference
uv run python capstones/01-deep-research-agent/starter.py             # your demo
uv run python capstones/01-deep-research-agent/starter.py --evals     # your eval suite
```

With no API key, the demo uses `offline_researcher_model.py`, a script that copies sentences out
of documents. It exercises all your code and draws no conclusions of its own.

## Milestones

### 1. Search

Load the corpus, split it into paragraphs and index them. Search ranks *paragraphs* but returns
*documents*, one result each: if three paragraphs of the brochure fill the top three places, the
audit is never seen.

Each paragraph is indexed with its document's title in front. "The estimated lead time is 30
months" says nothing about Northgate, so without the title a search for "Northgate lead time"
can miss it.

**Done when** `-k Milestone1` passes and searching for "Northgate substation lead time" puts the
grid study first.

### 2. Planning

`clean_questions` is the interesting part. The prompt asks for at most four questions, but a
request is not a guarantee, and each extra question costs a whole agent run. Code enforces the
limit, removes repeats and assigns ids.

**Done when** `-k Milestone2` passes.

### 3. One researcher

Build the tools, run the agent, then ask for structured notes *in the same conversation*, so the
model copies quotes from text in front of it. Then verify.

Two traps:

- `search_library` must not count as reading. A snippet hides the sentence after it, which is
  often the one with the condition in it.
- Running out of steps is a normal ending for research. The transcript is still in the exception.

**Done when** `-k Milestone3` passes.

### 4. Orchestration

Run researchers concurrently with a semaphore, turn exceptions into notes, and share a budget
across threads. `aiprep` calls are blocking, so use `asyncio.to_thread`; calling them directly
inside a coroutine would run the "parallel" researchers one after another.

`DeepResearcher.run` connects everything, so its own tests are in milestone 6.

**Done when** `-k Milestone4` passes.

### 5. Writing

Collect evidence, write, check, and repair once with specific feedback. "[E7] is not in the
evidence" gives the model something to fix. "Citations are invalid" does not.

If the repair fails too, raise. The caller can retry or show the evidence, but it must never
publish a report that you know is broken.

**Done when** `-k Milestone5` passes and the demo prints a report with numbered sources.

### 6. Evaluation

Implement the metrics and the gate, then run the suite. This is the reference solution with the
offline model:

```
extend-north     facts 0.20  sources 1.00  citations 1.00  honesty 1.00
programme-cost   facts 0.67  sources 1.00  citations 1.00  honesty 1.00
real-range       facts 0.25  sources 0.50  citations 1.00  honesty 1.00
cheaper-option   facts 0.00  sources 1.00  citations 1.00  honesty 1.00
unanswerable     facts 1.00  sources 1.00  citations 1.00  honesty 1.00

GATE: FAILED
- fact_recall is 0.42, below 0.80
```

Failing is the correct result. A script that copies sentences finds the right documents and
never cites falsely, but it cannot do arithmetic or choose what matters. The gate noticed.

Now set up a real model and make it pass. Change one thing at a time and keep a log: what you
changed, why, and the scores before and after. Five cases are far too few to trust a small
difference, so write at least ten more, including ones where sources disagree and more that
cannot be answered.

**Done when** all tests pass, a real model passes the gate three runs in a row, and your log
shows at least three experiments, including one that did not help.

## Rubric

| Area | Meets the bar | Stands out |
|---|---|---|
| Grounding (30%) | every cited quote is real; unanswerable questions are declined | also checks that the claim follows from the quote |
| Orchestration (20%) | bounded, isolated, ordered, within budget | reports latency and cost for one agent against several |
| Evaluation (25%) | 15+ cases, gate, experiment log | a calibrated judge, and confidence intervals |
| Report quality (15%) | answers first, notes disagreements | does the range arithmetic and distrusts the brochure |
| Code (10%) | small functions, clear names, tests for your additions | a second `SearchProvider` with no other changes |

## Extensions

1. **Entailment check.** Add a judge that sees one claim and its quote and decides whether the
   quote supports the claim. Label 50 pairs yourself first and report how often it agrees with you.
2. **Web search.** Implement `SearchProvider` over a search API. You will need to deal with
   fetching, extraction, duplicates and dates, and with pages that contain
   [instructions aimed at your agent](../../modules/11-safety-and-security/README.md).
3. **Source quality.** Give each document a type (audit, specification, marketing) and measure
   whether telling the writer changes how it handles the brochure's 35 km claim.
4. **Resume after a crash.** Save notes after each researcher, so that a restart does not pay
   for finished work again. See [module 05](../../modules/05-memory-and-state/README.md).
5. **Compare designs.** Run one agent with a larger step limit on the same cases. Report quality,
   cost and latency for both. Be prepared for the simple design to win on some of them.

## The answer to the warm-up

No. The specification gives a nominal range of 24 km, and the operating report says winter cuts it
by 22%: 24 × 0.78 = 18.7 km. Safety rules require 30% in reserve, which leaves
18.7 × 0.70 = 13.1 km. The Northern Line is 18.5 km long. Even in calm summer water the usable
range is 24 × 0.70 = 16.8 km, so it falls short all year.

The brochure's optional battery pack adds up to 40%, giving at best 13.1 × 1.4 = 18.3 km in winter.
That is still short, and it is a seller's figure. A good report says all of this, and mentions
that renewable diesel would cut about 75% of the route's emissions with no new vessels.
