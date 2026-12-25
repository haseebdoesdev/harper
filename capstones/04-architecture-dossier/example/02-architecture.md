# 2. Architecture

## Context

```mermaid
flowchart LR
    CA[Carriers] -- email, web form --> SYS[Exception desk]
    SYS -- updates --> SH[Shippers]
    CO[Coordinators] <--> SYS
    SYS <--> TMS[(Transport management<br/>system)]
    SYS --> LLM[Model provider]
```

The transport management system (TMS) is the system of record for shipments, slots and carriers. We add nothing to it and
use its existing API.

## Containers

```mermaid
flowchart TB
    C[Carrier message] --> intake
    subgraph untrusted [Handles text from outside]
        intake --> queue --> reader
    end
    reader -- "validated record:<br/>codes, ids, times" --> investigator
    subgraph trusted [Sees company data]
        investigator -- "read-only lookups" --> TMS[(TMS)]
        investigator -- "proposal" --> action-service
        investigator --> transcripts[(transcripts)]
    end
    action-service -- "inside limits" --> TMS
    action-service -- "outside limits" --> review-desk
    queue -- "waited 10 minutes" --> review-desk
    review-desk -- "coordinator decides" --> action-service
```

| Component | Job | Runs a model |
|---|---|---|
| `intake` | Receives messages, checks that the sender belongs to the carrier on the shipment, removes duplicates | No |
| `queue` | Holds work in PostgreSQL. Survives restarts, limits concurrency, and passes work to people after 10 minutes | No |
| `reader` | One model call turns a message into a record: exception code, shipment id, new time, reason code. **No tools** | Yes |
| `investigator` | An agent with 9 read-only tools and at most 12 steps. Returns a proposal with its evidence | Yes |
| `action-service` | The only component that can change anything. Checks the proposal against rules, limits and the idempotency key | No |
| `review-desk` | Shows coordinators the original message, the evidence and the proposal | No |
| `transcripts` | Every run, step by step, kept for 90 days | No |

## Why the reader and the investigator are separate

Carrier messages are written by outsiders. The investigator can see customer contracts. If one model held both, a sentence
in an email could steer something that has access to private data. So the outsider's prose stops at the `reader`. What passes
through is a record in which every field is an enumerated code, an id that must exist, or a time. There is no free-text field.

Losing the prose costs something. In 100 test cases, 6 had a useful detail that fits no code ("ask for Marta at gate 4"). The
reader sets `has_extra_detail`, and those cases go to a coordinator, who sees the original.

The TMS has a notes field that carriers can write to. The investigator's shipment tool **leaves that field out**, for the same
reason.

## One request, start to finish

1. 14:02:10. An email arrives: "Refused at dock, no booking ref on paperwork." `intake` matches the sender to the carrier on
   shipment 88214 and stores the message in `queue`.
2. 14:02:14. `reader` returns `{code: REFUSED, reason: MISSING_REFERENCE, shipment: 88214}`. Code checks that the shipment
   exists and is out for delivery.
3. 14:02:19. `investigator` looks up the shipment, the paperwork and the depot's rules. It finds that the reference was issued
   but never sent, and that the dock has a free slot at 16:30.
4. 14:03:01. It proposes *resend document* and *new slot 16:30*, quoting the two records it relied on.
5. 14:03:01. `action-service` checks: both actions are on the automatic list, the cost is $0, the slot is still free, and the key
   `88214-REFUSED-1` is unused. It carries them out and tells the shipper.

**When it fails.** If the investigator crashes at step 3, the queue hands the job to another worker, which starts again. Nothing
has changed, so that is safe. If the action service crashes during step 5, the retry carries the same key, and actions already
done are skipped.

## State and failure

| What fails | What happens |
|---|---|
| Model provider is down | Work waits in `queue`. After 10 minutes it goes to `review-desk` as an ordinary message, as today |
| Model returns an invalid record | One retry, then `review-desk` |
| Investigator reaches 12 steps | Hands over with what it found so far |
| TMS is slow | Tool timeout of 5 s, two retries, then hand over |
| We release a bad prompt | Prompts are versioned with the code. Roll back by flag, under 2 minutes |
