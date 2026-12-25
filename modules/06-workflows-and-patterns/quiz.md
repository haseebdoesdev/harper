# Module 06 quiz

Answer before you open the solution.

**1.** In one sentence, what separates a workflow from an agent?

<details><summary>Answer</summary>

Who decides the next step: in a workflow it is code written in advance, in an agent it is the model at run time.

</details>

**2.** A process has eight steps that each succeed 96% of the time, with no checks. Roughly how often does it all work? Name two ways to improve it.

<details><summary>Answer</summary>

0.96⁸ ≈ 72%. Reduce the number of steps (move some into code), make steps better with narrower prompts, or add a check with a retry so that failures are noticed. The last one usually helps most.

</details>

**3.** Why does the refund chain use "model reads, code decides, model writes"?

<details><summary>Answer</summary>

Models handle messy language well and exact rules badly. With the decision in code, it is testable, always the same, and cannot be changed by a persuasive ticket.

</details>

**4.** A gate rejects a draft. Why send the reason with the retry?

<details><summary>Answer</summary>

Without it the model sees the same prompt and tends to repeat the same mistake. The reason is new information.

</details>

**5.** Router A automates 95% of tickets at 90% accuracy. Router B automates 60% at 99%. Which is better?

<details><summary>Answer</summary>

It depends on the cost of a wrong route compared with a manual one. Per 100 tickets, A makes about 9.5 mistakes and sends 5 to people. B makes about 0.6 and sends 40. If a mistake costs more than roughly four manual tickets, B
wins.

</details>

**6.** You start 30 calls with `asyncio.gather`, and one raises an exception. What happens by default, and what would you rather have?

<details><summary>Answer</summary>

The exception is raised to you and the other results are lost, although they are still paid for. Use `return_exceptions=True` or catch errors inside each task, then retry or report the failed ones.

</details>

**7.** Voting with five copies of the same prompt gives no improvement. Give two possible explanations.

<details><summary>Answer</summary>

The votes are not independent, since the same model and prompt share the same mistakes. Or accuracy on these cases is below 50%, where majorities do not help. It is also possible that all votes agree every time, so there is nothing to combine.

</details>

**8.** What must code check in a plan written by a model, even if it matches the schema?

<details><summary>Answer</summary>

The number of tasks (at least one, at most your limit), unique ids, dependencies that exist, and no cycles.

</details>

**9.** In Lab 2, why does a task wait for its dependencies *before* taking a concurrency slot?

<details><summary>Answer</summary>

A task that holds a slot while waiting can block the very task it is waiting for. With few slots and dependent tasks listed first, everything stops: a deadlock.

</details>

**10.** Your evaluator loop scores drafts 3.0, 4.2, 3.8 and 3.9, then runs out of rounds. What is returned, and what else should the caller learn?

<details><summary>Answer</summary>

The second draft, which has the best score. The caller should also learn that the loop stopped at the round limit without passing, so it can send the draft for review and not publish it automatically.

</details>

**11.** When is "review your answer and correct any mistakes" likely to do harm?

<details><summary>Answer</summary>

On reasoning problems without new information. The request implies a mistake, and the model may change a correct answer. It helps when the evaluator has something the generator lacked, such as test results or a source document.

</details>

**12.** For each, name the pattern: (a) translate a manual with 200 independent pages, (b) find out why a server is slow, (c) decide whether a post breaks the rules, when missing one is serious, (d) write a market analysis on any topic a user types.

<details><summary>Answer</summary>

(a) Sectioning, with a shared glossary for each worker. (b) An agent loop with read-only tools, because each finding decides the next step. (c) Voting with an "any vote triggers" rule and human review. (d) Orchestrator-workers, since the sub-tasks depend on the topic.

</details>

Next: [Module 07: MCP](../07-mcp/README.md)
