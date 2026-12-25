import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from aiprep import FakeLLM


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class Killed(BaseException):
    """Simulates SIGKILL: ordinary `except Exception` does not see it."""


def setup(lab, tmp_path):
    clock = Clock()
    return lab.JobQueue(tmp_path / "q.db", clock), clock


# Step 1


def test_enqueue_is_idempotent(lab, tmp_path):
    q, _ = setup(lab, tmp_path)
    a = q.enqueue({"x": 1, "y": 2}, idempotency_key="k")
    assert q.enqueue({"y": 2, "x": 1}, idempotency_key="k") == a
    assert q.enqueue({"x": 1, "y": 2}) != q.enqueue({"x": 1, "y": 2})
    with pytest.raises(lab.IdempotencyConflict):
        q.enqueue({"x": 2}, idempotency_key="k")


def test_jobs_survive_a_restart(lab, tmp_path):
    q, clock = setup(lab, tmp_path)
    job_id = q.enqueue({"x": 1})
    reopened = lab.JobQueue(tmp_path / "q.db", clock)
    assert reopened.get(job_id).payload == {"x": 1}
    assert reopened.get(job_id).status == "queued"
    with pytest.raises(KeyError):
        q.get("nope")


# Step 2


def test_claim_is_fifo_and_respects_delay(lab, tmp_path):
    q, clock = setup(lab, tmp_path)
    later = q.enqueue({}, delay=10)
    first, second = q.enqueue({}), q.enqueue({})
    assert [q.claim().id, q.claim().id] == [first, second]
    assert q.claim() is None
    clock.now += 10
    assert q.claim().id == later


def test_two_workers_never_get_the_same_job(lab, tmp_path):
    q, _ = setup(lab, tmp_path)
    for i in range(20):
        q.enqueue({"i": i})
    with ThreadPoolExecutor(8) as pool:
        claimed = [j.id for j in pool.map(lambda _: q.claim(), range(25)) if j]
    assert len(claimed) == len(set(claimed)) == 20


def test_expired_lease_is_handed_out_again(lab, tmp_path):
    q, clock = setup(lab, tmp_path)
    q.enqueue({})
    first = q.claim(lease_seconds=30)
    clock.now += 29
    assert q.claim() is None
    clock.now += 1
    second = q.claim()
    assert (second.id, second.attempts) == (first.id, 2)
    assert second.lease_token != first.lease_token


def test_a_job_that_keeps_killing_workers_is_buried(lab, tmp_path):
    q, clock = setup(lab, tmp_path)
    job_id = q.enqueue({}, max_attempts=2)
    for _ in range(2):
        assert q.claim(lease_seconds=30)
        clock.now += 30
    assert q.claim() is None
    assert q.get(job_id).status == "dead"


# Step 3


def test_a_worker_that_lost_its_lease_cannot_report(lab, tmp_path):
    q, clock = setup(lab, tmp_path)
    q.enqueue({})
    slow = q.claim(lease_seconds=30)
    clock.now += 30
    fast = q.claim()
    for report in (
        lambda: q.complete(slow, "stale"),
        lambda: q.fail(slow, "stale"),
        lambda: q.heartbeat(slow),
    ):
        with pytest.raises(lab.LeaseLost):
            report()
    q.complete(fast, "fresh")
    assert q.get(fast.id).result == "fresh"
    with pytest.raises(lab.LeaseLost):
        q.complete(fast, "again")


def test_heartbeat_extends_the_lease(lab, tmp_path):
    q, clock = setup(lab, tmp_path)
    q.enqueue({})
    job = q.claim(lease_seconds=30)
    clock.now += 20
    q.heartbeat(job, lease_seconds=30)
    clock.now += 20
    assert q.claim() is None


def test_retries_back_off_exponentially(lab, tmp_path):
    q, clock = setup(lab, tmp_path)
    job_id = q.enqueue({}, max_attempts=4)
    job = q.claim()
    for wait in (2, 4, 8):
        assert q.fail(job, "boom", backoff=2) == "queued"
        clock.now += wait - 1
        assert q.claim() is None, f"attempt {job.attempts} should wait {wait}s"
        clock.now += 1
        job = q.claim()
    assert (job.id, job.attempts, job.error) == (job_id, 4, "boom")


def test_last_attempt_and_no_retry_go_to_the_dead_letter_state(lab, tmp_path):
    q, _ = setup(lab, tmp_path)
    a = q.enqueue({}, max_attempts=1)
    assert q.fail(q.claim(), "boom") == "dead"
    assert (q.get(a).status, q.get(a).error) == ("dead", "boom")
    q.enqueue({}, max_attempts=5)
    assert q.fail(q.claim(), "bad input", retry=False) == "dead"
    assert q.claim() is None


# Step 4


def test_steps_run_once_per_job(lab, tmp_path):
    q, clock = setup(lab, tmp_path)
    q.enqueue({"n": 1})
    q.enqueue({"n": 2})
    runs = []

    def work():
        runs.append(1)
        return {"value": (1, 2)}

    job = q.claim(lease_seconds=30)
    fresh = q.step(job, "a", work)
    clock.now += 30
    retried = q.claim(lease_seconds=30)
    assert retried.id == job.id
    assert q.step(retried, "a", work) == fresh == {"value": [1, 2]}
    assert len(runs) == 1
    q.step(q.claim(), "a", work)
    assert len(runs) == 2, "another job has its own steps"


def test_steps_that_return_none_are_remembered(lab, tmp_path):
    q, _ = setup(lab, tmp_path)
    q.enqueue({})
    job = q.claim()
    runs = []
    for _ in range(2):
        assert q.step(job, "send", lambda: runs.append(1)) is None
    assert runs == [1]


def test_step_needs_the_lease_and_failures_are_not_saved(lab, tmp_path):
    q, clock = setup(lab, tmp_path)
    q.enqueue({})
    stale = q.claim(lease_seconds=30)
    with pytest.raises(ZeroDivisionError):
        q.step(stale, "a", lambda: 1 / 0)
    clock.now += 30
    current = q.claim()
    with pytest.raises(lab.LeaseLost):
        q.step(stale, "a", lambda: "stale")
    assert q.step(current, "a", lambda: "ok") == "ok"


# Step 5


def test_worker_completes_retries_and_buries(lab, tmp_path):
    q, clock = setup(lab, tmp_path)

    def handler(queue, job):
        if job.payload["kind"] == "bad":
            raise lab.PermanentError("no such customer")
        if job.payload["kind"] == "flaky" and job.attempts == 1:
            raise ConnectionError("blip")
        return "ok"

    ids = {k: q.enqueue({"kind": k}) for k in ("good", "bad", "flaky")}
    worker = lab.Worker(q, handler)
    while worker.run_once():
        pass
    assert {k: q.get(i).status for k, i in ids.items()} == {
        "good": "done",
        "bad": "dead",
        "flaky": "queued",
    }
    clock.now += 2
    worker.run_once()
    assert q.get(ids["flaky"]).status == "done"
    assert q.get(ids["flaky"]).error is None


def test_worker_heartbeats_during_long_jobs(lab, tmp_path):
    q = lab.JobQueue(tmp_path / "q.db")
    job_id = q.enqueue({})
    stolen = []

    def slow(queue, job):
        time.sleep(0.9)
        stolen.append(queue.claim())
        return "ok"

    lab.Worker(q, slow, lease_seconds=0.45).run_once()
    assert stolen == [None]
    assert (q.get(job_id).status, q.get(job_id).attempts) == ("done", 1)


def test_worker_stays_quiet_after_losing_its_lease(lab, tmp_path):
    q, clock = setup(lab, tmp_path)
    job_id = q.enqueue({})
    taken = []

    def outlived(queue, job):
        clock.now += 60
        taken.append(queue.claim())
        raise RuntimeError("too late to matter")

    lab.Worker(q, outlived, lease_seconds=60).run_once()
    assert q.get(job_id).status == "running"
    q.complete(taken[0], "ok")
    assert q.get(job_id).result == "ok"


def test_worker_stops_after_the_job_in_hand(lab, tmp_path):
    q, _ = setup(lab, tmp_path)
    ids = [q.enqueue({}) for _ in range(2)]
    stop = threading.Event()

    def handler(queue, job):
        stop.set()  # the deploy starts now
        return "finished"

    lab.Worker(q, handler).run(stop, poll_seconds=0.01)
    assert [q.get(i).status for i in ids] == ["done", "queued"]


def test_killed_worker_resumes_without_repeating_work(lab, tmp_path):
    q, clock = setup(lab, tmp_path)
    q.enqueue({"topics": ["a", "b"]})
    sent = []

    def deliver(key, text):
        sent.append((key, text))

    def die(_):
        raise Killed

    crashing = FakeLLM(["facts a", die])
    with pytest.raises(Killed):
        lab.Worker(q, lab.report_handler(crashing, deliver)).run_once()
    clock.now += 60
    healthy = FakeLLM(["facts b", "the report"])
    job = lab.Worker(q, lab.report_handler(healthy, deliver)).run_once()
    assert q.get(job.id).result == "the report"
    assert "facts a" in healthy.requests[1]["messages"][0].content
    assert sent == [(f"{job.id}:deliver", "the report")]


# Step 6


def test_redrive_and_stats(lab, tmp_path):
    q, clock = setup(lab, tmp_path)
    job_id = q.enqueue({}, max_attempts=1)
    q.fail(q.claim(), "boom")
    assert q.stats() == {
        "queued": 0,
        "running": 0,
        "done": 0,
        "dead": 1,
        "oldest_wait_seconds": 0.0,
    }
    q.redrive(job_id)
    clock.now += 7
    assert q.stats()["queued"] == 1
    assert q.stats()["oldest_wait_seconds"] == 7
    assert q.claim().attempts == 1
    with pytest.raises(ValueError):
        q.redrive(job_id)
