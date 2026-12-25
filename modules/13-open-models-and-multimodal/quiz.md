# Module 13 quiz

Answer from memory first, then open the solution.

**1. What is the difference between an open-weight and an open-source model, and when does it matter?**

<details><summary>Answer</summary>

Open weight means that you can download and run the parameters. Open source, by the OSI definition,
also requires the training code and enough information about the data to build an equivalent system. It
matters when you have to explain what the model was trained on, or reproduce it. The licence is a
separate question: read it in both cases.

</details>

**2. Estimate the memory for the weights of a 32B model at 16 bits and at 4.9 bits.**

<details><summary>Answer</summary>

32 x 16 / 8 = 64 GB, and 32 x 4.9 / 8 = 19.6 GB. Add the KV cache and overhead to both.

</details>

**3. A model has 40 layers, 8 key-value heads and a head dimension of 128. How much 16-bit KV cache do
20 concurrent users with 16,000-token contexts need?**

<details><summary>Answer</summary>

Per token: 2 x 40 x 8 x 128 x 2 bytes = 163,840 bytes. Times 16,000 tokens x 20 users = 52.4 GB. That
is more than the weights of many models.

</details>

**4. Why does quantizing a model often make it generate faster?**

<details><summary>Answer</summary>

Decoding one token at a time is limited by how fast the active weights can be read from memory. Fewer
bytes per weight means less to read per token.

</details>

**5. One weight in a tensor is 50 times larger than the rest. What happens to simple 4-bit quantization,
and what is the fix?**

<details><summary>Answer</summary>

The scale stretches to cover the outlier, and nearly all other weights round to zero. The fix is a
separate scale for each small group of weights, which costs a fraction of a bit per weight.

</details>

**6. For each problem, choose prompting, retrieval, fine-tuning or a stronger model: (a) answers cite last
year's prices, (b) a well-specified format is broken in 4% of a million daily calls, (c) nobody told the
model to reply in French, (d) it fails at a hard proof even with all the facts.**

<details><summary>Answer</summary>

(a) Retrieval. (b) Constrain the output with a schema first. If the failures are about style or judgement
rather than syntax, fine-tuning is a good fit. (c) Prompting. (d) A stronger model.

</details>

**7. You split 10,000 tickets at random into training and validation, and get excellent validation
scores. Why might production disappoint?**

<details><summary>Answer</summary>

The same customers, templates and duplicate questions are on both sides, so validation partly measures
memory. Remove duplicates, split by customer or by time, and check for overlap with the evaluation set.

</details>

**8. In LoRA, `B` starts at zero and `A` is random. Explain both choices.**

<details><summary>Answer</summary>

With `B` at zero, the adapter contributes nothing at first, so training starts from the working base
model. `A` must not be zero, because each matrix's gradient is multiplied by the other. If both were
zero, neither would ever change.

</details>

**9. What does QLoRA quantize, and what does it not?**

<details><summary>Answer</summary>

It stores the frozen base weights in 4 bits (NF4) and expands them block by block when they are used.
The trainable adapters, their gradients and the computation stay in 16 bits or more, because training
needs small updates that 4 bits cannot represent.

</details>

**10. When would you use DPO instead of more supervised fine-tuning?**

<details><summary>Answer</summary>

When people can reliably say which of two answers is better but cannot write the ideal one, or when you
have natural pairs, such as drafts and their corrections. Do supervised tuning first, since DPO adjusts
behaviour the model already has.

</details>

**11. A teammate wants to send every page of 50,000 PDFs to a vision model. What do you suggest?**

<details><summary>Answer</summary>

Route page by page. Pages with a clean text layer go to a free text extractor. Scans, charts and complex
tables go to OCR or a vision model. Measure accuracy on a sample for each route, and log which route was
used. Estimate the cost per page before running the full job.

</details>

**12. In a chained voice agent, what single change most reduces the time until the caller hears
something, and what else must you handle?**

<details><summary>Answer</summary>

Stream the reply and send each complete sentence to speech at once, instead of waiting for the whole
answer. You must also handle interruptions, recording only what the caller heard, and fill the silence
during slow tool calls.

</details>
