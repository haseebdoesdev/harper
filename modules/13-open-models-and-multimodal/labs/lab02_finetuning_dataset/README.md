# Lab 02: Build a fine-tuning dataset

Eighteen raw support tickets go in. Out come two JSONL files that a trainer can load, with the
personal data removed, the duplicates gone, no overlap with your evaluation set, and a written
reason for every ticket that was dropped.

**Before you start:** [When to fine-tune](../../lessons/03-when-to-fine-tune.md).
**Time:** 2 hours.

Most failed fine-tunes are data failures. This lab builds the pipeline that catches them, stage by
stage, in the order that keeps it cheap.

```mermaid
flowchart LR
  raw[raw tickets] --> f[filter] --> p[scrub PII] --> d[deduplicate] --> c[remove eval overlap]
  c --> g[model review] --> s[split by customer] --> t[train.jsonl]
  s --> v[validation.jsonl]
```

Edit `starter.py`, then run the tests:

```bash
uv run pytest modules/13-open-models-and-multimodal/labs/lab02_finetuning_dataset
```

## Step 1: filter

Return the first reason that applies, checked in this order: `"empty question"`,
`"answer too short"`, `"low rating"`. Returning a reason instead of `False` is what lets step 9
print a report.

## Step 2: scrub personal data

Replace emails with `[EMAIL]`, payment cards with `[CARD]` and international phone numbers with
`[PHONE]`. A fine-tuned model can repeat its training data to a stranger, and you cannot delete
one record from trained weights.

Typed placeholders are better than deletion: "I will write to [EMAIL]" teaches a sensible sentence,
"I will write to" does not.

Cards are 13 to 19 digits, and so are many order numbers. Use the supplied `passes_luhn` checksum
to tell them apart.

**It works when** `Order 1234567890123456` survives and `4242 4242 4242 4242` does not.

## Step 3: near duplicates

If 200 customers ask how to reset a password, the model sees that answer 200 times and learns it at
the expense of everything else. Compare questions with `similarity` (shared words over distinct
words) and keep one per group: the highest rated, or the earliest on a tie. Return survivors in
their original order.

This compares every pair, which is fine for thousands of rows. For millions, look up MinHash.

## Step 4: contamination

Drop anything that resembles a question in the evaluation set. Skip this and your evaluation
measures memory. `eval_questions` may be an iterator, which can only be read once.

Now look closely at the data. Ticket `t006` asks "Do you offer refunds on annual plans?" and the
evaluation set asks "How can I get a refund on an annual plan?". Your word-overlap check lets it
through. Lexical checks catch copies, not paraphrases. Stretch goal 1 fixes this.

## Step 5: split by customer

A random split puts one customer's tickets on both sides, so validation rewards remembering that
customer. Hash the customer id to a number in [0, 1) and compare it with the fraction. Use
`hashlib`: Python's built-in `hash()` of a string changes on every run.

Because the side depends only on the id, adding tickets next month never moves a customer from
training to validation. The price is that the fraction is approximate, and very rough on small
data. Here 5 of 13 land in validation.

## Step 6: the training format

Return the conversational prompt-completion shape that TRL's `SFTTrainer` accepts: `prompt` holds
the system and user messages, `completion` the assistant message. Use the same system prompt here
and in production. A model trained under one prompt and served under another loses part of what you
paid for.

## Step 7: the loss mask

Trainers do this for you. Do it once by hand, because getting it wrong is invisible: training runs,
the loss falls, and the model learns to write customer questions. For each token, the label is the
token itself if the model should learn to produce it, and `-100` if not.

```text
tokens  <|user|>  hi    there  <|end|>  <|assistant|>  hello  you  <|end|>
labels  -100      -100  -100   -100     -100           hello  you  <|end|>
```

The closing `<|end|>` is trained on. Leave it out and the model never learns to stop.

## Step 8: model review

Ask a model whether each answer has the right tone and really answers the question. Use
`llm.parse(..., Grade)` and require both checks. Let `LLMError` propagate: a reviewer you cannot
read is not an approval.

## Step 9: put it together

Run the stages in the order of the diagram and count every drop. The review goes last among the
filters because it is the only stage that costs money, and it must only ever see scrubbed text.

Run your file:

```text
18 tickets -> 8 train, 5 validation
  dropped 2: near duplicate
  dropped 1: answer too short
  dropped 1: empty question
  dropped 1: in evaluation set

scrubbed: My invoice for March is wrong. Reach me at [EMAIL] or [PHONE].

first example: 54 tokens, 24 of them trained on
```

Thirteen examples prove the pipeline, not a model. Real fine-tunes start in the hundreds.

## Stretch goals

1. Catch the `t006` paraphrase with embeddings and a cosine threshold. `HashEmbedder` only sees
   spelling. Compare it with a semantic model such as `OpenAIEmbedder`.
2. Regular expressions miss names and postal addresses. Add a model-based scrubber and measure how
   many it finds that the patterns do not.
3. Generate three paraphrases of each training question with a larger model, then run them through
   the same stages. Check that provider's terms before training on its output.
4. Add a hash of the final files to the report, so that a trained model can name its dataset.
