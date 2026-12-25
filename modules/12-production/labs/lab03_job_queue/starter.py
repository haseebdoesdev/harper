# ruff: noqa: F401 - the unused imports are ones you will need
"""Lab 03 starter: a durable queue and a crash-proof worker. The brief is in README.md.

uv run pytest modules/12-production/labs/lab03_job_queue
"""

from __future__ import annotations

import json
import sqlite3
import tempfile
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from aiprep import LLM, FakeLLM, get_llm

Clock = Callable[[], float]
Status = Literal["queued", "running", "done", "dead"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  id              TEXT PRIMARY KEY,
  idempotency_key TEXT UNIQUE,
  payload         TEXT NOT NULL,
  status          TEXT NOT NULL DEFAULT 'queued',
  attempts        INTEGER NOT NULL DEFAULT 0,
  max_attempts    INTEGER NOT NULL,
  run_at          REAL NOT NULL,   -- not before this time
  lease_token     TEXT,            -- who holds the job
  lease_expires   REAL,            -- until when
  result          TEXT,
  error           TEXT
);
CREATE INDEX IF NOT EXISTS jobs_ready ON jobs (status, run_at);
CREATE TABLE IF NOT EXISTS steps (
  job_id TEXT NOT NULL,
  name   TEXT NOT NULL,
  result TEXT NOT NULL,
  PRIMARY KEY (job_id, name)
);
"""


class LeaseLost(RuntimeError):
    """Another worker owns this job now. Stop, and touch nothing."""


class IdempotencyConflict(ValueError):
    """The same key was used for a different request."""


class PermanentError(Exception):
    """Raise from a handler when retrying cannot help."""


@dataclass(frozen=True)
class Job:
    id: str
    payload: dict[str, Any]
    status: Status
    attempts: int
    max_attempts: int
    lease_token: str | None = None
    result: Any = None
    error: str | None = None


class JobQueue:
    def __init__(self, path: str | Path, clock: Clock = time.time):
        self._path = str(path)
        self._clock = clock
        with self._transaction() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        """A write transaction. IMMEDIATE takes the write lock up front, so what we read
        inside it cannot change before we write."""
        db = sqlite3.connect(self._path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            if db.in_transaction:
                db.execute("COMMIT")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    @staticmethod
    def _job(row: sqlite3.Row) -> Job:
        return Job(
            id=row["id"],
            payload=json.loads(row["payload"]),
            status=row["status"],
            attempts=row["attempts"],
            max_attempts=row["max_attempts"],
            lease_token=row["lease_token"],
            result=json.loads(row["result"]) if row["result"] else None,
            error=row["error"],
        )

    # --- Step 1: put work in, once ---

    def enqueue(
        self,
        payload: dict[str, Any],
        *,
        idempotency_key: str | None = None,
        max_attempts: int = 3,
        delay: float = 0.0,
    ) -> str:
        """Store a job and return its id. The same key returns the same job."""
        raise NotImplementedError("Step 1: insert a job, or return the one with this key")

    def get(self, job_id: str) -> Job:
        with self._transaction() as db:
            row = db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            raise KeyError(job_id)
        return self._job(row)

    # --- Step 2: hand work out, to one worker at a time ---

    def claim(self, lease_seconds: float = 60.0) -> Job | None:
        """Lease the oldest ready job: queued and due, or running with an expired lease.

        A job whose lease ran out on its last attempt is buried instead of handed out. That
        stops a job that kills its worker from doing so forever.
        """
        raise NotImplementedError("Step 2: bury the hopeless, then lease the oldest ready job")

    # --- Step 3: only the current lease holder may report ---

    def _update_leased(self, job: Job, assignments: str, *values: Any) -> None:
        """Update the job if `job` still holds the lease; otherwise raise LeaseLost."""
        raise NotImplementedError("Step 3: update only if this lease is still current")

    def heartbeat(self, job: Job, lease_seconds: float = 60.0) -> None:
        raise NotImplementedError("Step 3: push the lease expiry back")

    def complete(self, job: Job, result: Any) -> None:
        raise NotImplementedError("Step 3: store the result and release the lease")

    def fail(self, job: Job, error: str, *, retry: bool = True, backoff: float = 2.0) -> Status:
        """Queue the job again after `backoff * 2**(attempts - 1)` seconds, or bury it."""
        raise NotImplementedError("Step 3: queue again with backoff, or bury")

    # --- Step 4: remember finished steps ---

    def step(self, job: Job, name: str, fn: Callable[[], Any]) -> Any:
        """Run `fn` once per job and remember its result; later attempts replay it.

        `fn` can still run twice if the worker dies after it finishes and before the result
        is saved. For effects outside this database, pass `f"{job.id}:{name}"` to the other
        system as an idempotency key.
        """
        raise NotImplementedError("Step 4: replay a saved result, or run and save")

    # --- Step 6: operate it ---

    def redrive(self, job_id: str) -> None:
        """Give a dead job a fresh set of attempts. Its finished steps are kept."""
        raise NotImplementedError("Step 6: give a dead job a fresh start")

    def stats(self) -> dict[str, float]:
        """Jobs per status, and how long the oldest ready job has waited."""
        raise NotImplementedError("Step 6: counts per status and the oldest wait")


# --- Step 5: the worker ---

Handler = Callable[[JobQueue, Job], Any]


class Worker:
    def __init__(self, queue: JobQueue, handler: Handler, lease_seconds: float = 60.0):
        self.queue = queue
        self.handler = handler
        self.lease_seconds = lease_seconds

    def run_once(self) -> Job | None:
        """Claim and process one job. Returns the job as claimed, or None if none is ready."""
        raise NotImplementedError("Step 5: claim, run under heartbeats, report")

    def run(self, stop: threading.Event, poll_seconds: float = 1.0) -> None:
        """Work until `stop` is set, always finishing the job in hand."""
        raise NotImplementedError("Step 5: poll until told to stop")

    @contextmanager
    def _heartbeats(self, job: Job) -> Iterator[None]:
        """Renew the lease in the background, at a third of its length."""
        raise NotImplementedError("Step 5: renew the lease from a background thread")


# --- A job worth making durable -----------------------------------------------------------


def report_handler(llm: LLM, send: Callable[[str, str], None]) -> Handler:
    """Research each topic, write a report, deliver it once."""

    def handle(queue: JobQueue, job: Job) -> str:
        raise NotImplementedError("Step 5: one queue.step per model call and per delivery")

    return handle


def main() -> None:
    llm = get_llm(fallback=lambda m: f"[{m[-1].content.splitlines()[0]}]")
    topics = {"topics": ["leases", "idempotency", "backoff"]}
    now = [0.0]  # a clock we can move, so the demo does not have to wait

    class Killed(BaseException):
        """Like SIGKILL: not an Exception, so the worker cannot catch it and tidy up."""

    calls = 0

    def dies_on_third_call(messages: Any) -> Any:
        nonlocal calls
        calls += 1
        if calls == 3:
            raise Killed
        return llm.complete(messages).text

    with tempfile.TemporaryDirectory() as folder:
        queue = JobQueue(Path(folder) / "jobs.db", clock=lambda: now[0])
        job_id = queue.enqueue(topics, idempotency_key="weekly-report-52")
        assert queue.enqueue(topics, idempotency_key="weekly-report-52") == job_id
        print("enqueued twice with one key -> one job:", queue.stats())

        def deliver(key: str, text: str) -> None:
            print("delivered:", text)

        doomed = FakeLLM(dies_on_third_call)
        try:
            Worker(queue, report_handler(doomed, deliver)).run_once()
        except Killed:
            print(f"worker 1 killed during model call {calls}:", queue.get(job_id).status)

        healthy = FakeLLM(lambda messages: llm.complete(messages).text)
        worker = Worker(queue, report_handler(healthy, deliver))
        print("worker 2 finds nothing while the lease lasts:", worker.run_once())
        now[0] += 60
        worker.run_once()
        job = queue.get(job_id)
        print(f"worker 2: {job.status} on attempt {job.attempts}")
        print(f"model calls it needed: {len(healthy.requests)} of 4")


if __name__ == "__main__":
    main()
