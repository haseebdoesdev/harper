# Module 09 quiz

Answer before you open. If you miss more than three, revisit the lesson named in the answer.

**1.** Complete the sentence: splitting an agent is a way to split a ______. What does that say about "expert" agents?

<details><summary>Answer</summary>

Context window. A new title adds no knowledge. An agent is a specialist only through different instructions, tools, or material. (Lesson 1)
</details>

**2.** Why does research parallelise well and coding poorly?

<details><summary>Answer</summary>

Researchers read, and their facts add up. Coders make decisions that must fit together, and agents working separately make conflicting ones. (Lesson 1)
</details>

**3.** What must a fair single-agent baseline have?

<details><summary>Answer</summary>

The same model, all the tools, a well-tuned prompt and a comparable token budget. (Lessons 1 and 5)
</details>

**4.** A customer wants to talk about a bill, and then about a broken router. Supervisor or handoff?

<details><summary>Answer</summary>

Handoff: the specialist takes over the conversation and speaks to the customer directly. A supervisor would pay for an extra model on every message only to relay answers. (Lesson 2)
</details>

**5.** In a pipeline, the final letter is polite but ignores that the customer has complained three times. Where do you look?

<details><summary>Answer</summary>

At the types between stages. If the extraction schema has no field for earlier complaints, later stages cannot know. (Lesson 2)
</details>

**6.** Name the four parts of a good brief.

<details><summary>Answer</summary>

The objective with every needed fact, the output format, the boundaries (what others are doing), and which worker or tools to use. (Lesson 3)
</details>

**7.** Two agents read a plan, think, and save it. One change disappears with no error. What is this called, and what is the simplest fix?

<details><summary>Answer</summary>

A lost update. Simplest: let only one agent write. Otherwise write only your own keys, append, or check versions. (Lesson 3)
</details>

**8.** Why remove provider-specific reasoning blocks from the history when you switch agents?

<details><summary>Answer</summary>

They are tied to the system prompt and tools that produced them, and both change. Replaying them may fail or be ignored. Keep text, tool calls and results. (Lesson 3)
</details>

**9.** An A2A task returns `TASK_STATE_INPUT_REQUIRED`. What do you send?

<details><summary>Answer</summary>

A new message with the same `taskId` and `contextId`, containing the answer to the question in `status.message`. (Lesson 4)
</details>

**10.** You forget the `A2A-Version` header. What does a 1.0 server assume?

<details><summary>Answer</summary>

Version 0.3. A server that supports only 1.0 answers with error `-32009`. (Lesson 4)
</details>

**11.** When does debate beat voting?

<details><summary>Answer</summary>

When solvers can recognise a correct argument, as in arithmetic or code. With independent errors voting is as good or better and far cheaper; with shared errors neither helps much. (Lesson 5)
</details>

**12.** A worker failed after using 8,000 tokens. The lead reassigned the job and it succeeded. What should your cost report and your delegation budget show?

<details><summary>Answer</summary>

Both attempts. The failed tokens were spent, and the failed attempt counts against the budget, or a permanently failing worker could be retried forever. (Lesson 5 and Lab 01)
</details>

**Next:** [Module 10: evals and observability](../10-evals-and-observability/README.md)
