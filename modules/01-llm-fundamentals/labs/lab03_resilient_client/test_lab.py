import random

import anthropic
import httpx2
import pytest

from aiprep import LLMError


@pytest.fixture
def clock(lab):
    return lab.FakeClock()


@pytest.fixture
def wrap(lab, clock):
    def make(*attempts, **options):
        flaky = lab.FlakyLLM(*attempts)
        options = {"rng": random.Random(0), "sleep": clock.sleep, "clock": clock} | options
        return lab.ResilientLLM(flaky, **options), flaky

    return make


@pytest.mark.parametrize("status", [408, 429, 500, 503, 529])
def test_step1_temporary_failures_are_retryable(lab, status):
    assert lab.is_retryable(lab.APIError(status))


@pytest.mark.parametrize("status", [400, 401, 403, 404, 413])
def test_step1_permanent_failures_are_not(lab, status):
    assert not lab.is_retryable(lab.APIError(status))


def test_step1_other_errors(lab):
    assert lab.is_retryable(ConnectionError("reset"))
    assert lab.is_retryable(TimeoutError())
    assert not lab.is_retryable(LLMError("refused"))
    assert not lab.is_retryable(KeyError("a bug in our code"))


def test_step1_real_sdk_errors(lab):
    request = httpx2.Request("POST", "https://example.com")
    assert lab.is_retryable(anthropic.APITimeoutError(request=request))
    response = httpx2.Response(429, headers={"retry-after": "3"}, request=request)
    error = anthropic.RateLimitError("slow down", response=response, body=None)
    assert lab.is_retryable(error)
    assert lab.retry_after(error) == 3


def test_step1_retry_after(lab):
    assert lab.retry_after(lab.APIError(429, retry_after=2.5)) == 2.5
    assert lab.retry_after(lab.APIError(429)) is None
    assert lab.retry_after(lab.APIError(429, "Wed, 21 Oct 2026 07:28:00 GMT")) is None


def test_step2_backoff_grows_is_capped_and_is_random(lab):
    rng = random.Random(0)
    for attempt, ceiling in enumerate([1, 2, 4, 8, 10, 10]):
        delays = [lab.backoff(attempt, 1.0, 10.0, rng) for _ in range(500)]
        assert 0 <= min(delays) and max(delays) <= ceiling
        assert max(delays) > ceiling * 0.9
        assert min(delays) < ceiling * 0.1, "full jitter spreads all the way down to zero"


def test_step3_retries_until_success(lab, wrap, clock):
    llm, flaky = wrap([lab.APIError(529)], [ConnectionError()], ["ok"])
    assert llm.complete("hi").text == "ok"
    assert flaky.calls == 3 and len(clock.sleeps) == 2


def test_step3_permanent_errors_are_raised_at_once(lab, wrap, clock):
    llm, flaky = wrap([lab.APIError(400)], ["never reached"])
    with pytest.raises(lab.APIError):
        llm.complete("hi")
    assert flaky.calls == 1 and clock.sleeps == []


def test_step3_gives_up_and_keeps_the_cause(lab, wrap, clock):
    llm, flaky = wrap(*[[lab.APIError(500)]] * 9, max_retries=2)
    with pytest.raises(lab.RetriesExhausted) as error:
        llm.complete("hi")
    assert flaky.calls == 3, "max_retries=2 means three attempts in total"
    assert len(clock.sleeps) == 2, "do not sleep after the last attempt"
    assert error.value.__cause__.status_code == 500


def test_step4_waits_at_least_as_long_as_the_server_asks(lab, wrap, clock):
    llm, _ = wrap([lab.APIError(429, retry_after=30)], ["ok"])
    llm.complete("hi")
    assert clock.sleeps[0] >= 30


def test_step4_does_not_sleep_past_the_deadline(lab, wrap, clock):
    llm, flaky = wrap([lab.APIError(429, retry_after=90)], ["too late"], deadline=60)
    with pytest.raises(lab.RetriesExhausted):
        llm.complete("hi")
    assert clock.sleeps == [] and flaky.calls == 1


def test_step5_stream_retries_before_the_first_text(lab, wrap):
    llm, flaky = wrap([lab.APIError(529)], ["a", "b"])
    assert list(llm.stream("hi")) == ["a", "b"]
    assert flaky.calls == 2


def test_step5_stream_never_repeats_text(lab, wrap):
    llm, flaky = wrap(["The ans", ConnectionError()], ["The answer is 4"])
    received = []
    with pytest.raises(lab.StreamInterrupted) as error:
        for text in llm.stream("hi"):
            received.append(text)
    assert received == ["The ans"]
    assert error.value.partial == "The ans"
    assert flaky.calls == 1


def test_step5_stream_delivers_text_as_it_arrives(lab, wrap):
    llm, _ = wrap(["first", ConnectionError()])
    assert next(llm.stream("hi")) == "first", "do not collect the whole reply before yielding"
