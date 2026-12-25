# Lab 03: a durable job queue

**Time:** 3 hours. **You need:** [lesson 4](../../lessons/04-queues-and-durable-jobs.md) and basic SQL.

You will build a job queue on SQLite and a worker for it. Then you will kill the worker in the middle of an
agent job, start another, and watch it finish without paying again for the model calls that were already done.

In production you would normally use an existing queue. The ideas here (leases, fencing, idempotency keys,
remembered steps) are the ones you need in order to use any of them correctly.

Work in `starter.py`. The schema, the transaction helper and the row conversion are given. Run the tests from
the course root:

```bash
uv run pytest modules/12-production/labs/lab03_job_queue
```

Get the time from `self._clock()`. The tests move the clock by hand.

## Step 1: put work in, once

Write `enqueue`. Store the payload as JSON and return a new id. If the caller passes an `idempotency_key` that
exists already, return the existing job's id. If the same key arrives with a **different** payload, raise
`IdempotencyConflict`.

*Why:* clients retry when a reply gets lost. The key lets them retry safely.

*It works when* `-k "enqueue or restart"` passes.

## Step 2: hand it out to one worker

Write `claim`. Choose the oldest job that is either queued and due, or running with an expired lease. Mark it
`running`, count the attempt, and give it a fresh `lease_token` and an expiry time.

Do it in one `UPDATE ... WHERE id = (SELECT ... LIMIT 1) RETURNING *`. A separate read and write leaves a gap in
which two workers can pick the same job.

First, bury any job whose lease expired on its last attempt. Without this, a job that crashes its worker is
handed out forever.

*It works when* `-k "claim or two_workers or expired or buried"` passes.

## Step 3: only the holder may report

Write `_update_leased`, and use it for `heartbeat`, `complete` and `fail`. The update must match on the job id
**and** the lease token. If no row changed, raise `LeaseLost`.

`fail` queues the job again after `backoff * 2 ** (attempts - 1)` seconds, or marks it `dead` when no attempts
remain or `retry` is false.

*Why:* a worker can stall for longer than its lease. When it wakes up, someone else owns the job, and its late
report must be rejected.

*It works when* `-k "lost_its_lease_cannot or heartbeat_extends or back_off or last_attempt"` passes.

## Step 4: remember finished steps

Write `step(job, name, fn)`. If this job has a saved result under this name, return it. Otherwise call `fn`,
save its result and return it. Check the lease before saving.

Return the value after a round trip through JSON, even the first time. Otherwise a tuple is a tuple on the first
run and a list after a crash, and you meet the bug only during an incident.

Do not hold a transaction open while `fn` runs. It may take a minute, and it would block every other worker.

*It works when* `-k "steps or step_needs"` passes.

## Step 5: the worker

Write `Worker.run_once`, `run` and `_heartbeats`.

- `run_once` claims a job, runs the handler with heartbeats going in the background, and reports the outcome.
  After `LeaseLost` it says nothing. After `PermanentError` it does not ask for a retry.
- `run` repeats until `stop` is set, and always finishes the job in hand. That is what makes a deploy safe.
- `_heartbeats` renews the lease every third of its length.

`report_handler` is given. It is an ordinary function whose model calls are each wrapped in `step`.

*It works when* `-k worker` passes.

## Step 6: operate it

Write `redrive`, which gives a dead job new attempts, and `stats`, which counts jobs per status and says how long
the oldest ready job has waited.

*Why the age and not only the count:* a thousand waiting jobs may be a normal minute. A job that has waited an
hour is a problem at any queue length.

*It works when* the whole file passes. Then run the demo:

```bash
uv run python modules/12-production/labs/lab03_job_queue/solution.py
```

Worker 1 dies during its third model call. Worker 2 finds nothing until the lease expires. Then it completes the
job with 2 model calls, not 4.

## Stretch goals

- **Kill it for real.** Run a worker in its own process with a slow handler, use `kill -9`, and start another.
- **Find the hole.** Make `deliver` crash after sending and before its step is saved. The message goes out
  twice. Fix it on the receiving side, using the key it is given.
- **Connect lab 1.** Add `POST /v1/jobs`, which enqueues and returns `202` with an id, and `GET /v1/jobs/{id}`.
- **Fairness.** One tenant enqueues 10,000 jobs. Change `claim` so that the others still get served.
