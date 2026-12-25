# Module 02 quiz

Answer each question before opening the answer. Several have no single right answer. For those,
compare your reasoning.

**1.** This prompt runs 20,000 times a day. Name three problems with it.

```
Current time: 2026-12-24 14:03:22
You are the WORLD'S BEST support agent. NEVER make mistakes!!!
Extract the order number from this email: {email}
```

<details><summary>Answer</summary>

The time at the top changes the prefix on each call, so nothing after it can be cached. There is no
exit for emails without an order number, which invites an invented one. The email isn't delimited, so
its text can read as instructions. The second line is also dead weight: it contains no information
about the task.
</details>

**2.** Your prompt says "Reply in at most 30 words". Replies average 55. All four of your examples
are 50 to 60 words long. What is happening, and what is the lasting fix?

<details><summary>Answer</summary>

The examples contradict the rule, and the model follows the examples. Shorten them. To keep it from
happening again, add a unit test that runs your output checks on the examples in the prompt.
</details>

**3.** A classifier is right 75% of the time. A colleague suggests taking the majority of five
attempts. What do you need to know first?

<details><summary>Answer</summary>

Whether the errors are independent. Send some failing inputs several times. If the answers vary,
voting should help. If the model gives the same wrong answer every time, voting multiplies the cost by
five and changes nothing: look for a missing fact or a misleading rule.
</details>

**4.** What does constrained decoding guarantee, and what doesn't it?

<details><summary>Answer</summary>

It guarantees the form: a finished reply follows the schema. It doesn't guarantee that the values
are true, and it doesn't apply to a reply that was refused or cut off. It can also hide a problem: if
no valid option fits, the model has to choose one anyway.
</details>

**5.** Put these fields in a good order for a model that decides on insurance claims: `approved`,
`policy_clause_quote`, `explanation`, `claim_type`. Say why.

<details><summary>Answer</summary>

`claim_type`, `policy_clause_quote`, `explanation`, `approved`. Fields are generated in order, so
each one can build on those before it. The type narrows down which clause applies, the clause supports
the argument, and the argument leads to the decision. With `approved` first, everything after it is
justification. You should also check in code that the quote really is in the policy.
</details>

**6.** For each failure, say whether to retry, send to a person, or do something else:
(a) the date is `31/02/2026`; (b) the stop reason is `max_tokens`; (c) the quoted total isn't in the
document; (d) the line items don't add up to the printed total.

<details><summary>Answer</summary>

(a) Retry once with the error: it is a form problem. If it persists, the document may contain that
impossible date, which is for a person to look at.
(b) Raise the limit or split the document. The same request would be cut off again.
(c) A person, or a fresh attempt by a stronger model. Don't feed the complaint back in a loop until
it passes.
(d) A person. The model may have been right and the invoice wrong.
</details>

**7.** An agent's context starts at 5,000 tokens and grows by 2,000 per step. How many input tokens
are sent in total over 10 steps, and over 20? What does that tell you?

<details><summary>Answer</summary>

Ten steps: 10 × 5,000 + 2,000 × (0 + 1 + … + 9) = 50,000 + 90,000 = 140,000. Twenty steps:
100,000 + 2,000 × 190 = 480,000. Twice the steps cost 3.4 times as much, heading towards 4 times as
the growing part dominates. Shortening long runs, and caching, matter more than trimming the system
prompt.
</details>

**8.** Your model has a million-token window and your 300 documents fit into it. Give two reasons to
select documents anyway, and one situation in which you wouldn't bother.

<details><summary>Answer</summary>

Any two of: you pay for all of it and wait for it to be processed; accuracy tends to fall as input
grows, above all when there are passages that are similar but wrong; outdated versions contradict
current ones. You might not bother if the material is small, or if many questions share the same
cached prefix, or in a one-off analysis that genuinely needs every document.
</details>

**9.** An agent gave a wrong answer at step 25. What do you do first, and which experiment separates
a model problem from a context problem?

<details><summary>Answer</summary>

Dump the exact context for that step and read it from the top. Check whether the needed fact is
there, whether something contradicts it, and whether an earlier wrong conclusion is being treated as
fact. Then rerun the step with a minimal, hand-made context that includes the fact. If that works, fix
the context. If not, look at the instructions or the model.
</details>

**10.** Prompt B fixes 5 cases that A got wrong, and breaks 3 that A got right. B's score is higher.
Is B better?

<details><summary>Answer</summary>

There's no good evidence of it. With equally good prompts, a split at least as uneven as 5 to 3
happens about 73% of the time. Look at the 3 broken cases, as they may show a real regression, then
collect more cases.
</details>

**11.** What are training, validation and test examples each for when you optimize a prompt
automatically? What happens if you use one set for all three?

<details><summary>Answer</summary>

Training failures are shown to the optimizer. The validation score decides which candidates to keep.
The test set gives one final estimate. With a single set, the optimizer can write rules for the exact
examples it is scored on, so the score climbs and says nothing about new inputs.
</details>

**12.** On Friday a customer complains about an answer from Tuesday. List what you need in your logs
to reproduce it.

<details><summary>Answer</summary>

The prompt version, exact model name and settings, tool definitions and schema version, the assembled
context (or the inputs and data versions needed to rebuild it), and the reply with its stop reason.
Even then, a rerun may differ, since generation can vary. That is why you store the reply itself. Mind
the privacy rules for whatever you keep.
</details>
