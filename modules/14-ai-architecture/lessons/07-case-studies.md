# 07. Worked case studies

## The problem

Principles are easy to agree with and hard to apply. This lesson works through three designs from first request
to decision. They are composites, with invented companies and plausible numbers. Each was picked because the
obvious answer is wrong in a different way.

For each one, stop after "The request" and spend five minutes on your own design. You will learn more from the
differences than from the text.

Costs come from the planner in [lab 01](../labs/lab01_capacity_planner/README.md), at December 2026 prices.

## Case 1: the knowledge assistant whose problem was not search

### The request

An engineering firm with 4,000 staff: *"People can't find anything. Build a chatbot over all our documents."*
There are 1.2 million files on shared drives, a wiki and a contracts system.

### Finding the real requirements

Thirty actual questions collected from staff fall into three groups. Nineteen are about company policy and
process ("can I claim a train upgrade?"). Seven are about past projects ("have we done a footbridge in this soil
type?"). Four are about live status and need another system altogether.

Then the important discovery. For eight of the nineteen policy questions, the drives contain **two or more
documents that disagree**, because old versions were never removed. Any assistant would find them all, and would
sometimes quote the 2019 travel policy with perfect confidence and a citation.

So the first problem is not retrieval. It is that nobody has said which documents are true.

### The design

Scope the first release to policy and process: about 900 documents, each with a named owner and a review date.
A document with no owner is not indexed. This is an unglamorous rule and it does more for quality than any
model choice.

```mermaid
flowchart LR
    O[Document owners] --> R[Register<br/>owner, review date, audience]
    R --> I[Ingest nightly<br/>and on change]
    I --> P[(PostgreSQL<br/>text, vectors, audience)]
    U[Employee, signed in] --> A[Search filtered by<br/>the user's groups]
    P --> A --> L[One model call<br/>with citations] --> U
    L -- nothing relevant --> F[Say so, name the owner]
```

**Shape:** RAG with a single call. An agent that searches repeatedly was tried on the thirty questions. It got one
more right and took four times as long.

**Permissions:** the audience is stored with each chunk and applied in the same query as the search. There is no
second system to fall out of step.

**Not found:** says so and names the owner of the nearest topic. Those misses go to the owner weekly, and become
the list of documents to write.

### The numbers

At 6,000 questions a day, 10,000 input tokens (1,500 of them cached) and 400 output tokens:

| Model | Per question | Per month |
|---|---|---|
| `claude-opus-5-6` | $0.042 | $7,614 |
| `claude-sonnet-5-6` | $0.021 | $3,807 |

On an eval of 150 questions the two were within noise of each other, so the cheaper one was chosen. At a peak
factor of 4 there are 1.4 requests in progress on average. Scale is irrelevant to this design.

### The decision that mattered

*ADR: Index only documents with a named owner.* The rejected option, indexing everything, demoed better: it
answered more questions. It also gave wrong answers with citations, which is worse than none, because a citation
is what makes people stop checking.

**Lesson:** a model on top of bad information gives you fluent bad information. Look at the data before the
architecture.

## Case 2: the invoice agent that should not be an agent

### The request

A distributor receives 12,000 supplier invoices a day: *"We want an autonomous accounts-payable agent."* Today 22
people type them in. It takes about 4 minutes each, and about 2% contain a keying error.

### Finding the real requirements

Watching the clerks shows the same sequence nearly every time: read the invoice, find the purchase order, compare
quantities and prices, post it or raise a query. Is there anything the *next step* depends on that cannot be
drawn? For 88% of invoices, no.

And it is about paying money, so there is a second question: what would an attacker do? They would send an invoice
with new bank details. This fraud works on people too.

### The design

A workflow with exactly one model call.

```mermaid
flowchart LR
    M[Invoice] --> X[Extract fields<br/>one model call]
    X --> V[Validate in code<br/>totals, tax, dates, currency]
    V --> C[Match to order<br/>in code]
    C -->|matches| P[Post for payment]
    C -->|small difference| H[Clerk, with the<br/>difference highlighted]
    V -->|fails| H
    C -->|new bank details| B[Call-back to the number<br/>already on file]
```

The model reads a messy document into a schema, which is what it is uniquely good at. Everything after that is
arithmetic and lookup, where code is exact, free and auditable.

**Validation is the clever part.** Line items must add up to the subtotal, and subtotal plus tax must equal the
total. When a digit is misread, the sums nearly always break, so most extraction errors announce themselves. You
get a strong check on the model for nothing. Look for this in every design: *what redundancy in the data can catch
an error?*

**Bank details are never taken from an invoice.** They come from the supplier record. A change triggers a phone
call to the number already held. No model is involved, so no text on an invoice can alter it.

### The numbers

| Design | Per invoice | Per month |
|---|---|---|
| Seven-step agent, `claude-opus-5-6` | $0.143 | $51,336 |
| One extraction call, `claude-opus-5-6` | $0.020 | $7,308 |
| The same, through a batch API at half price | $0.010 | $3,654 |

Invoices are not urgent, so batch is free money. But look at the other side: 12% of 12,000 is 1,440 invoices a day
going to clerks. At 2 minutes each, because the difference is already highlighted, that is 48 hours of work a day,
or about 7 people. The model bill is a rounding error next to that. So the thing to optimise is the **12%**, and the
clerks' screen deserves more design effort than the prompt.

### The decision that mattered

*ADR: Fixed workflow, not an agent.* It was contested, because the sponsor had promised the board "an agent". What
settled it was a single question from the auditors: *for any payment, can you show which rule approved it?* A
workflow can. The agent's answer would have been a transcript.

There may be a place for an agent later: investigating the 1,440 exceptions, with read-only tools, drafting a query
for the clerk to send. That is open-ended work with a human check at the end.

**Lesson:** "autonomous" is a solution looking for a problem. Ask what the next step depends on.

## Case 3: the analyst agent that worked until customers used it

### The request

A software company sells a sales-analytics product to 300 business customers: *"Let users ask questions of their data
in plain English."* A prototype writes SQL, runs it, looks at the results and tries again. Inside the company
everyone loves it.

### Finding the real requirements

This one really is open-ended. "Why did March drop in the north?" needs several queries, each depending on the last.
An agent is right. The problems come from the words *300 customers*.

- **Isolation.** All customers share a database. Generated SQL that forgets `WHERE tenant_id = ...` shows one
  customer another's revenue. That is a company-ending mistake.
- **Noisy neighbours.** One user's question may scan a billion rows and slow down everyone else.
- **Trust.** A plausible, wrong number in a board pack is worse than no number.

### The design

```mermaid
flowchart LR
    U[User] --> API[API<br/>tenant from the session]
    API --> Q[(Run queue<br/>limits per tenant)] --> A[Agent worker<br/>max 14 steps]
    A <--> T[SQL tool]
    T --> D[(Read replica<br/>row-level security)]
    A --> S[(Transcript store)]
    A --> R[Answer, with the query<br/>and definitions used]
```

**Isolation is enforced by the database.** The SQL tool opens each connection as a read-only role with row-level
security bound to the tenant in the session. The agent can write any SQL it likes, and rows of other tenants do not
exist for it. Nobody has to trust the prompt or parse the query.

Two details decide whether this really holds. The role must not own the tables, because PostgreSQL lets owners bypass
the policies by default. And the tenant must be bound to something generated SQL cannot change. If the policy reads a
session variable, the agent could simply run `SET` and become another tenant. Use a database role per tenant, so there is
nothing to set, and test it by trying.

**Limits are in layers.** A 20-second statement timeout, a cap on rows returned, 14 steps, a token budget per run,
and at most 3 concurrent runs per tenant. All of it runs on a replica, so the worst query cannot hurt the product.

**A semantic layer.** The agent sees curated views such as `monthly_net_revenue`, with written definitions, and not
200 raw tables. In testing, most wrong answers came from a wrong *definition* (gross or net?), not wrong SQL. This one
change helped more than any prompt work.

**Answers show their work:** the figure, the definition and the query, with a button that saves it as a report.

### The numbers

At 3,000 questions a day, up to 14 steps of 700 output tokens, with 2,500 tokens per query result:

| Variant | Per question | Per month |
|---|---|---|
| As designed | $0.44 | $39,971 |
| Caching broken | $1.92 | $172,872 |
| Results capped at 1,000 tokens | $0.34 | $30,845 |
| Averaging 10 steps | $0.30 | $27,184 |
| Averaging 30 steps, no limit | $1.11 | $100,336 |

In the second row, peak use would also be 1.8 times the Start-tier input limit, so the product would be down as well
as expensive. During the pilot this nearly happened: a developer put the current time at the top of the system prompt,
and every request missed the cache. The fix was to move it to the end. The lasting fix was an **alert on the share of
input tokens read from cache**.

There is also a pricing question. The heaviest 5% of users asked 40% of the questions. With a flat subscription those
customers lose money. An architect cannot set the price but must supply the number: about 44 cents a question.

### The rollout

Internal staff for two weeks. Then five friendly customers, with every transcript reviewed. Then 10%, 50% and all
tenants, each stage gated: no isolation test failing, at least 90% on a 200-question eval, thumbs-down under 5%, and
cost per question under $0.60. A flag per tenant turns the feature off within a minute.

### The decision that mattered

*ADR: Enforce tenancy with database row-level security, not in generated SQL.* The alternative, checking the SQL for
the right `WHERE` clause, was tried first and defeated in an afternoon by a subquery. Text checks on a rich language
always lose. Move the control to a layer that cannot be argued with.

**Lesson:** the prototype proved that the model could do it. Going to production was about everything around the model.

## What the three have in common

| | Knowledge assistant | Invoices | Analyst |
|---|---|---|---|
| Asked for | Chatbot over everything | Autonomous agent | Plain-English questions |
| Built | RAG over 900 owned documents | Workflow, one model call | Agent on a guarded replica |
| Hard part | Which documents are true | The 12% that need a person | Isolation between tenants |
| Main control | Owner and review date | Arithmetic, and call-backs | Row-level security |
| Cost driver | Passages per question | Clerks, not tokens | Steps per question |

In none of them was the hard part the model. In all of them:

1. Looking at real cases changed the problem.
2. The strongest control was ordinary code or a database feature.
3. The design said what happens when the system cannot answer.
4. One number, found by modelling, showed where to spend the effort.

## A method you can reuse

1. Collect thirty real cases, and sort them.
2. Write the requirements with numbers, including what is out of scope.
3. Do the arithmetic for value, errors and capability.
4. Pick the simplest shape that could work, and test it on the cases.
5. Mark untrusted input, private data and actions on the diagram, and break the triangle.
6. Model cost and capacity, and find the assumption that matters.
7. Record the expensive decisions, with rejected options and revisit triggers.
8. Define the eval gate and the rollout stages before building.
9. Have it attacked in a review.

This is the table of contents of the dossier you will write in the capstone.

## Check yourself

1. In case 1, usage is high but the "not found" rate is 30%. Is the system failing?
2. In case 2, a supplier's invoices are often 1 cent out because of rounding, and all go to clerks. What do you change?
3. In case 3, a customer asks for the agent to write corrections back to their data. What changes in the
   architecture?
4. For each case, what is the first thing you would put on a dashboard?

<details><summary>Answers</summary>

1. Not necessarily. It is being honest about gaps in the documents. Read a sample: if the answers do exist, fix
   retrieval. If they do not, the list of misses is the most valuable output the system has.
2. A tolerance in the matching *code*, agreed with finance and logged, for example up to 5 cents. Do not ask the model
   to judge whether a difference matters.
3. It gains the third side of the triangle, and the risk tier goes up. Writes should be a separate, narrow tool that
   proposes a change, shows a before-and-after and applies it only when the user confirms, with an audit record and an
   undo. The SQL tool stays read-only.
4. Case 1: the not-found rate and the age of cited documents. Case 2: the share of invoices needing a person. Case 3:
   cost per question and cached share, with the isolation tests running continuously.

</details>

**Next:** the [module quiz](../quiz.md), then
[capstone 04: the architecture dossier](../../../capstones/04-architecture-dossier/README.md).

## Further reading

- [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents), Anthropic. Compare its
  customer-support and coding examples with these.
- [Row security policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html), PostgreSQL. The mechanism behind
  case 3.
- [Strangler fig application](https://martinfowler.com/bliki/StranglerFigApplication.html), Martin Fowler. How to replace a
  working process a piece at a time.
