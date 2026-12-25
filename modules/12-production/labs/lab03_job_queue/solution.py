"""A durable job queue on SQLite, and a worker that survives being killed.

uv run python modules/12-production/labs/lab03_job_queue/solution.py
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
        body = json.dumps(payload, sort_keys=True)
        with self._transaction() as db:
            if idempotency_key is not None:
                existing = db.execute(
                    "SELECT id, payload FROM jobs WHERE idempotency_key = ?", (idempotency_key,)
                ).fetchone()
                if existing:
                    if existing["payload"] != body:
                        raise IdempotencyConflict(f"key {idempotency_key!r} has another payload")
                    return existing["id"]
            job_id = uuid.uuid4().hex
            db.execute(
                "INSERT INTO jobs (id, idempotency_key, payload, max_attempts, run_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (job_id, idempotency_key, body, max_attempts, self._clock() + delay),
            )
            return job_id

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
        now = self._clock()
        with self._transaction() as db:
            db.execute(
                "UPDATE jobs SET status = 'dead', lease_token = NULL,"
                " error = 'worker lost on final attempt'"
                " WHERE status = 'running' AND lease_expires <= ? AND attempts >= max_attempts",
                (now,),
            )
            row = db.execute(
                "UPDATE jobs SET status = 'running', attempts = attempts + 1,"
                " lease_token = ?, lease_expires = ?"
                " WHERE id = (SELECT id FROM jobs"
                "   WHERE (status = 'queued' AND run_at <= ?)"
                "      OR (status = 'running' AND lease_expires <= ?)"
                "   ORDER BY run_at, rowid LIMIT 1)"
                " RETURNING *",
                (uuid.uuid4().hex, now + lease_seconds, now, now),
            ).fetchone()
        return self._job(row) if row else None

    # --- Step 3: only the current lease holder may report ---

    def _update_leased(self, job: Job, assignments: str, *values: Any) -> None:
        """Update the job if `job` still holds the lease; otherwise raise LeaseLost."""
        with self._transaction() as db:
            changed = db.execute(
                f"UPDATE jobs SET {assignments}"
                " WHERE id = ? AND status = 'running' AND lease_token = ?",
                (*values, job.id, job.lease_token),
            ).rowcount
        if not changed:
            raise LeaseLost(job.id)

    def heartbeat(self, job: Job, lease_seconds: float = 60.0) -> None:
        self._update_leased(job, "lease_expires = ?", self._clock() + lease_seconds)

    def complete(self, job: Job, result: Any) -> None:
        self._update_leased(
            job, "status = 'done', result = ?, error = NULL, lease_token = NULL", json.dumps(result)
        )

    def fail(self, job: Job, error: str, *, retry: bool = True, backoff: float = 2.0) -> Status:
        """Queue the job again after `backoff * 2**(attempts - 1)` seconds, or bury it."""
        if retry and job.attempts < job.max_attempts:
            run_at = self._clock() + backoff * 2 ** (job.attempts - 1)
            self._update_leased(
                job, "status = 'queued', error = ?, run_at = ?, lease_token = NULL", error, run_at
            )
            return "queued"
        self._update_leased(job, "status = 'dead', error = ?, lease_token = NULL", error)
        return "dead"

    # --- Step 4: remember finished steps ---

    def step(self, job: Job, name: str, fn: Callable[[], Any]) -> Any:
        """Run `fn` once per job and remember its result; later attempts replay it.

        `fn` can still run twice if the worker dies after it finishes and before the result
        is saved. For effects outside this database, pass `f"{job.id}:{name}"` to the other
        system as an idempotency key.
        """
        with self._transaction() as db:
            saved = db.execute(
                "SELECT result FROM steps WHERE job_id = ? AND name = ?", (job.id, name)
            ).fetchone()
        if saved:
            return json.loads(saved["result"])
        result = json.dumps(fn())
        with self._transaction() as db:
            held = db.execute(
                "SELECT 1 FROM jobs WHERE id = ? AND status = 'running' AND lease_token = ?",
                (job.id, job.lease_token),
            ).fetchone()
            if not held:
                raise LeaseLost(job.id)
            db.execute("INSERT INTO steps VALUES (?, ?, ?)", (job.id, name, result))
        return json.loads(result)  # the same types a replay would give

    # --- Step 6: operate it ---

    def redrive(self, job_id: str) -> None:
        """Give a dead job a fresh set of attempts. Its finished steps are kept."""
        with self._transaction() as db:
            changed = db.execute(
                "UPDATE jobs SET status = 'queued', attempts = 0, error = NULL, run_at = ?"
                " WHERE id = ? AND status = 'dead'",
                (self._clock(), job_id),
            ).rowcount
        if not changed:
            raise ValueError(f"{job_id} is not dead")

    def stats(self) -> dict[str, float]:
        """Jobs per status, and how long the oldest ready job has waited."""
        with self._transaction() as db:
            counts = dict(
                db.execute("SELECT status, COUNT(*) FROM jobs GROUP BY status").fetchall()
            )
            oldest = db.execute("SELECT MIN(run_at) FROM jobs WHERE status = 'queued'").fetchone()[
                0
            ]
        waited = 0.0 if oldest is None else max(0.0, self._clock() - oldest)
        return {s: counts.get(s, 0) for s in ("queued", "running", "done", "dead")} | {
            "oldest_wait_seconds": waited
        }


# --- Step 5: the worker ---

Handler = Callable[[JobQueue, Job], Any]


class Worker:
    def __init__(self, queue: JobQueue, handler: Handler, lease_seconds: float = 60.0):
        self.queue = queue
        self.handler = handler
        self.lease_seconds = lease_seconds

    def run_once(self) -> Job | None:
        """Claim and process one job. Returns the job as claimed, or None if none is ready."""
        job = self.queue.claim(self.lease_seconds)
        if job is None:
            return None
        try:
            with self._heartbeats(job):
                result = self.handler(self.queue, job)
            self.queue.complete(job, result)
        except LeaseLost:
            pass  # another worker has it; anything we reported would be wrong
        except Exception as e:
            try:
                retry = not isinstance(e, PermanentError)
                self.queue.fail(job, f"{type(e).__name__}: {e}", retry=retry)
            except LeaseLost:
                pass
        return job

    def run(self, stop: threading.Event, poll_seconds: float = 1.0) -> None:
        """Work until `stop` is set, always finishing the job in hand."""
        while not stop.is_set():
            if self.run_once() is None:
                stop.wait(poll_seconds)

    @contextmanager
    def _heartbeats(self, job: Job) -> Iterator[None]:
        """Renew the lease in the background, at a third of its length."""
        finished = threading.Event()

        def beat() -> None:
            while not finished.wait(self.lease_seconds / 3):
                try:
                    self.queue.heartbeat(job, self.lease_seconds)
                except LeaseLost:
                    return

        thread = threading.Thread(target=beat, daemon=True)
        thread.start()
        try:
            yield
        finally:
            finished.set()
            thread.join()


# --- A job worth making durable -----------------------------------------------------------


def report_handler(llm: LLM, send: Callable[[str, str], None]) -> Handler:
    """Research each topic, write a report, deliver it once."""

    def handle(queue: JobQueue, job: Job) -> str:
        notes = [
            queue.step(job, f"research:{t}", lambda t=t: llm.complete(f"Key facts: {t}").text)
            for t in job.payload["topics"]
        ]
        report = queue.step(
            job, "write", lambda: llm.complete("Summarize:\n" + "\n".join(notes)).text
        )
        queue.step(job, "deliver", lambda: send(f"{job.id}:deliver", report))
        return report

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
