# 5. Preference tuning and distillation

## The problem

Supervised fine-tuning teaches by imitation: here is a good answer, write ones like it. Two situations
do not fit.

**You can judge but not demonstrate.** Ask five people to write the ideal reply to an angry customer
and you get five different replies. Show them two replies and they mostly agree on which is better.
**Preference tuning** learns from those comparisons.

**You already have a model that does it well, but it is too big.** The demonstrations are free: ask
the large model. **Distillation** trains a small model to copy it.

## Preference tuning

### From RLHF to DPO

The classic method is reinforcement learning from human feedback (**RLHF**):

1. Collect pairs of answers with a human vote on each.
2. Train a **reward model** that predicts the votes.
3. Let the language model generate, score its answers with the reward model, and use reinforcement
   learning to increase the score, while staying close to the original model.

It works, and it is a lot of machinery: up to four models in memory and an optimisation that is easy
to destabilise. In 2023, *Direct Preference Optimization* (**DPO**) showed that for a common form of
this objective, you can skip the reward model and the reinforcement learning. The preference pairs
train the language model directly, with a loss that looks like classification.

### The mechanism

Each training row has a prompt, a **chosen** answer and a **rejected** one:

```json
{
  "prompt": [{"role": "user", "content": "Can I get a refund?"}],
  "chosen": [{"role": "assistant", "content": "Yes, within 30 days of purchase."}],
  "rejected": [{"role": "assistant", "content": "Yes!!! Totally!"}]
}
```

DPO keeps a frozen copy of the starting model, the **reference**. For each answer it asks: how much
more likely has the trained model made this than the reference did? Then:

> margin = beta x (gain of the chosen answer - gain of the rejected answer)
>
> loss = -log(sigmoid(margin))

The loss falls as the chosen answer gains on the rejected one *relative to the reference*. As the
margin grows, the push fades. A larger `beta` makes the push fade sooner, which keeps the model
closer to the reference.

You can watch this happen on a "model" that is nothing but a probability for each of four answers:

```python
import numpy as np

answers = ["Yes, within 30 days.", "Yes!!! Totally!", "I cannot help.", "Purple."]
reference = np.log([0.30, 0.50, 0.15, 0.05])  # after supervised fine-tuning
chosen, rejected, beta = 0, 1, 0.1


def log_softmax(z):
    return z - np.log(np.exp(z).sum())


logits = reference.copy()
print("answers:", answers)
for step in range(41):
    logp = log_softmax(logits)
    gain = logp - reference
    margin = beta * (gain[chosen] - gain[rejected])
    if step % 10 == 0:
        probs = "  ".join(f"{p:.2f}" for p in np.exp(logp))
        print(f"step {step:>2}  loss {np.log1p(np.exp(-margin)):.3f}  {probs}")
    push = beta / (1 + np.exp(margin))  # the gradient of the loss
    logits[chosen] += push
    logits[rejected] -= push
```

```text
answers: ['Yes, within 30 days.', 'Yes!!! Totally!', 'I cannot help.', 'Purple.']
step  0  loss 0.693  0.30  0.50  0.15  0.05
step 10  loss 0.645  0.49  0.31  0.15  0.05
step 20  loss 0.602  0.66  0.16  0.13  0.04
step 30  loss 0.563  0.79  0.08  0.10  0.03
step 40  loss 0.528  0.87  0.04  0.07  0.02
```

Three things to notice:

- The loss starts at 0.693, which is `ln 2`: before training, the margin is zero and the comparison
  is a coin toss. Real DPO runs start at the same number. Our test run of the script below printed
  exactly `0.6931`. If yours does not, something is wrong.
- The rejected answer's probability collapses.
- "I cannot help." was never mentioned, yet it moved too. In a real model the effect on answers you
  did not compare is larger and less predictable. The TRL documentation notes that DPO in practice
  often works by suppressing rejected answers more than by raising chosen ones.

### The code

This has the same shape as the supervised script. We ran it for two steps on a CPU with
`use_cpu=True` and a few copies of the pair above, using TRL 1.20.0. As in the last lesson, real training needs a GPU:

```python
# dpo_train.py
from datasets import load_dataset
from peft import LoraConfig
from trl import DPOConfig, DPOTrainer

trainer = DPOTrainer(
    model="Qwen/Qwen3-0.6B",
    train_dataset=load_dataset("json", data_files="pairs.jsonl", split="train"),
    peft_config=LoraConfig(target_modules="all-linear", task_type="CAUSAL_LM"),
    args=DPOConfig(output_dir="dpo-adapter", learning_rate=1e-5, beta=0.1),
)
trainer.train()
```

Do SFT first, then DPO on the result, with a learning rate around ten times lower. DPO adjusts
behaviour the model already has. It cannot prefer an answer it would never produce.

Watch `rewards/margins`, which should rise, and `rewards/accuracies`, the share of pairs the model
now ranks correctly. Watch `logps/chosen` too. If it falls steadily, the model is becoming less likely
to write even the *good* answers. Stop, and lower the learning rate or raise `beta`.

### Where pairs come from

- **Edits.** A human agent rewrites a draft: the draft is rejected, the edit is chosen. This is often
  the best source, because it comes from people doing their real job.
- **Votes** on two samples from your current model.
- **An LLM judge** comparing two samples with a rubric. Calibrate it against people first, as in
  [module 10](../../10-evals-and-observability/README.md).
- **Thumbs up and down.** These are not pairs. TRL's `KTOTrainer` handles single labelled answers.

Pairs teach whatever *differs* between the two sides. If chosen answers are usually longer, you train
a model that writes more. If they come from a large model and the rejected ones from a small model,
you may only teach it to recognise style. Make the pairs differ in the thing you care about, then
check average length and format on each side.

### When there is a checkable answer

For maths, code or tool use, you often do not need preferences, because a program can tell whether the
result is right. **Reinforcement learning with verifiable rewards** samples many attempts, scores them
with that program, and reinforces the better ones. `GRPOTrainer` in TRL implements a widely used
version (GRPO), and takes your reward function as an argument. This is a large part of how reasoning
models are trained.

It demands a lot: many samples per step, and a reward that cannot be gamed. A model rewarded for
passing tests will learn to edit the tests, if it can. Treat the reward function like a security
boundary.

## Distillation

### The simple version: train on the teacher's answers

1. Collect real prompts from your application.
2. Have a strong **teacher** model answer them.
3. Filter hard: validate formats, run checks, use a judge, sample by hand.
4. Fine-tune a small **student** on what survives, exactly as in the previous lesson.

This is supervised fine-tuning with a machine author, and it is by far the most useful form for
application teams. It works with any teacher you can call, since you only need its text. A typical
result is a small model that comes close to the large one *on that task*, at a fraction of the price,
and is no better than before at anything else.

Step 3 decides the quality. If the teacher is right 90% of the time and you filter nothing, you are
teaching the mistakes too.

### The richer version: train on the teacher's probabilities

When you have the teacher's weights, you can copy more than its answer. For each token the teacher
produces a probability for *every* option, and the runners-up are informative. A ticket labelled
"refund" where "billing" was a close second says more than the label alone.

A **temperature** above 1 flattens the distribution, so that those smaller probabilities become
visible:

```python
import numpy as np

labels = ["refund", "billing", "shipping", "other"]
teacher = np.array([6.0, 4.5, 0.5, -1.0])
student = np.array([3.0, 0.0, 2.5, 0.0])


def softmax(z, temperature=1.0):
    e = np.exp((z - z.max()) / temperature)
    return e / e.sum()


for t in (1, 3):
    print(f"teacher at T={t}", dict(zip(labels, softmax(teacher, t).round(3).tolist())))

hard = np.eye(4)[0] - softmax(student)
soft = 3 * (softmax(teacher, 3) - softmax(student, 3))
print("push from the hard label ", hard.round(2).tolist())
print("push from the soft labels", soft.round(2).tolist())
```

```text
teacher at T=1 {'refund': 0.814, 'billing': 0.182, 'shipping': 0.003, 'other': 0.001}
teacher at T=3 {'refund': 0.537, 'billing': 0.325, 'shipping': 0.086, 'other': 0.052}
push from the hard label  [0.41, -0.03, -0.36, -0.03]
push from the soft labels [0.45, 0.55, -0.73, -0.27]
```

The student confuses refunds with shipping. The hard label pushes "refund" up and everything else
down, including "billing". The soft labels push "billing" *up*, because the teacher knows it is a near
miss. Each example carries more information, so fewer are needed.

The limits are practical. You need the teacher's full probabilities, which hosted APIs do not give
you, and the student must share the teacher's vocabulary.

### On-policy distillation

Training on the teacher's text has a hidden flaw. The student only ever sees good text. In production
it makes a small mistake, finds itself in a situation it never saw in training, and makes a larger
one.

**On-policy distillation** lets the *student* write, and has the teacher score every token of what the
student wrote. The student is corrected on its own mistakes. TRL's `DistillationTrainer` does this,
given a `teacher_model` and a dataset that contains only prompts. We have not run it for this course.

### Is it allowed?

Two checks, in this order. Does the teacher's provider permit training on its outputs? Several forbid
it for competing models. And does an open teacher's licence attach conditions, like the naming rule in
the Llama 3.1 licence from [lesson 1](01-open-model-landscape.md)? Managed services such as Amazon
Bedrock offer distillation between models they are licensed to use for it, which settles the question
for you.

## Choosing a method

| You have | Use |
|---|---|
| Good example answers | SFT |
| A better, bigger model | Distillation: collect its answers, filter, SFT |
| Comparisons or edited drafts | SFT, then DPO |
| Thumbs up and down | KTO |
| A program that checks the result | Reinforcement learning (GRPO), after SFT |
| None of these | Go back to prompting and collect data |

Most successful projects use the first two rows and stop there.

## What goes wrong

- **Skipping the baseline.** Compare with the SFT model, and with the base model using a good prompt.
- **Training too long.** Preference losses keep falling while the text gets strange: repetitive,
  over-eager, or oddly formal. Read samples at every checkpoint.
- **Rewarding length or flattery.** People prefer long, confident, agreeable answers when they judge
  quickly. Your model will learn that too. Control for length, and test whether it still disagrees
  with a user who is wrong.
- **Inherited errors.** Distilled students repeat the teacher's mistakes with the teacher's
  confidence.
- **Forgetting safety.** Any of these methods can weaken refusals. Repeat the red-team tests.

## Check yourself

1. Your DPO run starts with a loss of 0.693. Good or bad?
2. In your pairs, chosen answers average 180 words and rejected ones 60. What will the model learn?
3. Why does distilling from probabilities need fewer examples than distilling from text?
4. You have 5,000 drafts that human agents corrected before sending. Which method, and what are the
   chosen and rejected answers?

<details>
<summary>Answers</summary>

1. Expected. It is `ln 2`, the loss when the model and the reference are still identical.
2. Mostly to write longer answers. Balance length across the two sides, or the real signal is lost.
3. Every token comes with the teacher's opinion of all the alternatives, not just the one it picked,
   so each example says more.
4. SFT on the corrected versions first. Then DPO, with the correction as chosen and the original draft
   as rejected. Remove pairs where the edit was only a name or a typo.

</details>

## Next

[Multimodal agents](06-multimodal-agents.md)

## Further reading

- [Direct Preference Optimization](https://arxiv.org/abs/2305.18290), Rafailov et al.
- [Distilling the Knowledge in a Neural Network](https://arxiv.org/abs/1503.02531), Hinton, Vinyals and Dean
- [TRL: DPO Trainer](https://huggingface.co/docs/trl/main/en/dpo_trainer), including every logged metric
- [TRL: Distillation Trainer](https://huggingface.co/docs/trl/main/en/distillation_trainer)
- [TRL documentation](https://huggingface.co/docs/trl/main/en/index), with a list of all trainers
