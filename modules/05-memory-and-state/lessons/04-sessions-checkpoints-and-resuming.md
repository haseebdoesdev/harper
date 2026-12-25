# Lesson 4: Sessions, checkpoints and resuming

## The problem

Your agent has been working for twelve minutes. It has read nine documents, made fourteen tool calls,
and just asked the payment service to refund a customer. Then the server restarts for a deployment.

What happens next? If the conversation lived in a Python list, it is gone. Starting over costs twelve
minutes and the tokens, which is annoying. It also runs the refund again, which is much worse.

Crashes are not the only reason to stop in the middle. An agent that needs a manager's approval may
wait until Monday, and you cannot keep a process and its memory alive for three days on the hope that
nobody deploys. Pausing for a person and recovering from a crash turn out to be the same problem: **put
everything needed to continue in durable storage, so that any process can pick it up.**

## The intuition: a lab notebook

A careful scientist writes each step down *before* moving to the next. If they are called away, a
colleague can open the notebook, see that step 7 was the last one finished, and continue with step 8.

The one awkward case is a line that says "started adding the acid" with nothing after it. Was it
added? The notebook cannot say. The colleague must either know that adding it twice is harmless or go
and check. Hold on to that image, because the hardest part of this lesson is that half-finished line.

## Three words

- A **session** (or *thread*) is one conversation with an id. Its state is stored under that id.
- A **run** is one task being carried out, possibly across several processes.
- A **checkpoint** is a saved state from which a run can continue.

## What to save: the log is the state

What does an agent need to continue? Look at the loop from
[module 03](../../03-tools-and-agent-loop/README.md): everything it does next is decided by the message
list. So the message list *is* the state, and the simplest checkpoint is an append-only table:

```sql
CREATE TABLE messages (
    run_id TEXT,
    seq    INTEGER,
    body   TEXT NOT NULL,          -- the message as JSON
    PRIMARY KEY (run_id, seq)
);
```

You add a row after every message and never update one. Several good things follow:

- **Resuming is reading.** Load the rows, look at the last one, and you know what to do.
- **History is preserved** for audit, debugging and extraction (Lesson 3).
- **Conflicts are caught.** If two workers run the same session, both try to write `seq = 7`, and the
  primary key rejects the second. Without it, two interleaved histories would corrupt the run silently.

Everything else can be derived. Do not save a separate "current step" next to the log, because two
records of one truth will eventually disagree.

When the JSON is written, keep the provider's own blocks along with your fields. Lesson 2 explained that
reasoning blocks must go back unchanged. With the Anthropic SDK those are pydantic objects, so the lab
stores `block.model_dump(mode="json", exclude_unset=True)` and sends the same dictionaries back.

## Resuming: read the last message

A run can only stop in a few places, and the end of the log says which:

| The log ends with | It means | On resume |
|---|---|---|
| nothing | Never started | Save the task, call the model |
| a user message | Waiting for the model | Call the model |
| an assistant message with tool calls | Tools were requested, none finished | Run them |
| some, but not all, tool results | Stopped inside a batch | Run the remaining ones |
| all tool results | Waiting for the model | Call the model |
| an assistant message without tool calls | Finished | Return its text |

If the loop always starts by looking at the log, starting and resuming are the *same function*. That is
the most useful design idea in this lesson. There is no separate recovery path that is only exercised
during an outage, because every step of every run goes through it.

```mermaid
flowchart TD
    L[Load log] --> D{What is last?}
    D -- final answer --> Z[Return it]
    D -- unfinished tool calls --> T[Run next call, append result] --> D
    D -- anything else --> M[Call model, append reply] --> D
```

Two consequences. Asking for a finished run again returns the saved answer with no model call, so a
client can safely retry its request. And limits must be counted from the log: if the step counter lives
in memory, an agent that crashes at step 9 of 10 gets ten more steps after every restart, and can run
forever.

## The half-finished line

Now the hard case. Consider one tool call and the points where the process can die:

```mermaid
sequenceDiagram
    participant A as Agent
    participant L as Log
    participant P as Payment service
    A->>L: refund requested
    Note over A,P: crash 1: nothing happened yet
    A->>P: refund 30.00
    P-->>P: money moves
    Note over A,P: crash 2: it happened, nobody wrote it down
    P-->>A: ok, rf_1
    A->>L: result: rf_1
```

After crash 1 and crash 2 the log is **identical**: a request without a result. After the first you
should run the tool. After the second you should not. No amount of care on your side removes this
ambiguity, because the money moving and your row being written happen in two different systems.

You can tell the two apart slightly better by writing "attempt started" to the log just before the call.
If that record is missing, the tool certainly did not run. If it is there, the outcome is unknown. Then
what you do depends on the tool:

**1. Repeating is harmless.** Reads, searches, and writes such as "set status to closed" give the same
result however often you run them. Such an operation is called *idempotent*. Run it again.

**2. The service can recognise a repeat.** Send an **idempotency key**, a unique string for this intended
action, with the request. If the service has seen the key, it returns the first result instead of acting
again. Stripe's API works this way. It suggests keys with enough randomness to avoid collisions, and in
API v1 may forget a key once it is at least 24 hours old, so a run that resumes after three days needs
another check.

The key has to be the *same* on the retry and *different* for a new action. Generating a UUID inside the
tool fails the first half. Deriving it from the arguments fails the second, since two genuine 30.00
refunds would be merged. Use the position of the call in the log: `run-1/7/0` means run 1, message 7,
first call. It is stored before the attempt and never changes.

**3. Neither.** For an email with no key support, do not guess. Give the model the truth as an error
result:

```text
Interrupted: this call was started but its outcome is unknown. It may have taken effect. Check before
trying again.
```

An agent with a `search_sent_mail` tool can check for itself, and one without can ask a person. Both
beat a silent duplicate, and both beat a silent omission.

You may read that some system offers "exactly-once execution". What can be built is *at-least-once
attempts plus a receiver that ignores repeats*, which adds up to one effect. The receiver's half is not
optional.

## Pausing for a person

With a durable log, waiting costs nothing. When the agent requests something that needs approval:

1. Write the request to the log (the assistant message already did that).
2. Return a "waiting" status with the pending calls and their keys. **The process ends.**
3. Someone approves or refuses, hours later, from any interface. That writes one row to `approvals`.
4. Anything that then calls `run` continues: it sees the decision and runs the tool or reports a denial.

Three details decide whether this is safe:

- **Approve the exact call.** The person sees `refund(order_id="A-1042", amount=30.0)`, and the approval
  is stored against that call's key. An approval for "refunds" in general would also cover the next one.
- **The first decision stands.** Two reviewers may click at the same time. `INSERT OR IGNORE` on a
  primary key makes the outcome clear.
- **Check the world again.** After three days the order may have been refunded by someone else. Tools
  should verify their own preconditions when they run, not trust a check from before the pause.

[Module 11](../../11-safety-and-security/README.md) covers *which* actions need approval.

## Using a framework or an engine

You now know enough to judge the tools that do this for you.

- **Agent frameworks.** LangGraph calls the component a *checkpointer*. It saves the graph's state under a
  `thread_id` after every step, which gives resuming, pausing and going back to an earlier point. Its
  durability setting is exactly the trade-off from this lesson: `"sync"` saves before the next step
  starts, `"async"` saves while it runs and can lose the latest checkpoints in a crash, and `"exit"` saves
  only at the end. [Module 08](../../08-agent-frameworks/README.md) uses it.
- **Durable execution engines.** Temporal and similar systems record every step of ordinary code in an
  event history. After a failure they *replay* the code against that history, skipping the steps already
  recorded. Because the code must take the same path on replay, anything unpredictable, such as a model
  call or the current time, has to happen in a recorded step.

Both take care of the notebook. **Neither can answer the half-finished line for you.** A step that crashes
in the middle is run again, so tools with side effects still need idempotency keys. Resuming a paused
LangGraph node, for example, runs that node again from its beginning.

## What goes wrong

- **Saving after the batch.** Three tools run, and one checkpoint is written at the end. A crash after the
  second repeats both. Save each result as it arrives.
- **Catching the crash.** `except BaseException` around tools can turn a shutdown signal into a "tool
  error" that the model then works around. Catch `Exception` and let the process die.
- **Two workers, one run.** The primary key stops corruption, but only after both have worked. Give each
  run one owner at a time, with a lock or a lease ([module 12](../../12-production/README.md)).
- **Resuming into new code.** You deploy a version that renamed `refund` to `issue_refund`, then resume a
  run whose log asks for `refund`. Keep old tool names working until the runs that use them have ended, or
  store a version with each run.
- **Resuming the past.** "Book the 9:00 slot" is not useful advice at 14:00. For long pauses, append a user
  message with the current time so that the model can reconsider.

## When not to use it

A chat reply that takes four seconds and changes nothing does not need checkpoints between steps. Save the
session when the turn ends, and if it fails, run the turn again. Durability earns its cost when runs are
long, when they have side effects, or when they wait for people.

## Check yourself

1. The log ends with an assistant message that requested three tools, followed by one result. What does a
   correct resume do?
2. Why is `uuid4()` inside the tool a bad idempotency key?
3. Why does the step limit have to be computed from the log?
4. A framework promises to "resume exactly where it left off". What do you still need to check about your
   `send_email` tool?
5. Why is it better to return "outcome unknown" to the model than to mark the call as failed?

<details>
<summary>Answers</summary>

1. Keep the first result, run the second and third (subject to the retry rules for an attempt that had
   started), and only then call the model.
2. A retry produces a new UUID, so the service sees a new request and acts twice. The key must be decided
   before the first attempt and survive the crash.
3. A counter in memory returns to zero on each restart, so an agent that keeps crashing never reaches its
   limit.
4. What happens if the process dies after the email is sent and before the result is saved. The framework
   will run the step again, so the tool must detect the repeat itself.
5. "Failed" invites an immediate retry of something that may have worked. "Unknown" tells the model what is
   true and lets it check.

</details>

Next: build it in [Lab 3](../labs/lab03_durable_agent/README.md), then take the [quiz](../quiz.md)

## Further reading

- [LangGraph checkpointers](https://docs.langchain.com/oss/python/langgraph/checkpointers.md): durability
  modes and replay
- [Temporal: workflow execution](https://docs.temporal.io/workflow-execution): event history and replay
- [Stripe: idempotent requests](https://docs.stripe.com/api/idempotent_requests)
