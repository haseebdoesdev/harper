# 4. LoRA and QLoRA

## The problem

You have a clean dataset and a good reason to fine-tune an 8-billion-parameter model. The direct way,
**full fine-tuning**, updates every weight. Here is what has to be in GPU memory:

| | Per parameter | 8.19B parameters |
|---|---|---|
| Weights (bf16) | 2 bytes | 16 GB |
| Gradients (bf16) | 2 bytes | 16 GB |
| Adam's two running averages (fp32) | 8 bytes | 66 GB |
| **Total before activations** | 12 bytes | **98 GB** |

The exact figure depends on precision settings, but the shape does not: training needs several times
the memory of inference, and most of it is bookkeeping for the weights you are changing. You also end
up with a complete 16 GB copy of the model for each task.

LoRA changes far fewer numbers. QLoRA also shrinks the ones that stay fixed. Together they bring
fine-tuning to a single ordinary GPU.

## The idea

Fine-tuning turns a weight matrix `W` into `W + ΔW`. The insight behind **LoRA** (low-rank
adaptation) is that for most adaptations `ΔW` is *simple*. It has the same size as `W`, but it can be
closely approximated by the product of two thin matrices:

> ΔW ≈ B x A, where A has r rows and B has r columns, with r much smaller than the matrix

`r` is the **rank**. For a 4096 x 4096 layer and r = 16:

```python
d, r = 4096, 16
full, lora = d * d, 2 * d * r
print(f"full {full:,}   LoRA {lora:,}   ratio {full // lora}x")
```

```text
full 16,777,216   LoRA 131,072   ratio 128x
```

You freeze `W` completely, and train only `A` and `B`. No gradients or optimizer state are needed for
`W`, which removes 82 of the 98 GB above.

Here is an intuition for rank. A rank-1 change can only do one thing: detect one direction in the
input and add one direction to the output. Rank 16 is sixteen such rules. "Answer more briefly, in our
format" does not need sixteen million independent changes.

### The details that matter

A LoRA layer computes:

> output = W x + (alpha / r) x B (A x)

- **`B` starts at zero**, so at step 0 the adapted model is exactly the original model. `A` starts
  random. If both were zero, neither would ever receive a gradient, since each one's gradient is
  multiplied by the other.
- **`alpha`** scales the update. Dividing by `r` keeps the update's size similar when you change the
  rank. A common choice is `alpha = r` or `2r`, after which you leave it alone and tune the learning
  rate.
- **Target modules** are the layers that receive adapters. Early recipes adapted only attention.
  Adapting all linear layers is now the usual advice.

Those are all the parts. In [lab 01](../labs/lab01_lora_from_scratch/README.md) you write the forward
and backward passes yourself in numpy and adapt a frozen network with 128 trained numbers instead of
1,024.

### Does it match full fine-tuning?

The original paper reported results on a par with or better than full fine-tuning on several models. A
careful 2025 study by Thinking Machines, *LoRA Without Regret*, looked at when that holds. In its
supervised experiments:

- LoRA matched full fine-tuning on small and medium instruction datasets, **as long as the adapter
  had enough capacity** for the amount of data. Past that point it fell behind.
- The best learning rate was about **10 times** the full fine-tuning rate, and barely depended on
  rank.
- Adapting only attention layers was worse. The MLP layers matter most.
- LoRA tolerated very large batches less well.

This gives you a sound default: all linear layers, rank 16 or so, a learning rate near 1e-4, modest
batches, and more rank only if both training and validation loss stay high.

More rank is not free quality. In lab 01 the target change has rank 2. Rank 1 underfits at 78%, rank
2 scores 91%, and rank 16 drops to 84%, because the extra capacity memorises training data.

## QLoRA

LoRA still keeps `W` in memory, at 16 GB for our model. But `W` is frozen, and a frozen matrix can be
quantized. **QLoRA** stores it in 4 bits and trains 16-bit adapters on top. The authors tuned a
65-billion-parameter model on one 48 GB GPU. It has three ingredients:

- **NF4**, the 4-bit format from [lesson 2](02-quantization-and-hardware.md), whose 16 values are
  placed for normally distributed weights
- **double quantization**, which also quantizes the scale factors
- **paged optimizers**, which move optimizer state to CPU memory during spikes

During the forward pass each block of weights is expanded to `bf16`, used, and thrown away. This costs
time, so QLoRA is slower per step than LoRA. Use it when the model would not fit otherwise.

| 8.19B model | Full | LoRA | QLoRA |
|---|---|---|---|
| Base weights | 16 GB, trained | 16 GB, frozen | about 4 to 5 GB, frozen |
| Gradients and optimizer | 82 GB | under 2 GB | under 2 GB |
| Activations | extra | extra | extra |
| Realistic GPU | several, or 1 very large | 24 GB is tight | 12 to 16 GB |

"Extra" is not small print. Activations grow with batch size and sequence length, and they are the
usual cause of an out-of-memory error. **Gradient checkpointing** recomputes them instead of storing
them, and TRL turns it on by default.

## A real script

> **What we ran.** Training Qwen3-8B with this script needs an NVIDIA GPU, and we did **not** run it
> at that size. We did run it on a CPU with `Qwen/Qwen3-0.6B` and the 13 examples from lab 02, adding
> only `use_cpu=True` to `SFTConfig`. The versions were TRL 1.20.0, PEFT 0.22.0, Transformers 5.27.1
> and bitsandbytes 0.51.0, in December 2026. So the API calls are tested. The time and memory needs
> for 8B are not.

These libraries are large and are not part of the course environment. Give them their own:

```bash
uv venv qlora && source qlora/bin/activate
uv pip install torch transformers peft trl bitsandbytes datasets accelerate
python qlora_train.py                     # Qwen/Qwen3-8B
python qlora_train.py Qwen/Qwen3-0.6B     # a quick check that everything works
```

It expects the `train.jsonl` and `validation.jsonl` files that lab 02 writes.

```python
# qlora_train.py
import sys

import torch
from datasets import load_dataset
from peft import LoraConfig
from transformers import BitsAndBytesConfig
from trl import SFTConfig, SFTTrainer

MODEL = sys.argv[1] if len(sys.argv) > 1 else "Qwen/Qwen3-8B"

data = load_dataset("json", data_files={"train": "train.jsonl", "validation": "validation.jsonl"})

trainer = SFTTrainer(
    model=MODEL,
    train_dataset=data["train"],
    eval_dataset=data["validation"],
    # 1. Load the frozen base in 4 bits.
    quantization_config=BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.bfloat16,
    ),
    # 2. Attach trainable adapters to every linear layer.
    peft_config=LoraConfig(
        r=16,
        lora_alpha=16,
        lora_dropout=0.05,
        target_modules="all-linear",
        task_type="CAUSAL_LM",
    ),
    # 3. Train.
    args=SFTConfig(
        output_dir="adapter",
        model_init_kwargs={"dtype": torch.bfloat16},
        max_length=2048,
        num_train_epochs=3,
        per_device_train_batch_size=4,
        gradient_accumulation_steps=4,
        learning_rate=1e-4,
        warmup_steps=0.05,  # below 1 means a share of all steps
        eval_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
        logging_steps=5,
    ),
)
trainer.model.print_trainable_parameters()
trainer.train()
trainer.save_model()  # writes the adapter only, not the base model
```

Part of the output from our small CPU run:

```text
trainable params: 10,092,544 || all params: 606,142,464 || trainable%: 1.6650
{'eval_loss': '3.918', 'eval_mean_token_accuracy': '0.3832', 'epoch': '1'}
{'eval_loss': '3.675', 'eval_mean_token_accuracy': '0.3892', 'epoch': '2'}
{'eval_loss': '3.519', 'eval_mean_token_accuracy': '0.4012', 'epoch': '3'}
```

Validation loss falls even with eight training examples. That proves the plumbing, not a useful model.
The saved adapter was 40 MB. The base model is over a gigabyte.

Walk through the choices:

- **You pass a model name, not a model**, so the trainer loads it with your quantization settings and
  prepares it for training. In older tutorials you will see separate calls to
  `prepare_model_for_kbit_training` and `get_peft_model`.
- **`bnb_4bit_quant_type="nf4"`** must be set. The library's default is a different format, `fp4`.
- **`gradient_accumulation_steps=4`** adds up four batches of 4 before each update, which behaves like
  a batch of 16 at the memory cost of 4. If you run out of memory, halve the batch and double this.
- **`max_length=2048`** cuts longer examples, *from the end*, which is where the answer is. Measure
  your token lengths first. The default is only 1,024.
- **The prompt is masked** automatically, because the data has `prompt` and `completion` columns.
- **`load_best_model_at_end`** keeps the epoch with the lowest validation loss.
- **For mixture-of-experts models**, check what `all-linear` really matched. Experts are sometimes
  stored in a form that it skips. `print_trainable_parameters` is your friend.

## Using the adapter

An adapter is useless without the exact base model it was trained on. There are two ways to serve it.

**Merge it** into the base, producing an ordinary model that any runtime can use. We ran this
too, on the small model:

```python
# merge.py
import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

base = AutoModelForCausalLM.from_pretrained("Qwen/Qwen3-8B", dtype=torch.bfloat16)
merged = PeftModel.from_pretrained(base, "adapter").merge_and_unload()
merged.save_pretrained("merged")
AutoTokenizer.from_pretrained("adapter").save_pretrained("merged")
```

Load the base in 16 bits here, not 4. Merging into quantized weights means rounding the result again,
which blurs the small change you just paid for. To run it in Ollama, merge, convert to GGUF,
quantize, and *then* evaluate the final file.

**Keep it separate** and let the server apply it per request. One base model in memory can then serve
dozens of adapters: one per customer, or per task. In vLLM:

```bash
vllm serve Qwen/Qwen3-8B --enable-lora --lora-modules support=./adapter
```

Clients choose the adapter with the `model` field: `support` gets your version, and `Qwen/Qwen3-8B`
gets the original. This also makes A/B tests and rollbacks trivial. (Command from the vLLM
documentation, not run here.)

## What goes wrong

| Symptom | Likely cause |
|---|---|
| Loss does not move | Learning rate too low, or the adapter matched no layers |
| Loss becomes NaN | Learning rate too high |
| Validation loss rises early | Too many epochs or too much rank for the data |
| Good loss, bad answers | Serving with a different chat template or system prompt than in training |
| Answers never stop | The end-of-turn token was masked out or missing in training |
| Works in Python, worse in Ollama | Merged into quantized weights, or a lossy final quantization |
| Out of memory after many good steps | One very long example: set `max_length`, reduce the batch |

Always test an adapter by looking at 20 outputs side by side with the base model's. It takes ten
minutes, and catches problems that no metric reports.

## When not to use it

Use full fine-tuning when you have a very large dataset and really want to change what the model
knows, such as teaching it a new language, and when you have the hardware. Use neither when a prompt
does the job. And do not reach for the many LoRA variants until plain LoRA has a measured problem that
one of them claims to solve.

## Check yourself

1. Why must `B` start at zero, and why must `A` *not*?
2. You double `r` and keep `alpha` fixed. What happens to the scale of the update?
3. Your adapter scores well in Python. After merging and converting to 4-bit GGUF it scores worse. Name
   two possible causes.
4. You need 40 customer-specific styles. Merge or keep separate?

<details>
<summary>Answers</summary>

1. With `B` at zero the adapted model starts out identical to the base, so training begins from
   something that works. If `A` were zero too, both gradients would be zero and nothing would train.
2. It is multiplied by `alpha / r`, so the factor halves.
3. The adapter was merged into 4-bit instead of 16-bit weights, the final quantization lost the small
   change, or the runtime applies a different chat template. Evaluate after each step to find out.
4. Keep them separate. One base in memory with 40 small adapters, chosen per request, instead of 40
   full models.

</details>

## Next

Do [lab 01: LoRA from scratch](../labs/lab01_lora_from_scratch/README.md), then read
[Preference tuning and distillation](05-preferences-and-distillation.md).

## Further reading

- [LoRA: Low-Rank Adaptation of Large Language Models](https://arxiv.org/abs/2106.09685)
- [QLoRA: Efficient Finetuning of Quantized LLMs](https://arxiv.org/abs/2305.14314)
- [LoRA Without Regret](https://thinkingmachines.ai/blog/lora/), Thinking Machines
- [PEFT: quantization guide](https://huggingface.co/docs/peft/main/en/developer_guides/quantization)
- [TRL: SFT Trainer](https://huggingface.co/docs/trl/main/en/sft_trainer)
- [vLLM: LoRA adapters](https://docs.vllm.ai/en/latest/features/lora.html)
