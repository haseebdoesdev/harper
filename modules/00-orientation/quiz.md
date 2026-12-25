# Module 00 quiz

Write your answers down before you unfold ours.

**1. What makes a system an agent, and not a workflow?**

<details><summary>Answer</summary>

The model chooses the next step, in a loop, using tools. In a workflow the order of steps is fixed by code, even if
every step calls a model.

</details>

**2. A product manager shows you a demo that worked on five examples and wants to launch. What do you say?**

<details><summary>Answer</summary>

Five successes are weak evidence: a system that fails one time in five passes such a demo about a third of the time.
Agree on what counts as success, collect and label perhaps 100 to 200 real cases, and measure a pass rate first.

</details>

**3. Which would you *not* give to a language model: (a) summarizing a complaint, (b) computing an invoice total, (c)
extracting an invoice number from a scanned letter, (d) checking that a password has 12 characters?**

<details><summary>Answer</summary>

(b) and (d). Code does both exactly, instantly and for free. A good design for invoices lets the model extract the
amounts and lets code add them.

</details>

**4. Your chat app "remembers" what the user said a minute ago. The model API is stateless. How?**

<details><summary>Answer</summary>

The application stores the messages and sends the whole conversation with each request.

</details>

**5. The model replied with a call to `send_email`. Has an email been sent?**

<details><summary>Answer</summary>

No. The model only returned a request. Nothing happens until your code runs the function, so that is the place for
checks and approvals.

</details>

**6. A tool raises an exception. Why is it usually better to return the error to the model than to crash?**

<details><summary>Answer</summary>

The model can read the error and correct its arguments, try another way, or tell the user honestly. It works best if the
message says what would have been valid.

</details>

**7. An agent's first request has 1,500 input tokens and each step adds 500. How many input tokens does a six-step run
send?**

<details><summary>Answer</summary>

1,500 + 2,000 + 2,500 + 3,000 + 3,500 + 4,000 = 16,500. Each step sends the whole history again.

</details>

**8. You find an API key in a commit from last week. The repository is public. What do you do first?**

<details><summary>Answer</summary>

Revoke the key in the provider's console. Cleaning up the history can follow, but it does not make the key secret again.

</details>

**9. A lab prints `[offline] no model configured, replaying a scripted one`. What is real in that run, and what is not?**

<details><summary>Answer</summary>

Your code, the loop and the tools really run. The model's replies are prepared in advance, so the run proves that your
program handles those replies correctly. It says nothing about how a real model would respond.

</details>

**10. Why does every agent loop need a limit on the number of steps?**

<details><summary>Answer</summary>

Nothing guarantees that the model will stop. It can repeat a failing call forever, and each round costs money. A limit
turns an endless bill into an error that you can handle.

</details>

Next: [Module 01: LLM fundamentals](../01-llm-fundamentals/README.md)
