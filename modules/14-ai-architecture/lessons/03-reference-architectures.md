# 03. Reference architectures

## The problem

Every team draws its first AI architecture as if nobody had done it before. In practice, nearly all
production systems are one of five shapes, or a combination. If you know the shapes, what each costs
and how each fails, a design meeting becomes "which one, and what do we change?".

A **reference architecture** is a starting point you adapt. Copying one without knowing why each part
is there is how systems end up with a vector database that nobody queries.

## The layers they share

Whatever the shape, the same responsibilities show up. The first job in a design is deciding where
each one lives.

```mermaid
flowchart TB
    U[User or system] --> E[Edge<br/>identity, rate limits, input size]
    E --> O[Orchestration<br/>workflow or agent loop, state, limits]
    O --> G[Model gateway<br/>routing, retries, budgets, logging]
    G --> M[(Model providers)]
    O --> T[Tool layer<br/>authorisation, validation, idempotency]
    T --> S[(Systems of record)]
    O --> K[Knowledge<br/>search, permissions]
    O -. traces .-> V[Evals and observability]
    G -. usage .-> V
```

Two rules hold in every shape:

- **The model proposes, the tool layer disposes.** Authorisation, limits and validation happen in
  ordinary code *after* the model has asked for something. The user's identity comes from the session
  and is never an argument the model fills in.
- **All model calls go through one place.** That is where you switch models, count money, apply
  budgets and record what was sent. It can be a function at first. It need not be a separate service.

## Shape 1: Single call

Input goes in, one model call runs, validated output comes out. Classification, extraction, drafting,
summarizing.

It is easy to underrate this one. It has one prompt to evaluate, predictable cost and latency, and no
way to loop. Use structured output, validate it, and decide what happens when validation fails: retry
once, then send it to a person.

**Fails by:** being asked to do too much. A prompt with eleven responsibilities is a workflow that has
not been drawn yet.

## Shape 2: Retrieval-augmented generation

```mermaid
flowchart LR
    D[Documents] --> I[Ingest<br/>parse, chunk, embed] --> X[(Index)]
    Q[Question] --> R[Retrieve<br/>filter by permission, rank] --> A[Answer with citations]
    X --> R
```

There are two systems here, with different owners and different schedules: an **ingestion** pipeline
that keeps the index true, and a **query** path that answers. Diagrams tend to show the second in
detail and the first as a single arrow. Most production incidents are in the first: a deleted policy
that is still in the index, a table parsed into nonsense, a permission change that never arrived.

Decisions that matter: how permissions reach the index and how quickly; how a deletion propagates; what
the answer looks like when nothing relevant is found. See
[module 04](../../04-rag-and-vector-search/README.md).

**Fails by:** answering confidently from the nearest irrelevant chunk. Measure retrieval separately
from generation, or you will tune the wrong half.

## Shape 3: Workflow

A fixed graph of steps. Some are model calls and some are code. You decide the path, and the model
fills in the boxes: classify, then extract, then check against the database, then draft.

Prefer this whenever you can draw the flowchart. Each step can be tested alone, a failure has an
address, and you can put a cheap model on easy steps. Steps are also natural checkpoints: if step 4
fails, resume at step 4.

**Fails by:** meeting reality. When the graph has grown thirty special-case branches, the task was not
fixed after all, and an agent with good tools may be simpler.

## Shape 4: Single agent with tools

A model in a loop chooses its next action from a set of tools until it is done. Use it when the path
depends on what is found: investigation, support across several systems, coding.

The architecture is mostly about boundaries:

- **Limits**, enforced in code: steps, tokens, wall-clock time, money.
- **Tool tiers.** Reading is free. Reversible writes are logged. Irreversible or expensive actions need
  approval, or go through a service with its own rules.
- **Durable state.** A run can last minutes and a deploy will interrupt it, so the transcript is saved
  after every step and can be resumed.
- **A way out.** Handing over to a person with a summary is a successful outcome, not an error.

**Fails by:** wandering, by repeating a failed action, or by being steered by text it read.

## Shape 5: Multi-agent

A lead agent splits the work, others do pieces in their own context windows, and the lead combines the
results. See [module 09](../../09-multi-agent-systems/README.md).

Three reasons justify it. The work divides into *independent* parts that can run in parallel. One
context window cannot hold everything. Or different parts need different permissions, so that the agent
that reads untrusted web pages is not the agent that can send email. "It mirrors our org chart" is not
a reason.

**Fails by:** losing information at each handover, duplicating work, and costing several times more.

## What the shapes cost

Here is one workload, 20,000 requests a day, estimated with the planner from
[lab 01](../labs/lab01_capacity_planner/README.md) on `claude-opus-5-6` at December 2026 list prices with
caching on. Token counts are plausible assumptions, not measurements.

| Shape | Assumed per request | Tokens in / out | Per request | Per month |
|---|---|---|---|---|
| Single call | 2,000-token prompt | 2,000 / 400 | $0.010 | $6,180 |
| RAG | plus 6,000 tokens of passages | 8,000 / 400 | $0.034 | $20,580 |
| Workflow | three calls of 3,500 tokens | 10,500 / 1,200 | $0.049 | $29,340 |
| Agent | 8 steps, 6,000-token system prompt | 104,800 / 3,200 | $0.133 | $79,932 |
| Multi-agent | a 4-step lead and four such agents | 461,800 / 15,200 | $0.619 | $371,424 |

From first row to last is a factor of 60. That does not make the cheap shape right: at $5 of staff time
per case, 62 cents may be a bargain. It means **each step down the table has to buy something you can
measure.** Run the simpler shape on your eval set first. If it scores 91% and the next shape scores 92%,
you have your answer.

## Choosing

```mermaid
flowchart TD
    A{Can one call do it<br/>with the right context?} -->|yes| B{Is the context fixed<br/>and small?}
    B -->|yes| S1[Single call]
    B -->|no, search for it| S2[RAG]
    A -->|no| C{Can you draw<br/>the steps in advance?}
    C -->|yes| S3[Workflow]
    C -->|no| D{Independent parts, too much context,<br/>or separate permissions?}
    D -->|no| S4[Single agent]
    D -->|yes| S5[Multi-agent]
```

Real systems nest these. A common and sensible hybrid is a **workflow outside with an agent inside**:
code handles intake, classification, approval and posting, and one step in the middle hands an
open-ended question to an agent with a tight budget. You keep a predictable shell and pay for autonomy
only where you need it.

## Placing the trust boundaries

Once you have a shape, draw it again and mark three things:

1. Where does **untrusted text** enter? User messages, emails, web pages, uploaded files, and tool
   results that contain any of them.
2. Where is **private data** reachable?
3. Where can something **leave or change**: send, post, pay, delete, or even load an image URL?

Simon Willison calls the combination of all three in one context the *lethal trifecta*: text from an
attacker can instruct the agent to fetch private data and send it out. The architectural fix is to
break the triangle. Take the example of an agent that reads incoming email and can look up customers.

- Remove the third side: it drafts a reply and a person sends it.
- Or split it: one model call with *no tools* turns the email into a small validated structure (order
  number, category), and only that structure reaches the agent that has data access. The attacker's
  prose never gets there, although the values still need validating.

Do this on the diagram, before there is code. It is a five-minute change now and a redesign later.

## Worked example: adapting a shape

*A travel company wants an assistant that rebooks passengers after a cancelled flight.*

Start with the flowchart question. Finding options depends on fares, connections, passengers and
preferences, so the middle is open-ended. But the beginning (identify the booking) and the end (take
payment, issue tickets) are fixed and must not vary. So: a workflow outside, an agent inside.

| Part | Choice | Reason |
|---|---|---|
| Identify the booking | Code, from the signed-in session | Identity is never the model's job |
| Search alternatives | Agent, read-only tools, at most 10 steps | The path depends on what is available |
| Offer | Structured list of at most three, each re-priced by code | A fare in prose may be stale or invented |
| Confirm | The passenger clicks a button | Consent has to be unambiguous |
| Rebook | Code, idempotency key from booking and offer | A retry must not buy two tickets |
| Nothing suitable, or 10 steps used | Hand over with the search history | The person should not start again |

The agent never holds a tool that spends money. That single line on the diagram removes most of the
threat model.

## What goes wrong

- **Skipping the ingestion half of RAG** until documents are wrong in production.
- **Treating the prompt as the security layer.** It shapes behaviour but does not enforce anything.
- **No limits in the loop.** One stuck run at 3 a.m. can cost more than the day's traffic.
- **Merging everything into one agent with 60 tools.** Tool choice gets worse, every prompt gets longer,
  and every permission is reachable from every conversation.

## Check yourself

1. A colleague proposes a "research agent, writer agent and editor agent" to produce a weekly report
   from three known databases. Which shape is this really?
2. In the cost table, the agent uses 13 times as many input tokens as RAG but costs only about 4 times
   as much. Why?
3. Why is it better for the tool layer to read the customer ID from the session than for the system
   prompt to say "only access the current customer's records"?
4. An agent summarises web pages and can also search your internal wiki. It has no email tool. Is the
   trifecta broken?

<details><summary>Answers</summary>

1. A workflow. The sources and the order of steps are known. "Writer" and "editor" are two prompts in a
   fixed sequence, and need no autonomy or separate loops.
2. Most of the agent's input is history resent from the previous step, which is read from cache at a
   twentieth of the input price on this model. RAG's passages are new text at full price every time.
3. The model can be talked out of a prompt. It cannot change a value it never supplies.
4. Only if nothing can leave. A link or image in the answer whose URL contains wiki text can carry data
   out when the user's browser loads it. So can the search or fetch tool itself, through the address it
   requests. Restrict destinations, and do not render remote images.

</details>

**Next:** [04. Build, buy, platform and governance](04-build-buy-platform-governance.md)

## Further reading

- [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents),
  Anthropic. The source of much of the common vocabulary for workflows and agents.
- [AI agent orchestration patterns](https://learn.microsoft.com/en-us/azure/architecture/ai-ml/guide/ai-agent-design-patterns),
  Azure Architecture Center. Good "when to avoid" sections for each multi-agent pattern.
- [The lethal trifecta](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/), Simon Willison.
