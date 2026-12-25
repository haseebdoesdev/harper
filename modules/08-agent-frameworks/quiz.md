# Module 08 quiz

Answer before you open. If you miss more than three, revisit the lesson named in the answer.

**1.** Name the two layers of an agent framework that are hardest to write well yourself.

<details><summary>Answer</summary>

State and durability (saving, pausing, resuming), and to a lesser degree observability. The loop and tool schemas are the easy
parts. (Lesson 1)
</details>

**2.** A framework offers an approval hook that must return `True` or `False` immediately. Your approvals take a day. What goes wrong?

<details><summary>Answer</summary>

The process has to wait, holding memory and a connection, and a deploy or crash loses the run. You need a run that ends with a pending
request and can be resumed from stored state. (Lessons 1 and 5)
</details>

**3.** Your `issue_refund(amount: float)` tool in the OpenAI Agents SDK asks for approval even on $59. Your rule is `amount > 100`. Why?

<details><summary>Answer</summary>

The model sent the integer `59`, validation converted it to `59.0`, and the SDK requires approval when the validated arguments differ from
those your rule saw. Use `int | float`. (Lesson 2)
</details>

**4.** What is the difference between a handoff and an agent used as a tool?

<details><summary>Answer</summary>

After a handoff the new agent owns the conversation and answers the user. An agent used as a tool receives a specific input, returns a result, and
the caller stays in charge. (Lesson 2)
</details>

**5.** Your input guardrail is meant to stop personal data from reaching the model provider. Which default do you have to change?

<details><summary>Answer</summary>

Guardrails run in parallel with the first model call. Set `run_in_parallel=False`. Also consider tracing, which is on by default. (Lesson 2)
</details>

**6.** In LangGraph, why does code before `interrupt()` run twice?

<details><summary>Answer</summary>

A half-executed Python function cannot be saved. On resume the node starts from its first line, and `interrupt()` returns the answer instead of
stopping. Put side effects in an earlier node. (Lesson 3)
</details>

**7.** Does a checkpointer guarantee that a payment node runs exactly once?

<details><summary>Answer</summary>

No. The process can die after paying and before the checkpoint is written. It guarantees at least once, so the node must be idempotent: check the
ledger or send an idempotency key. (Lesson 3)
</details>

**8.** Two parallel LangGraph nodes update the same key. What are your options?

<details><summary>Answer</summary>

Give the key a reducer (such as `operator.add`), or have the nodes write different keys and merge them in a later node. Without either you get
`InvalidUpdateError`. (Lesson 3)
</details>

**9.** The same CrewAI crew sends different prompts to two models. How is that possible?

<details><summary>Answer</summary>

With native tool calling it uses that; without, it falls back to a ReAct text format with extra instructions. Compare the logged messages before you
compare the models. (Lesson 4)
</details>

**10.** In Pydantic AI, when do you raise `ModelRetry` and when do you return an error text?

<details><summary>Answer</summary>

Raise it when a different attempt could succeed, such as a mistyped id. Return text when the answer is simply no, such as an expired return window.
(Lesson 5)
</details>

**11.** `allowed_tools=["mcp__desk__get_order"]` is set in the Claude Agent SDK. Can the agent use other tools?

<details><summary>Answer</summary>

Yes, possibly: the list means "without asking", not "only these". Other available tools go through the permission flow. Restrict availability with `tools`.
(Lesson 5)
</details>

**12.** You are replacing framework A with B. What do you do with conversations in progress, and why?

<details><summary>Answer</summary>

Let them finish on A and start new ones on B. Their stored state is in A's format and may include pending approvals; translating it risks losing or
repeating actions. (Lesson 6)
</details>

**Next:** [Module 09: multi-agent systems](../09-multi-agent-systems/README.md)
