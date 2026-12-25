# Lab 03: a resilient client

**Time:** about 2 hours. **You need:** [lesson 4](../../lessons/04-model-apis-streaming-and-errors.md).

Model APIs fail every day: rate limits, overload, dropped connections. You will write a wrapper around any `LLM` that survives what can be survived and reports the rest honestly. Wrappers like this run in nearly every production system.

`flaky.py` gives you a model that fails on command and a clock that runs only when somebody sleeps. So the tests can check a 30-second wait in a millisecond. Have a look at it, but do not change it.

Work in `starter.py`. From the course root:

```bash
uv run pytest modules/01-llm-fundamentals/labs/lab03_resilient_client -k step1
```

## Step 1: which errors are worth retrying?

Write `is_retryable(error)`:

- everything in `NETWORK_ERRORS`: yes. No answer arrived, so another attempt may succeed.
- an error with a `status_code` that is in `RETRYABLE_STATUS`, or is 500 or higher: yes.
- everything else: no. That includes a 400, and also bugs in your own code.

Not every exception has a `status_code`, so use `getattr` with a default.

Write `retry_after(error)`, which returns the number of seconds the server asked for, or `None`. Our practice errors have a `retry_after` attribute. Real SDK errors have `error.response.headers["retry-after"]`. HTTP also allows a date there. Treat that as `None`.

## Step 2: how long to wait

Write `backoff(attempt, base, cap, rng)` with **full jitter**: a random number between 0 and `min(cap, base * 2**attempt)`. Use the `rng` that is passed in, so that tests can be repeated.

*Why random:* clients that failed at the same moment must not return at the same moment.

## Step 3: retry

Write `ResilientLLM._wait` and `complete`.

`_wait(error, attempt, started)` decides what happens after a failure. `attempt` is 0 after the first one.

1. Not retryable: raise the original error.
2. `attempt` has reached `max_retries`: raise `RetriesExhausted` *from* the original error, so that the cause is not lost.
3. Otherwise sleep for the backoff time. Use `self.sleep`, never `time.sleep`.

`complete` calls the inner model in a loop, and calls `_wait` when it fails.

*Watch the count:* `max_retries=2` means three attempts. And do not sleep after the last one.

## Step 4: hints and deadlines

Extend `_wait`:

- If the server said how long to wait, wait at least that long.
- If the wait would end after `self.deadline` seconds from `started`, raise `RetriesExhausted` **now**. Sleeping for 90 seconds in order to fail afterwards helps nobody. Read the time from `self.clock()`.

## Step 5: streams

Write `stream`. Pass the text on as it arrives, and remember what has been delivered.

- Failure **before** any text: handle it as in `complete`.
- Failure **after** some text: raise `StreamInterrupted` with the partial text. Do not retry, because the caller has already shown it, and a second attempt would begin again with different words.

*Watch out:* do not collect the whole reply before yielding. The tests pass a stream that breaks after the first piece and expect that piece immediately.

## See it work

```bash
uv run python modules/01-llm-fundamentals/labs/lab03_resilient_client/starter.py
```

You should see five situations. For each, ask yourself whether the number of attempts is what you would want in production.

## If you are stuck

| Symptom | Likely cause |
|---|---|
| tests take many seconds | `time.sleep` instead of `self.sleep` |
| one call too many or too few | is `attempt` increased before or after `_wait`? |
| `__cause__` is `None` | `raise ... from error` is missing |
| streaming test hangs or repeats text | the retry loop does not `return` after success |

## Using it for real

The Anthropic and OpenAI SDKs already retry twice. Switch that off, or your attempts multiply:

```python
import anthropic
from aiprep import AnthropicLLM

inner = AnthropicLLM(client=anthropic.Anthropic(max_retries=0, timeout=30))
llm = ResilientLLM(inner, max_retries=4, deadline=60)
```

(This is a fragment: it needs a key, and your class.)

## Stretch goals

1. **Limit concurrency.** Add a semaphore so that at most N calls run at once. Then fire 50 at a model that returns 429 when more than 10 arrive together.
2. **Fall back.** After `RetriesExhausted`, try a second model. What must be true of your prompts for that to work?
3. **Errors inside a stream.** A provider can send an error after status 200. Find out what your SDK raises in that case, and whether `is_retryable` judges it correctly.
4. **Keep statistics.** Count attempts, retries and total waiting time per call. Which of these would you put an alert on?
