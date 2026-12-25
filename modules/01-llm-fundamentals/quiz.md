# Module 01 quiz

Write your answers down before you unfold ours.

**1. In one sentence: what does a language model compute?**

<details><summary>Answer</summary>

Given a sequence of tokens, a probability for every possible next token.

</details>

**2. A model invents a scientific paper, with authors and year. Why is this not a malfunction in the usual sense?**

<details><summary>Answer</summary>

The mechanism worked as always: it produced likely text, and that is what a citation looks like. Nothing in the process checks for truth. Supply sources and verify citations in code.

</details>

**3. The prompt has 8,000 tokens and the answer 400. Time to first token is 1.2 s, and speed is 50 tokens/s. How long does the reply take, and what is the best way to halve it?**

<details><summary>Answer</summary>

1.2 + 400/50 = 9.2 seconds. Eight of those are output, so ask for an answer about half as long, or use a faster model. Shortening the prompt affects only the 1.2 seconds.

</details>

**4. Encode `abab` with these merges, learned in this order: `(a, b) → X`, `(X, X) → Y`.**

<details><summary>Answer</summary>

`a b a b` → `X X` → `Y`. One token.

</details>

**5. Why does the same paragraph cost more in Hindi than in English on many models?**

<details><summary>Answer</summary>

The tokenizer's merges were learned from data with much more English, so Hindi text is cut into more, smaller tokens.

</details>

**6. What is the difference between the context window and `max_tokens`?**

<details><summary>Answer</summary>

The context window limits input and output together and is a property of the model. `max_tokens` limits only the output of this request, and you set it.

</details>

**7. A query scores 2, 2 and 2 against three keys. What are the attention weights? And if the third key is masked?**

<details><summary>Answer</summary>

⅓, ⅓, ⅓. With the mask, the third score becomes −∞, and the weights are ½, ½, 0.

</details>

**8. Why does prompt caching work only for an unchanged *beginning* of a prompt?**

<details><summary>Answer</summary>

Because of the causal mask, the keys and values of a token depend on it and on everything before it. A change makes all later ones invalid, and leaves the earlier ones valid.

</details>

**9. What does a KV cache save, and what does it cost?**

<details><summary>Answer</summary>

It saves recomputing the keys and values of all earlier tokens at every generated token. It costs memory in proportion to the length of the context, times layers, heads and head dimension.

</details>

**10. A reply has status 200 and stop reason `max_tokens`. Your program shows it to the user. What is wrong?**

<details><summary>Answer</summary>

The reply was cut off, so it is incomplete, perhaps misleadingly so. Treat it as a failure: raise the limit, ask for a shorter answer, or mark it as incomplete.

</details>

**11. You get a 429 with `retry-after: 12`. Your backoff function returns 0.8 seconds. How long do you wait?**

<details><summary>Answer</summary>

At least 12 seconds, unless that would go past your deadline. In that case, give up now instead of waiting first and failing afterwards.

</details>

**12. Model A costs $0.02 per attempt and succeeds 50% of the time. Model B costs $0.03 and succeeds 95% of the time. Failures are detected and retried. Which is cheaper?**

<details><summary>Answer</summary>

Expected cost per success is cost divided by success rate. A: 0.02 / 0.5 = $0.040. B: 0.03 / 0.95 ≈ $0.032. B is cheaper, and faster too.

</details>

Next: [Module 02: Prompt and context engineering](../02-prompt-and-context-engineering/README.md)
