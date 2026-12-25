# Queues and durable jobs

A customer asks your agent for a market report. It takes eight minutes, 40 model calls and two dollars. In minute
seven you deploy a new version, and the server restarts. The report is gone. The customer starts again, and you pay
again.

The mistake was to do long work inside a web request. A request lives as long as its connection and its process,
and neither is dependable for eight minutes. Long work belongs in a **job**: a record in a database that says what
has to be done and how far it has got. Processes may come and go. The record stays.

## The shape

```mermaid
flowchart LR
    C[Client] -->|1. POST /jobs| A[API]
    A -->|2. store| Q[(Queue)]
    A -->|3. 202 + job id| C
    Q -->|4. claim| W[Worker]
    W -->|5. save steps, result| Q
    C -->|6. GET /jobs/id| A
```

The API stores the job and answers at once with `202 Accepted` and an id. A **worker**, a separate process, takes
jobs from the **queue** and does them. The client asks for the state, or receives a webhook or an e-mail when it is
done.

What you gain:

- **Survival.** A crash or a deploy interrupts the work but does not lose it.
- **Smoothing.** A thousand requests in a minute become a longer queue, not a thousand simultaneous runs. The
  workers go at the pace your provider's rate limits allow.
- **Separate scaling.** Add workers when the queue grows, without touching the API.

What you pay: another moving part, and results that arrive later. For answers within a few seconds, keep the
request.

## At least once

A worker takes a job, does it, and tells the queue that it is finished. When should the queue forget the job? There
are two choices, and a crash shows the difference:

```python
from collections import deque


def run(acknowledge_first: bool) -> tuple[int, int]:
    """One job, and a worker that dies once, halfway. Returns (emails sent, jobs left)."""
    queue, sent, crashes = deque(["send invoice 7"]), 0, 1
    while queue:
        if acknowledge_first:
            queue.popleft()  # the queue forgets the job before the work is done
            if crashes:
                crashes -= 1
                continue  # died before sending
            sent += 1
        else:
            sent += 1
            if crashes:
                crashes -= 1
                continue  # died after sending, before telling the queue
            queue.popleft()
    return sent, len(queue)


print("acknowledge, then work:", run(True))
print("work, then acknowledge:", run(False))
```

```text
acknowledge, then work: (0, 0)
work, then acknowledge: (2, 0)
```

If the queue forgets first, a crash loses the job: **at most once**. If it forgets afterwards, a crash repeats the
job: **at least once**.

People ask for *exactly once*. No queue can promise that for effects outside itself. The worker can always die
between sending the e-mail and saying so, and nobody can tell afterwards which of the two happened. So choose at
least once, and make repetition harmless. At-least-once delivery plus idempotent work gives the *effect* of exactly
once. That is why [idempotency](02-reliability.md#idempotency) came first.

## Leases

How does the queue notice that a worker has died? It cannot. A dead worker says nothing, and a slow one says
nothing either.

So the queue does not give the job away. It lends it, for a limited time: a **lease**. When the lease runs out and
the worker has not reported, another worker may take the job. SQS calls this the *visibility timeout*. Its default
is 30 seconds and its maximum 12 hours.

How long should a lease be? If it is short, a slow but healthy worker loses its job. If it is long, a dead worker's
job sits idle. **Heartbeats** solve this: use a short lease and let the living worker renew it regularly. The lab
renews every third of the lease, so one failed renewal does no harm.

### Claiming without a race

Two workers ask at the same moment. If each first *reads* the oldest job and then *marks* it, both may read the
same one. The claim must be one indivisible operation. In the lab, on SQLite:

```sql
UPDATE jobs
SET status = 'running', attempts = attempts + 1, lease_token = ?, lease_expires = ?
WHERE id = (SELECT id FROM jobs
            WHERE (status = 'queued' AND run_at <= ?)
               OR (status = 'running' AND lease_expires <= ?)
            ORDER BY run_at LIMIT 1)
RETURNING *
```

SQLite allows one writer at a time, so this is safe. PostgreSQL allows many, and there the inner `SELECT` ends with
`FOR UPDATE SKIP LOCKED`: "lock the row, and pass over rows that somebody else has locked". The PostgreSQL manual
names queue-like tables with several consumers as the use for it.

### The worker that comes back

Here is a subtle case. Worker A holds a lease and stalls: a long pause, a network fault, a laptop lid. The lease
runs out. Worker B takes the job. Then A wakes up, knows nothing of all this, and reports its result.

A's report must be rejected. So every claim gets a fresh, random **lease token**, and every later update has to
show it:

```sql
UPDATE jobs SET status = 'done', result = ?
WHERE id = ? AND status = 'running' AND lease_token = ?
```

If no row changes, the lease is lost, and the worker must stop and touch nothing. This is called **fencing**. It
protects the queue's own records. It does not protect the outside world: A may already have sent the e-mail. For
that you need the idempotency key at the receiver.

## Durable steps

With leases, a job survives the death of its worker, but it starts from the beginning. For an agent that is
expensive: 30 model calls are paid for again. Worse, the second run may take a different path, because a model does
not repeat itself exactly.

The remedy is to save the result of every step, under a name:

```python
def handle(queue, job):
    notes = [
        queue.step(job, f"research:{t}", lambda t=t: llm.complete(f"Key facts: {t}").text)
        for t in job.payload["topics"]
    ]
    report = queue.step(job, "write", lambda: llm.complete("Summarize:\n" + "\n".join(notes)).text)
    queue.step(job, "deliver", lambda: send(f"{job.id}:deliver", report))
    return report
```

(A fragment. `t=t` fixes the current topic in each lambda.) `step` first looks for a saved result. If there is one,
it returns it without calling the function. The handler always runs from the top, but finished steps pass in an
instant. This is the output of the lab's demo:

```text
worker 1 killed during model call 3: running
worker 2 finds nothing while the lease lasts: None
delivered: [Summarize:]
worker 2: done on attempt 2
model calls it needed: 2 of 4
```

This is the core of **durable execution** engines, which offer it as a finished product. The rules are the same
everywhere:

- **Everything that varies goes into a step:** model calls, the time, random numbers, network calls. The code
  between steps must do the same thing on every replay. If you write `if datetime.now().hour < 12` outside a step,
  the second run may take a different branch.
- **Step names must be stable and unique in the job.** Two steps called "research" share one result.
- **Results must be serialisable**, since they go into a database.
- **A change of code meets old jobs.** After a deploy, a half-finished job continues with the new handler. If you
  renamed the steps, they all run again. Keep the names, or let old jobs finish on the old version.

And one gap remains. The worker can die *after* the function finished and *before* its result was saved. Then the
step runs twice. So a step with an outside effect passes on a key, here `f"{job.id}:deliver"`, and the receiver
removes the duplicate.

## Failure, backoff and the dead letter queue

When a step fails, the handler raises. The worker catches it and has three choices:

- **Transient** error: back into the queue with a growing pause.
- **Permanent** error, such as "customer does not exist": give up at once. Three attempts would change nothing.
- **Attempts used up:** set aside.

Jobs set aside go to a **dead letter queue** (DLQ). In the lab it is simply the status `dead`. They are not
deleted: a person looks at them, repairs the cause and sends them back, which is called a **redrive**. Finished
steps are kept, so the redriven job continues where it stopped.

One kind of failure slips past `try` and `except`. A job that uses up all the memory kills the whole process, and
no handler runs. The lease expires, the next worker takes it and dies too. This is a **poison message**. So count
the attempt when the job is **claimed**, not when it fails, and bury the job when a lease expires on the last
attempt.

An empty DLQ needs no attention. A growing one does, so set an alert on it. A DLQ that nobody watches is a slow way
of losing work.

## Shutting down properly

At every deploy, the platform sends your process the signal SIGTERM and, after a while, kills it with SIGKILL. The
time between them is 30 seconds by default on both Render and Amazon ECS. A good worker reacts to SIGTERM by
claiming no more jobs and finishing the one in hand:

```python
stop = threading.Event()
signal.signal(signal.SIGTERM, lambda *_: stop.set())
Worker(queue, handler).run(stop)
```

If the job takes longer than the grace period, it is killed. That is unpleasant, but no disaster: the lease
expires, and the next worker continues after the last saved step. Your design must survive SIGKILL in any case,
because machines also fail without notice. Graceful shutdown saves time. Leases and steps provide the correctness.

## What to watch

| Number | Tells you |
|---|---|
| Age of the oldest ready job | Are users waiting too long? The best single alert |
| Jobs per status | Is something stuck, is something dying? |
| Attempts per finished job | Hidden instability: 1.0 is healthy, 1.8 is not |
| Expired leases | Workers that crash, or leases that are too short |

The *length* of the queue says little on its own. A thousand jobs are nothing if you do a thousand a minute.

## Which queue?

| You have | A reasonable choice |
|---|---|
| One machine, learning, small tools | SQLite, as in the lab |
| PostgreSQL already | A table with `SKIP LOCKED`, or a library built on it |
| AWS, high volume | SQS plus a table for job state and steps |
| Long processes, many steps, human approvals | A durable execution engine |

The PostgreSQL table has an underrated advantage: the job and your business data can be saved in the **same
transaction**. With a separate queue you can save the order and then crash before you enqueue the job. The order
exists, and nobody works on it. (The usual repair is the **outbox** pattern: write the job into a table in the same
transaction, and let another process carry it to the queue.)

If a person has to approve something in the middle, do not let a worker wait for two days. Save the state, end the
job, and enqueue a new one when the answer comes. [Module 05](../../05-memory-and-state/README.md) shows how an
agent pauses and resumes.

## What goes wrong

- **A lease shorter than the job, without heartbeats.** Every long job is done twice or three times at the same
  moment. In the log it looks as if the queue delivered duplicates "at random".
- **A database transaction open during a model call.** It blocks others for a minute. Read, close, call, write.
- **One tenant fills the queue.** Their 10,000 jobs come first, and everyone else waits. Limit jobs per tenant, or
  take turns between tenants.
- **The payload is stale.** Between enqueueing and working, the order was cancelled. Store the id, and read the
  current data when the job runs.
- **Unlimited workers.** Fifty of them share one rate limit and spend their time on 429 errors.

## When not to use a queue

If the answer is ready in a few seconds and somebody is waiting for it, a queue adds delay and complexity. If the
work is unimportant, such as warming a cache, a background task in the web process may do: it is lost on a restart,
and that is acceptable. And if a job is one single model call, retrying it whole is simpler than saving steps.

## Check yourself

1. Why can no queue guarantee that an e-mail is sent exactly once?
2. What is a lease token for, when the job already has a lease with an expiry time?
3. A worker dies after `fn()` has finished inside `step`, and before the result is saved. What happens?
4. Why is the attempt counted at the claim, and not at the failure?
5. Your deploys take a worker away in the middle of a ten-minute job. The grace period is 30 seconds. Is that a
   problem?

<details><summary>Answers</summary>

1. The worker can die between sending and recording it. Afterwards nobody can tell whether it was sent. You can
   repeat (perhaps twice) or not repeat (perhaps never). The receiver has to recognise the duplicate.
2. A stalled worker does not know that its lease has expired. The token lets the queue recognise and reject its
   late report, even though another worker is now legitimately working on the same job.
3. The next attempt finds no saved result and runs `fn` again. For outside effects, the idempotency key prevents
   the double effect.
4. A job that kills its process never reaches the code for failures. Counted at the failure, it would go round for
   ever.
5. Not if steps are saved. The lease expires, another worker takes over and repeats at most the step that was
   interrupted.

</details>

**Next:** build [lab 3](../labs/lab03_job_queue/README.md), then read [Containers and cloud
 deployment](05-containers-and-cloud.md).

## Further reading

- [PostgreSQL: SELECT, the locking clause](https://www.postgresql.org/docs/current/sql-select.html), which includes
  `SKIP LOCKED`
- [Timeouts, retries, and backoff with
  jitter](https://builder.aws.com/content/3EumjoZascWd1oZiEgL8ORlv3qE/timeouts-retries-and-backoff-with-jitter)
