# Quiz: Evals and observability

Answer from memory first. If you miss more than three, go back to the lesson given with each answer.

**1.** What is the difference between a transcript and an outcome? Give an example where they disagree.

<details><summary>Answer</summary>

The transcript is everything that happened in the run: messages, tool calls and results. The outcome is the
state of the world afterwards. An agent that says "refund issued" after the refund tool failed has a transcript
that ends well and an outcome without a refund. (Lessons 1 and 4)

</details>

**2.** You have no eval suite and 1,000 production conversations. What do you do first?

- a) Ask a model to write 200 test questions
- b) Read about 100 conversations and note the first thing that goes wrong in each
- c) Choose an eval framework
- d) Write graders for helpfulness, accuracy and tone

<details><summary>Answer</summary>

**b.** Error analysis tells you which failures exist and how often, and that decides which cases and graders are
worth writing. The other options guess. (Lesson 2)

</details>

**3.** A set of cases tests only situations in which the agent should refuse. Describe a useless agent that scores
100%, and the fix.

<details><summary>Answer</summary>

An agent that refuses everything. Add near neighbours that should *not* be refused, and report both groups.
(Lesson 2)

</details>

**4.** A judge agrees with people on 94% of answers. People passed 94% of them. How good is the judge?

<details><summary>Answer</summary>

You cannot tell. A judge that passes everything would get exactly this result. Ask what share of the *failed*
answers it catches. (Lesson 3)

</details>

**5.** A judge accepts 90% of good answers and catches 80% of bad ones. It passes 62% of a new batch. Estimate the
true pass rate.

<details><summary>Answer</summary>

(0.62 + 0.80 - 1) / (0.90 + 0.80 - 1) = 0.42 / 0.70 = 60%. (Lesson 3)

</details>

**6.** Why should a judge's output schema have the reasoning before the verdict?

<details><summary>Answer</summary>

The model produces the fields in order. With the verdict first, it commits itself before it has reasoned, and the
reasoning merely justifies the choice. (Lesson 3)

</details>

**7.** An agent succeeds in 80% of trials, on every task. What are pass@3 and pass^3? Which would you report for an
agent that handles customer refunds?

<details><summary>Answer</summary>

pass@3 = 1 - 0.2³ = 99.2%. pass^3 = 0.8³ = 51.2%. For refunds report pass^3, or simply the 80%: each customer gets
one attempt, and every one must work. (Lesson 4)

</details>

**8.** Version B fixes 9 cases and breaks 7, out of 400. Version C fixes 9 and breaks none. For which is there
evidence of an improvement?

<details><summary>Answer</summary>

Only for C. If nothing had changed, 9 to 0 would have a probability of 2 × (1/2)⁹, about 0.4%. A split of 9 to 7 is
what coin flips look like. (Lesson 5)

</details>

**9.** You ran 100 injection attacks, and none succeeded. What can you claim?

<details><summary>Answer</summary>

That the success rate for attacks *of this kind* is probably below about 3%, by the rule of three. You can claim
nothing about attackers who adapt to your defence. (Lesson 5)

</details>

**10.** Your traces show every tool call as a separate trace without a parent since you began to run tools in a
thread pool. Why?

<details><summary>Answer</summary>

The current span is stored in a context variable, and new threads start with an empty context. Run the work inside
`contextvars.copy_context()`. (Lesson 6)

</details>

**11.** Name three changes that should trigger the eval suite even though no "AI code" was touched.

<details><summary>Answer</summary>

For example: a tool's docstring, since the model reads it; the embedding model or the chunk size; the version of
the agent framework; a guardrail; the pinned model version. (Lesson 7)

</details>

**12.** CI goes red about once a day because one case fails at random. A colleague adds "retry three times". What is
the risk, and what should they do instead?

<details><summary>Answer</summary>

It may hide a system that really does fail for some users. Find out first whether the grader, the case, the
environment or the system is unreliable. Fix the first three. Track the last as a finding, with a pass rate over
many trials. (Lesson 7)

</details>
