"""A badly behaved model API to practise on. You do not need to edit this file."""

from collections.abc import Iterator

from aiprep import LLM, LLMResponse


class APIError(Exception):
    """Looks like the SDKs' status errors: a status code and perhaps a wait hint."""

    def __init__(self, status_code: int, retry_after: float | None = None):
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code
        self.retry_after = retry_after


class FlakyLLM(LLM):
    """Plays one list of events per request: strings are streamed, exceptions are raised."""

    model = "flaky"

    def __init__(self, *attempts: list[str | Exception]):
        self.attempts = iter(attempts)
        self.calls = 0

    def stream(self, messages, *, system="", max_tokens=16_000) -> Iterator[str]:
        self.calls += 1
        for event in next(self.attempts):
            if isinstance(event, Exception):
                raise event
            yield event

    def complete(self, messages, **kwargs) -> LLMResponse:
        return LLMResponse(text="".join(self.stream(messages)), model=self.model)


class FakeClock:
    """Time that only moves when somebody sleeps, so retry code can be tested instantly."""

    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds
