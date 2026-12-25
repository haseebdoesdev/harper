# Module 12 quiz

Write your answers down before you unfold ours.

**1. An `async def` endpoint calls a model with a synchronous client. It works in your tests. What happens with
 twenty users?**

<details><summary>Answer</summary>

The call blocks the event loop, so the process does one model call at a time and nothing else. Requests wait in
line, health checks time out, and the platform may restart a server that is in fact healthy. Use the async client,
or `asyncio.to_thread`.

</details>

**2. Your agent fails after it has streamed three events. Why can you not return a 500, and what do you do?**

<details><summary>Answer</summary>

The status line with `200` was sent before the first event. Send an `error` event with a stable code. Clients must
also treat a stream that ends without an answer as a failure.

</details>

**3. Each model call has a 60-second timeout, and the agent may take 10 steps. How long can a user wait, and what
 is missing?**

<details><summary>Answer</summary>

At least ten minutes, and longer with tools and the SDK's retries. What is missing is a deadline for the whole run,
from which each call gets only the time that remains.

</details>

**4. The SDK makes up to 3 attempts, your wrapper 3, and the job queue 3. The provider goes down. What is the
 problem?**

<details><summary>Answer</summary>

Up to 27 calls for one request, at the moment when the provider can least cope. Retry in one layer, with backoff
and jitter, and use a circuit breaker for longer outages. (A job queue may still repeat a job much later. That is
recovery, but it should not stack on two other retry loops.)

</details>

**5. The agent sends an e-mail through a tool. The connection drops before the reply. How do you retry safely?**

<details><summary>Answer</summary>

With an idempotency key built from the intention, for example run id plus action, and the same on every attempt.
The receiver stores it together with the effect and recognises the repetition. A key made by the model, or a new
random one per attempt, protects against nothing.

</details>

**6. `usage.cached_input_tokens` is 0 on every step, although prompt caching is on. Name three possible causes.**

<details><summary>Answer</summary>

The prefix changes: a timestamp in the system prompt, tools or JSON keys in a varying order, or edited history. Or
the prompt is shorter than the provider's minimum. Or more time passes between calls than the cache lives.

</details>

**7. A colleague proposes a semantic cache for a support agent that answers questions about orders. What do you
 say?**

<details><summary>Answer</summary>

No, not for that. "Where is order A-17?" and "Where is order A-18?" are nearly identical as text and need different
answers, and one customer's answer must not reach another. It could work for a narrow set of public questions, with
a threshold tested on labelled pairs.

</details>

**8. Why does the gateway reserve the worst-case cost before the call, when it could record the real cost
 afterwards?**

<details><summary>Answer</summary>

Calls that start together would all see the same balance and all pass. The reservation makes the balance already
used visible to the others. Afterwards it is replaced by the real cost.

</details>

**9. A worker stalls for two minutes. Its lease was 60 seconds. Then it continues and reports success. What must
 happen?**

<details><summary>Answer</summary>

The queue rejects the report, because the job has a new lease token by now. The worker stops and touches nothing
more. Effects outside the queue that it has already caused need idempotency keys, since the token does not cover
them.

</details>

**10. In a durable handler you write `if datetime.now().weekday() == 4:` between two steps. What can go wrong?**

<details><summary>Answer</summary>

After a crash the handler runs from the top again. If it is Saturday by then, it takes a different branch, and the
saved steps no longer fit. Put everything that varies into a step, so that the replay sees the same value.

</details>

**11. Your container works locally. On the platform it never becomes healthy. What do you check first?**

<details><summary>Answer</summary>

Whether the server listens on `0.0.0.0` and not on `127.0.0.1`. Then whether it uses the port the platform expects,
whether the health path is right and needs no key, and whether the log shows that it stopped at start-up because
configuration is missing.

</details>

**12. After 200 conversations each, the canary resolves 89% and the stable version 92%. Your boss wants a decision
 today. What do you say?**

<details><summary>Answer</summary>

With 200 cases each, the 95% interval runs from about −9 to +3 percentage points. The data fit "clearly worse" and
"slightly better". Collect more cases, or roll back as a precaution, which costs little. Promoting it is the one
decision these numbers do not support.

</details>
