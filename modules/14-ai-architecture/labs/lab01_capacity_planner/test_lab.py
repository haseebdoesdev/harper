from dataclasses import replace

import pytest

from aiprep.types import Usage


@pytest.fixture
def run(lab):
    return lab.AgentRun(
        system_tokens=1_000,
        task_tokens=100,
        steps=3,
        output_tokens=50,
        tool_result_tokens=150,
        seconds_per_step=4,
    )


@pytest.fixture
def workload(lab, run):
    return lab.Workload("w", "claude-opus-5-6", runs_per_day=86_400, peak_factor=2, run=run)


def test_step1_history_is_resent_on_every_call(lab, run):
    # Prompts are 1100, 1300 and 1500 tokens, not 1100 three times.
    assert lab.run_usage(run, caching=False) == Usage(3_900, 150, 0)


def test_step1_cache_covers_the_previous_prompt(lab, run):
    # Call 1 reads the 1000 system tokens, call 2 reads 1100, call 3 reads 1300.
    assert lab.run_usage(run) == Usage(3_900, 150, 3_400)


def test_step1_single_call(lab, run):
    assert lab.run_usage(replace(run, steps=1)) == Usage(1_100, 50, 1_000)


def test_step2_cost_uses_the_cached_price(lab, workload):
    # Per run: 500 fresh x $4 + 3400 cached x $0.20 + 150 out x $20, per million.
    assert lab.monthly_cost(workload, days=1) == pytest.approx(0.00568 * 86_400)
    assert lab.monthly_cost(replace(workload, caching=False)) > lab.monthly_cost(workload)


def test_step3_peak_not_average(lab, workload):
    assert lab.peak_runs_per_second(workload) == pytest.approx(2)
    # 2 runs/s, each lasting 3 steps x 4 s.
    assert lab.concurrent_runs(workload) == pytest.approx(24)


def test_step4_quota_counts_calls_and_ignores_cached_input(lab, workload):
    # 120 runs a minute: 360 calls, 60,000 uncached input tokens, 18,000 output tokens.
    use = lab.quota_use(workload, lab.Quota(3_600, 120_000, 180_000))
    assert use.requests == pytest.approx(0.1)
    assert use.input_tokens == pytest.approx(0.5)
    assert use.output_tokens == pytest.approx(0.1)
    assert use.bottleneck == "input_tokens"
    assert use.max_growth == pytest.approx(2)


def test_step5_queue(lab):
    arrivals, durations = [0, 1, 2, 30], [10, 10, 10, 10]
    assert lab.queue_waits(arrivals, durations, 1) == [0, 9, 18, 0]
    assert lab.queue_waits(arrivals, durations, 2) == [0, 0, 8, 0]
    assert lab.queue_waits(arrivals, durations, 3) == [0, 0, 0, 0]
    with pytest.raises(ValueError):
        lab.queue_waits(arrivals, durations, 0)


def test_step5_next_run_takes_the_soonest_free_slot(lab):
    # The slot freed at t=3 takes the third run, even though the other slot started first.
    assert lab.queue_waits([0, 1, 2], [20, 2, 5], 2) == [0, 0, 1]


def test_step5_slots_needed(lab):
    arrivals, durations = [0, 1, 2, 30], [10, 10, 10, 10]
    assert lab.slots_needed(arrivals, durations, 18) == 1
    assert lab.slots_needed(arrivals, durations, 8) == 2
    assert lab.slots_needed(arrivals, durations, 0) == 3


def test_step5_random_traffic_needs_more_than_the_average(lab, workload):
    arrivals, durations = lab.sample_traffic(workload)
    assert lab.slots_needed(arrivals, durations, 0) > lab.concurrent_runs(workload)


def test_step6_sensitivity_is_ranked_and_relative(lab, workload):
    ranked = lab.sensitivity(workload)
    assert len(ranked) == 5
    assert [e for _, e in ranked] == sorted((e for _, e in ranked), reverse=True)
    effects = dict(ranked)
    # Output is 0.003 of the 0.00568 dollars and also feeds later prompts.
    assert effects["output_tokens"] > 0.5 * 0.003 / 0.00568
    # The system prompt is always read from cache: 500 more tokens x 3 calls x $0.20.
    assert effects["system_tokens"] == pytest.approx(0.0003 / 0.00568)
