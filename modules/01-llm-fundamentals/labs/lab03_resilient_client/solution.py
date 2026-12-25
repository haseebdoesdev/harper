"""Lab 01.3: a wrapper that makes any LLM client survive an unreliable network."""

import random
import time
from collections.abc import Callable, Iterator

import anthropic
import openai
from flaky import APIError, FakeClock, FlakyLLM

from aiprep import LLM, LLMResponse

RETRYABLE_STATUS = {408, 409, 429}
NETWORK_ERRORS = (
    ConnectionError,
    TimeoutError,
    anthropic.APIConnectionError,
    openai.APIConnectionError,
)


class RetriesExhausted(RuntimeError):
    """Every attempt failed. The last error is in `__cause__`."""


class StreamInterrupted(RuntimeError):
    """The stream broke after some text was already delivered. It is in `partial`."""

    def __init__(self, partial: str):
        super().__init__(f"stream broke after {len(partial)} characters")
        self.partial = partial


def is_retryable(error: Exception) -> bool:
    """True if the same request could succeed later."""
    if isinstance(error, NETWORK_ERRORS):
        return True
    status = getattr(error, "status_code", None)
    return status is not None and (status in RETRYABLE_STATUS or status >= 500)


def retry_after(error: Exception) -> float | None:
    """Seconds the server asked us to wait, if it said."""
    hint = getattr(error, "retry_after", None)
    if hint is None:
        headers = getattr(getattr(error, "response", None), "headers", {})
        hint = headers.get("retry-after")
    try:
        return float(hint)
    except (TypeError, ValueError):  # absent, or the HTTP-date form
        return None


def backoff(attempt: int, base: float, cap: float, rng: random.Random) -> float:
    """Exponential backoff with full jitter: random between 0 and min(cap, base * 2**attempt)."""
    return rng.uniform(0, min(cap, base * 2**attempt))


class ResilientLLM(LLM):
    """Adds retries and an overall deadline to another LLM."""

    def __init__(
        self,
        inner: LLM,
        *,
        max_retries: int = 4,
        deadline: float = 60.0,
        base: float = 0.5,
        cap: float = 20.0,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        rng: random.Random | None = None,
    ):
        self.inner = inner
        self.model = inner.model
        self.max_retries = max_retries
        self.deadline = deadline
        self.base = base
        self.cap = cap
        self.sleep = sleep
        self.clock = clock
        self.rng = rng or random.Random()

    def _wait(self, error: Exception, attempt: int, started: float) -> None:
        """Sleep before the next attempt, or raise if there should not be one."""
        if not is_retryable(error):
            raise error
        if attempt >= self.max_retries:
            raise RetriesExhausted(f"gave up after {attempt + 1} attempts") from error
        delay = backoff(attempt, self.base, self.cap, self.rng)
        delay = max(delay, retry_after(error) or 0)
        if self.clock() - started + delay > self.deadline:
            raise RetriesExhausted(f"next attempt would miss the {self.deadline}s deadline") from (
                error
            )
        self.sleep(delay)

    def complete(self, messages, **kwargs) -> LLMResponse:
        started = self.clock()
        attempt = 0
        while True:
            try:
                return self.inner.complete(messages, **kwargs)
            except Exception as e:
                self._wait(e, attempt, started)
            attempt += 1

    def stream(self, messages, **kwargs) -> Iterator[str]:
        started = self.clock()
        attempt = 0
        while True:
            partial = ""
            try:
                for text in self.inner.stream(messages, **kwargs):
                    partial += text
                    yield text
                return
            except Exception as e:
                if partial:
                    # The caller has shown this text. Starting again would repeat it.
                    raise StreamInterrupted(partial) from e
                self._wait(e, attempt, started)
            attempt += 1


def main() -> None:
    clock = FakeClock()

    def demo(title: str, *attempts: list[str | Exception]) -> None:
        clock.sleeps.clear()
        flaky = FlakyLLM(*attempts)
        llm = ResilientLLM(flaky, sleep=clock.sleep, clock=clock, rng=random.Random(7))
        print(title)
        try:
            outcome = "".join(llm.stream("Hello"))
        except StreamInterrupted as e:
            outcome = f"{e}: {e.partial!r}"
        except Exception as e:
            outcome = f"{type(e).__name__}: {e}"
        waits = ", ".join(f"{s:.2f}s" for s in clock.sleeps) or "none"
        print(f"  attempts: {flaky.calls}  waits: {waits}\n  outcome: {outcome}\n")

    overloaded = [APIError(529)]
    demo("Overloaded twice, then fine", overloaded, overloaded, ["Hello", " there"])
    demo("Rate limited, server says wait 8s", [APIError(429, retry_after=8)], ["Hello"])
    demo("Bad request: retrying cannot help", [APIError(400)])
    demo("Connection lost mid-answer", ["The answer is", ConnectionError("reset")])
    demo("Never recovers", *[overloaded] * 5)


if __name__ == "__main__":
    main()
