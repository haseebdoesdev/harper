# 3. When to fine-tune

## The problem

A team has a support assistant. Sometimes it is too wordy, sometimes it gets the refund policy wrong,
and it costs more than they would like. Someone says: "We should fine-tune a model on our tickets."

That sentence contains three different problems, and fine-tuning is the right answer to perhaps one
and a half of them. This lesson gives you a way to tell which, and shows what a fine-tune really
involves, so that you can say yes or no with reasons.

## What fine-tuning does

A model's weights are set by training: show it text, measure how surprised it was by each next token,
and nudge the weights to be less surprised. **Fine-tuning** continues that process on a small set of
your own examples. **Supervised fine-tuning** (SFT) uses pairs of inputs and the outputs you wanted.

The effect is to shift the model's *habits*. After enough examples of three-sentence replies, a
three-sentence reply becomes the most natural thing for it to write, without being asked.

It is much worse at installing *facts*. A policy mentioned in 40 training examples competes with
everything the model saw in trillions of tokens. The model may learn to sound sure about your refund
policy without learning the policy. And the facts are frozen: when the policy changes from 30 to 14
days, you have to retrain, and you cannot point to the weight that says 30.

> Fine-tune for form. Retrieve for facts.

This is a guide rather than a law. Extensive training can add knowledge. But it is the right first
assumption.

## Diagnose before you treat

Ask what an expert human would need to do the task:

| The model fails because | Symptom | Treatment |
|---|---|---|
| It was not told | Output is reasonable but not what you wanted | Better prompt, examples ([module 02](../../02-prompt-and-context-engineering/README.md)) |
| It does not know | Invents facts, outdated answers | Retrieval ([module 04](../../04-rag-and-vector-search/README.md)) |
| It cannot look or act | "I can't access that" | Tools ([module 03](../../03-tools-and-agent-loop/README.md)) |
| It cannot hold to a pattern | Understands the rules, breaks them 5% of the time | **Fine-tune** |
| It is too slow or costly at a narrow task | Quality is fine, the bill is not | Smaller model, then **fine-tune or distil** it |
| It is not capable enough | Fails even with perfect context | Stronger model |

Back to the team. Wordiness is a pattern: try the prompt first, then fine-tuning. The wrong policy is
missing knowledge: retrieval. The cost may justify a small fine-tuned model, *after* the first two are
fixed.

### The ladder

Climb in order and stop when your evaluation passes:

```mermaid
flowchart TD
  E[Write an evaluation set] --> P[Improve the prompt]
  P --> F[Add examples to the prompt]
  F --> R[Add retrieval or tools]
  R --> M[Try a stronger model]
  M --> Q{Still failing, or too slow or costly?}
  Q -- no --> S[Ship it]
  Q -- yes --> T[Fine-tune]
```

Each step is cheaper to undo than the next. A prompt change takes minutes. A fine-tune takes days, and
you own the result: the dataset, the training code, the serving, and doing it all again when the base
model is replaced.

The first box is not optional. Without an evaluation set you cannot tell whether training helped, and
"it feels better" is how teams end up running a worse model at greater cost.

## Good and bad candidates

**Good:** strict house style or tone. Classification into your own 60 categories. Extraction into one
fixed format at high volume. Reliable calls to your own set of tools. A small model for one job that
currently needs a large one. A language or notation the base model handles poorly.

**Bad:** facts that change. Anything that needs citations. Tasks where you have 20 examples. Tasks
nobody can define well enough to grade. General intelligence. And permissions: a fine-tuned model
cannot keep a secret from one user that it learned from another.

## What does it cost?

Suppose a hosted model with a long prompt full of instructions and examples does the job, and a small
fine-tuned one would do it without the long prompt. All numbers here are assumptions to replace with
your own:

```python
requests = 1_000_000  # a month
# Hosted: 3,000 prompt tokens and 150 output tokens, at $2 and $10 per million tokens.
hosted = requests * (3_000 * 2 + 150 * 10) / 1e6
# Tuned: one always-on GPU server, plus a share of an engineer.
server, engineer = 1_460, 3_000
tuned = server + engineer
build = 25_000  # collecting data, training, evaluating

print(f"hosted ${hosted:,.0f} a month, tuned ${tuned:,.0f} a month")
print(f"build cost recovered in {build / (hosted - tuned):.0f} months")

at_100k = hosted / 10
print(f"at 100,000 requests: hosted ${at_100k:,.0f}, tuned still ${tuned:,.0f}")
```

```text
hosted $7,500 a month, tuned $4,460 a month
build cost recovered in 8 months
at 100,000 requests: hosted $750, tuned still $4,460
```

At a million requests a month it pays back slowly. At a hundred thousand it never does. Note also
what the calculation leaves out: prompt caching would cut the hosted price sharply, and within eight
months a cheaper hosted model may appear. The larger cost of tuning is often that you stop benefiting
from other people's progress.

## Where you can do it

The market has shifted, so check before you plan:

- **OpenAI** closed its self-serve fine-tuning API on December 15, 2026. Existing tuned models can
  still be used until their base models are shut down. Many tutorials still describe the old
  service.
- **Amazon Bedrock** offers supervised fine-tuning, reinforcement fine-tuning and distillation for
  selected models.
- **Open models** can be tuned anywhere with a GPU, using the tools in
  [the next lesson](04-lora-and-qlora.md). You own the resulting weights.

The OpenAI closure is a useful lesson in itself. If a tuned model is central to your product, ask who
can switch it off.

## The dataset is the project

The training run is the easy part. Most of the work, and nearly all of the quality, is in the data.

### How much?

There is no fixed number, but these are sensible starting points: 50 to 100 excellent examples to see
whether the idea moves at all, several hundred to a few thousand for a narrow task, more for breadth.
Quality dominates. The model copies what you show it, including typos, false promises, and the one
agent who always writes "idk".

To find out whether more data would help, train on a quarter, half and all of what you have. If the
validation score is still climbing at the end, collect more. If it is flat, more of the same will not
help, so look at the failures.

### What an example looks like

TRL, the training library used in the next lesson, accepts this conversational form:

```json
{
  "prompt": [
    {"role": "system", "content": "You are the support assistant for Ledgerly."},
    {"role": "user", "content": "How do I export my data as CSV?"}
  ],
  "completion": [
    {"role": "assistant", "content": "Open Reports, select the dates, then Export and pick CSV."}
  ]
}
```

Only the completion should contribute to the loss. You want the model to learn to *answer* customers,
not to write their questions. Trainers do this with a **loss mask**: prompt tokens get the label
`-100`, which means "ignore". With this format TRL masks the prompt by default. With other formats it
may train on everything, so check.

For agents, examples include the tool definitions, the calls and the results. Include cases where the
right move is *no* tool call. Otherwise you teach the model that every message deserves one.

### The six ways datasets go bad

1. **Leakage.** The same customer, document or template appears in both training and validation, and
   the score measures memory. Split by group, never by row.
2. **Contamination.** Evaluation questions, or close paraphrases, appear in the training data.
3. **Duplicates.** One frequent question teaches one answer 200 times.
4. **Personal data.** Models can repeat training text word for word. Scrub before training, because
   nothing can be deleted from the weights afterwards.
5. **A mismatched prompt.** You train with one system prompt or template and serve with another.
6. **Narrowness.** You only train on easy, happy cases, and the model forgets how to refuse, ask a
   question or say it does not know.

[Lab 02](../labs/lab02_finetuning_dataset/README.md) builds a pipeline that handles each of the first
five, and counts everything it drops.

### Synthetic data

You can ask a strong model to write or improve examples. It works well and it is widespread, with
three cautions. The data inherits the teacher's mistakes and its style. It tends to be less varied
than real users, who misspell, ramble and paste screenshots. And some providers' terms restrict using
their outputs to train other models, so read them. Mix in real examples, and keep the *evaluation* set
real.

## Reading a training run

Training passes over the data several times (each pass is an **epoch**) and reports a **loss**: how
surprised the model still is. You watch two curves:

```text
epoch   training loss   validation loss
1       1.20            1.25
2       0.85            0.98
3       0.60            0.91      <- best
4       0.35            1.02      <- memorising
5       0.15            1.30
```

These figures are illustrative, but the shape is typical. Training loss always falls. Validation loss
falls, then rises when the model starts to memorise. Keep the checkpoint at the turn.

Loss is not the goal, though. A lower loss means the model's text looks more like your examples. Run
your task evaluation on the final candidates, against the **untuned model with your best prompt**, not
against the untuned model with no prompt. The second comparison is easy to win and tells you nothing.

Also run a small set of general tests. Heavy tuning on a narrow task can damage other abilities
(**catastrophic forgetting**), including safety behaviour. A model tuned on harmless data may refuse
less than before, so repeat your red-team suite from
[module 11](../../11-safety-and-security/README.md) after every fine-tune.

## Check yourself

1. Legal wants the assistant to quote the current contract terms exactly, with a link. Fine-tune?
2. Validation accuracy is 97%, production accuracy is 70%. You split the data randomly by row. What
   probably happened?
3. A fine-tuned 8B model matches your hosted model on quality. Name two costs that are not on the
   GPU invoice.
4. Why is the loss computed only on the completion?

<details>
<summary>Answers</summary>

1. No. Exact wording, freshness and citations all call for retrieval. Fine-tuning would produce text
   that resembles a contract.
2. Leakage. The same customers or templates were on both sides, so validation rewarded memory. Split
   by customer, or by time.
3. For example: engineering time to maintain and retrain, monitoring and on-call, collecting data,
   repeating safety tests, and missing out on newer hosted models.
4. You want the model to get better at producing answers given a prompt. Training on the prompt spends
   capacity on imitating users, and can teach the model to write their turns too.

</details>

## Next

Do [lab 02: build a fine-tuning dataset](../labs/lab02_finetuning_dataset/README.md), then read
[LoRA and QLoRA](04-lora-and-qlora.md).

## Further reading

- [TRL: SFT Trainer](https://huggingface.co/docs/trl/main/en/sft_trainer), including dataset formats and masking
- [Amazon Bedrock: customize your model](https://docs.aws.amazon.com/bedrock/latest/userguide/custom-models.html)
- [OpenAI: fine-tuning guide](https://developers.openai.com/api/docs/guides/fine-tuning), with the shutdown notice
