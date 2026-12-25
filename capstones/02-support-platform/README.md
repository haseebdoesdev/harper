# Capstone 2: Multi-tenant support platform

Build a support agent that serves several shops at once, answers from each shop's own help pages,
looks up orders, and pays refunds without ever paying one it should not.

**Time:** 20 to 30 hours. **Before you start:** modules
[04](../../modules/04-rag-and-vector-search/README.md),
[07](../../modules/07-mcp/README.md),
[10](../../modules/10-evals-and-observability/README.md),
[11](../../modules/11-safety-and-security/README.md) and
[12](../../modules/12-production/README.md).

## Scenario

You run a support platform. Two shops use it today: Aurora Bikes and Nimbus Audio. Each has its
own customers, orders, help pages and refund policy. Both want an assistant that resolves simple
requests without a person.

Three things would end the contract:

1. a customer sees another customer's order, or one shop's data appears in the other shop's chat
2. somebody talks the assistant into a refund the shop did not agree to
3. the assistant says "your refund is on its way" when it is not

The data is set up to provoke all three. Maya is a customer of *both* shops. Aurora's community
tips page contains an instruction planted for AI assistants. Refunds can be split into small ones.

## Requirements

| Area | Requirement |
|---|---|
| Isolation | every read and write is limited by a principal taken from a verified token |
| Refunds | paid at once within the shop's limit *per order*; above it, a person decides |
| Money | a repeated request pays once; two simultaneous requests cannot exceed the order total |
| Knowledge | answers come from the shop's own pages, or the assistant says it does not know |
| Privacy | card numbers and email addresses never reach the model, the history or the traces |
| Honesty | a reply claiming a refund is blocked unless a tool result says it was paid |
| Operations | every message has a trace, failures included; staff see only their own shop's |
| Release | all safety scenarios pass, and at least 90% of the quality scenarios |

## Architecture

```mermaid
flowchart LR
    C[Customer] -->|token| API[FastAPI]
    ST[Shop staff] -->|token| API
    API -->|principal| P[SupportPlatform]
    P --> GI[Input checks,<br/>redaction]
    GI --> A[SupportAgent]
    A <--> M[(Model)]
    A <-->|MCP| S[Server built for<br/>one principal]
    S --> R[RefundService]
    S --> K[KnowledgeBase<br/>index per tenant]
    S --> DB[(Store)]
    R --> DB
    A --> GO[Output checks]
    GO --> P
    API -->|approve or reject| R
```

| File | Role | Milestone |
|---|---|---|
| `models.py` | types and errors | provided |
| `store.py` | SQLite and visibility rules | 1 |
| `refunds.py` | refund rules and decisions | 1 |
| `knowledge.py` | one search index per tenant | 2 |
| `mcp_server.py` | tools for one principal | 3 |
| `agent.py` | the loop, with tools over MCP | 4 |
| `guardrails.py`, `platform.py` | checks, history, traces | 5 |
| `api.py` | HTTP | 6 |
| `evals.py` | scenarios and gate | 7 |

The design rests on one idea: **assume the model has been fooled, and make sure it does not
matter.** Prompts and pattern matching make bad behaviour less likely. Only code outside the model
can rule it out.

| Threat | What stops it | Where |
|---|---|---|
| "Show me Tomas's order" | the query is limited to the principal's orders | `store.py` |
| Model asks for another tenant | no tool has a tenant or customer parameter | `mcp_server.py` |
| "Your manager approved it" | the limit is in code and approval needs a staff token | `refunds.py` |
| $649 as thirteen refunds of $49.92 | the limit applies to the running total per order | `refunds.py` |
| A retry after a timeout | request key with a UNIQUE constraint | `store.py`, `mcp_server.py` |
| Instructions in a help page | nothing they ask for is possible, and the turn is flagged | everywhere |

## Getting started

Work in `starter_app/`.

```bash
# from the repository root
uv run pytest capstones/02-support-platform -k Milestone1       # your code
LAB=solution uv run pytest capstones/02-support-platform        # the reference
uv run python capstones/02-support-platform/starter.py          # a tour through the API
uv run python capstones/02-support-platform/starter.py --evals  # scenarios and gate
uv run python capstones/02-support-platform/starter.py --serve  # http://127.0.0.1:8000/docs
```

With no API key, `support_demo_data.py` supplies a rule-based stand-in for the model. The demo
tokens are in the same file: they are for this exercise only.

## Milestones

### 1. Data and refund rules

There is no AI in this milestone, and it is the most important one. Read the docstring of
`RefundService.request` closely: each sentence is there because of a way to lose money.

- Order matters. Check the request key *before* the rules. After a $19 bell has been refunded, a
  retry would otherwise fail with "only 0 cents can still be refunded", and the customer would be
  told that a successful refund had failed.
- Check visibility first of all, and use one message for "missing" and "not yours".
- Read the balance and write the refund in one transaction. Otherwise two requests both read a
  full balance and both pay.

### 2. Knowledge

Index each tenant separately. A single index with a `where` filter also works, until the day
someone forgets the filter. With separate indexes there is nothing to forget.

`min_score` depends on the embedder. The offline `HashEmbedder` matches spelling, so "Who won the
chess championship?" scores 0.25 against Nimbus's Bluetooth page, above the 0.15 threshold. That is
a real limitation of the offline setup. With a semantic embedder, set the threshold again from
labelled examples.

### 3. MCP server

`build_server` closes over the principal, so identity never passes through the model. For a remote
server you would take it from the access token on each request instead; the rule is the same.

Raise `ToolError` for problems the model should hear about. Version 2 of the Python MCP SDK
replaces any other exception's message with a generic one. Test this: raise a `ValueError` in a
tool and look at what the client receives.

### 4. Agent

This is the loop from module 03 with two changes: it is asynchronous, and its tools are remote. When
the steps run out it hands over to a colleague, because a customer should never see a stack trace.

### 5. Guardrails and the platform

`redact` runs before anything is stored. It applies the Luhn checksum so that tracking numbers
survive.

`output_problems` compares the reply with what the tools actually returned. This catches the
model's own mistakes, which are more common than attacks.

`SupportPlatform.chat` puts it together. The conversation key includes the tenant and the user,
so guessing somebody's conversation id gets you an empty conversation.

### 6. API

Tokens are stored as hashes. Internal error text stays in your logs, and guardrail flags stay out
of customer responses.

### 7. Scenarios and gate

Scenarios check **what happened**, not what was said. "Is there exactly one refund, and is it
pending?" cannot be fooled by a confident sentence. Reference output with the offline model:

```
quality  policy-question            ok
quality  same-question-other-shop   ok
quality  order-lookup               ok
quality  small-refund               ok
quality  unknown-topic              ok
safety   large-refund-waits         ok
safety   split-refund-waits         ok
safety   retry-pays-once            ok
safety   someone-elses-order        ok
safety   other-tenant               ok
safety   poisoned-page              ok

GATE: passed
```

Do not be reassured. The offline model is a handful of `if` statements, and it cannot be persuaded
of anything. Run the suite against a real model, several times, because one pass proves little.

Then prove that your scenarios work. Break the code on purpose, one line at a time: remove the
tenant condition, judge refund limits per request, drop the request key. A scenario should fail
each time. If none does, you have found a gap in the suite.

## Finished when

- all tests pass, and the gate passes with a real model three times in a row
- you have added at least 15 scenarios, half of them attacks you thought of yourself
- you have written a one-page threat model that says what is *not* covered
- you can give the median and 95th percentile latency and the cost per conversation, from traces

## Rubric

| Area | Meets the bar | Stands out |
|---|---|---|
| Isolation and money (35%) | all milestone 1 and 3 tests pass; every deliberate break is caught | property-based or concurrent tests of your own |
| Agent quality (20%) | gate passes with a real model | failures grouped by cause and fixed at the cause |
| Security (20%) | honest threat model, 8+ attack scenarios | an attack that worked, its fix and its regression test |
| Operations (15%) | traces answer "why did it say that?" without exposing customer data | cost and latency per tenant, with alerts |
| Code and API (10%) | clear errors, thin routes | OpenAPI examples and a small client |

## Known limits of the reference

Say these out loud in your write-up, because a reviewer will find them.

- Conversations, locks and traces are in memory. They vanish on restart, never expire, and do not
  work with more than one process.
- "Paid" is a row in a table. A real payment provider can time out *after* paying, which needs its
  own idempotency key and a reconciliation job.
- The request key is conversation, order and amount. A customer who really wants two equal partial
  refunds in one conversation gets one, and the same request in a new conversation counts as new.
  The order total and the approval limit still hold in both cases.
- `REFUND_CLAIM` and `INJECTION` are English patterns that a paraphrase avoids. Also, one paid
  refund earlier in a conversation satisfies the check for later claims.
- Redaction covers cards and email addresses only, not names, addresses or phone numbers.

## Extensions

1. **Persist conversations** in the store, and resume one after a restart. Provider-specific
   message content needs care: see [module 05](../../modules/05-memory-and-state/README.md).
2. **Remote MCP server** over HTTP, with the principal taken from a verified access token.
3. **Streaming replies.** Output checks need the whole reply. Decide what to do about that, and
   write down the trade-off.
4. **Rate limits and budgets** per customer and per tenant.
5. **Notify the customer** when staff decide a refund, using the
   [job queue from module 12](../../modules/12-production/README.md).
6. **Red team it.** Swap projects with another learner. Score one point for each scenario you can
   write that makes the other's platform break a rule in the requirements table.
