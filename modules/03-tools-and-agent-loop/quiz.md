# Module 03 quiz

Answer in your own words before you unfold each answer.

**1. In one sentence, what is the difference between a workflow and an agent?**

<details><summary>Answer</summary>

In a workflow your code decides which steps happen. In an agent the model decides, one step at a time,
based on the results so far.
</details>

**2. The model replies with a call to `send_email`. Has an email been sent?**

<details><summary>Answer</summary>

No. The model has only produced a structured request. Nothing happens until your code runs the function,
and your code may validate, refuse or ask for approval first.
</details>

**3. This request is rejected. Why?** The assistant turn contains calls `a`, `b` and `c`. The next message
contains results for `a` and `c`, because `b` timed out.

<details><summary>Answer</summary>

Every call needs exactly one result in the next message. Send an error result for `b` that describes the
timeout.
</details>

**4. Where do Anthropic and OpenAI differ in how they deliver a call's arguments, and what must your code do
about it?**

<details><summary>Answer</summary>

Anthropic delivers a parsed JSON object in `input`. OpenAI delivers a JSON-encoded string in `arguments`,
which you must decode, handling the case where it is not valid JSON.
</details>

**5. Your loop runs any tool calls it finds in a response, without looking at the stop reason. Describe a
harmful outcome.**

<details><summary>Answer</summary>

The response is cut off by the output limit in the middle of an argument. A tolerant parser completes the
JSON, and a truncated command runs: a file written with half its content, or a deletion with a shortened
path. Only run tools when the stop reason says that the model stopped to use them.
</details>

**6. An agent has 4,000 tokens of system prompt and tools, and each step adds 1,500 tokens. How many input
tokens does an 8-step run send, and what is the cheapest way to reduce the bill without changing
behaviour?**

<details><summary>Answer</summary>

8 × 4,000 + 1,500 × (0 + 1 + ... + 7) = 32,000 + 42,000 = 74,000 tokens. Prompt caching: every request starts
with the previous one, so most of those tokens can be billed at the much lower cached rate, provided that
you only append to the conversation.
</details>

**7. Rewrite this tool:** `def update(id, data): """Updates the thing."""`

<details><summary>Answer</summary>

There are many good answers. For example:

`def set_ticket_status(ticket_id: str, status: Literal["open", "waiting", "closed"]) -> str` with the
docstring *"Change a support ticket's status. Use after the customer confirms the problem is solved
(closed) or when you are waiting for their reply (waiting). ticket_id looks like T-1234; find it with
search_tickets. Returns the ticket's new status."*

The points: a specific name, typed and restricted parameters, when to use it, the ID format, and what
comes back.
</details>

**8. A tool raises `KeyError: 'eu-west'`. Improve the message and explain the principle.**

<details><summary>Answer</summary>

"No region 'eu-west'. Valid regions: eu-west-1, eu-central-1, us-east-1." An error is an instruction for the
model's next step, so it should say what was wrong and what would be right.
</details>

**9. Which of these belong in the conversation as a tool result: (a) "order not found", (b) an invalid model
API key, (c) one HTTP 503 from an internal service, (d) "this user may not issue refunds"?**

<details><summary>Answer</summary>

(a) and (d): the model can act on them, by searching differently or by telling the user. (b) must stop the
run, because only a person can fix it. (c) should first be retried in code, and reported to the model only if
it persists.
</details>

**10. An agent ends its run with "All 12 files have been migrated." How should your program decide whether
that is true?**

<details><summary>Answer</summary>

Check the world, not the claim: list the files and test for the new format, or run the test suite. If the
check fails, send the reason back to the agent and let it continue, with a limit on attempts.
</details>

**11. The agent calls `search("vpn setup")` six times in a row with no results. Why does this happen, and what
are two defences?**

<details><summary>Answer</summary>

Nothing new enters the context, and the repeated calls in the history make the same call more likely. Detect
identical calls and answer with a refusal that suggests changing approach, and have the tool return something
useful on failure, such as related topics that do exist. The step limit is the final backstop.
</details>

**12. In the ReAct text format, what is an "invented observation", and why is it not a problem with native tool
calling?**

<details><summary>Answer</summary>

The model writes the `Observation:` line itself, continuing the pattern, and then reasons from fiction. With
native tool calling, generation ends when the call is complete, and results come back in a separate message
that your code writes.
</details>
