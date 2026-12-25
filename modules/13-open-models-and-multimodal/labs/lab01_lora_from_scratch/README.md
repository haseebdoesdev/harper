# Lab 01: LoRA from scratch

You will adapt a frozen neural network to a new task by training 128 numbers instead of 1,024,
deriving every gradient yourself. No PyTorch, no GPU, under two seconds to run.

**Before you start:** [LoRA and QLoRA](../../lessons/04-lora-and-qlora.md). **Time:** 90 minutes.

## The setup

`lora_task.py` gives you a small pretrained classifier: 32 inputs, a 32-unit `tanh` layer, 4
classes. It gets about 48% on a new task, because the new task needs a first layer that differs
from the frozen one. The difference is a matrix of rank 2. You never tell the adapter that. You
find it out in step 6.

```mermaid
flowchart LR
  x[input] --> W["W1 (frozen)"] --> plus((+))
  x --> A["A: 2 x 32"] --> B["B: 32 x 2"] --> s["x alpha/r"] --> plus
  plus --> t[tanh] --> W2["W2 (frozen)"] --> out[logits]
```

Edit `starter.py`, then run the tests:

```bash
uv run pytest modules/13-open-models-and-multimodal/labs/lab01_lora_from_scratch
```

## Step 1: the layer and its forward pass

Initialise `A` with random values (standard deviation `1/sqrt(in_features)`) and `B` with a value
you choose. Then write `forward`: the frozen path plus `scale` times the low-rank path. Save `x`.

Rows are examples here, so a weight of shape `(out, in)` is applied as `x @ W.T`. Multiply by `A`
first, then `B`. Forming `B @ A` on every call gives the right answer but throws away the savings.

**It works when** a brand new adapter leaves the output exactly unchanged. If it does not, look at
what `B` starts as. If you set *both* matrices to zero, the output is right but training will
never move: each matrix's gradient is multiplied by the other matrix.

## Step 2: the backward pass

Write `y = x Wᵀ + s (x Aᵀ) Bᵀ`, with `G = dL/dy` of shape `(batch, out)`. Derive:

- `dL/dB`, shape `(out, r)`: `B` multiplies `h = x Aᵀ`
- `dL/dA`, shape `(r, in)`: the gradient first passes back through `B`
- `dL/dx`, shape `(batch, in)`: two paths reach `x`, so two terms are added

Shapes catch most mistakes. The test compares your formulas with numerical gradients, so a missing
`scale` or a missing path will fail loudly. Do not compute a gradient for `W`: it is frozen, and
skipping it is where LoRA saves optimizer memory.

## Step 3: the loss

Return the mean cross-entropy and its gradient with respect to the logits. The gradient is
`(softmax(logits) - one_hot(labels)) / batch_size`. Do not modify the caller's arrays.

**It works when** all-zero logits over 4 classes give a loss of `ln 4 = 1.386`.

## Step 4: training

Shuffle each epoch, take minibatches, run forward, loss, backward, then update **only** `A` and
`B` with Adam (`beta1=0.9`, `beta2=0.999`, with bias correction). Update the arrays in place, or
write the new arrays back to the layer. Rebinding a local variable changes nothing in the model,
and is the usual reason for a loss that never moves.

**It works when** the loss falls from about 1.4 to about 0.2 and test accuracy passes 85%.

## Step 5: merge

Fold the adapter into one matrix and check that it gives the same logits. This is what you do
before exporting a fine-tuned model to a runtime that knows nothing about adapters. Return a new
matrix and leave the base alone, so that other adapters can still use it.

## Step 6: how much rank do you need?

Train one adapter for each rank with `alpha = r`, so that `scale` stays 1 and only capacity
changes. Run your file:

```text
base model on the new task: 47.6% (chance 25%)
loss: 1.431 -> 0.195
rank-2 adapter:             91.0%
trained 128 parameters; the frozen layer has 1024
merged weights give the same logits: True

rank  test accuracy
   1  77.8%
   2  91.0%
   4  90.0%
   8  86.8%
  16  84.1%
```

Rank 1 cannot represent the change. Rank 2 matches it. Above that, extra capacity goes into
memorising 2,000 training examples and the test score drops. Real tasks do not announce their
rank, but the experiment is the same: sweep, and judge on held-out data.

## Stretch goals

1. Print training accuracy next to test accuracy in the sweep. Where does the gap open?
2. Repeat the sweep with 20,000 training examples. Does rank 16 still lose?
3. Train the full `W1` instead (1,024 parameters) and compare it with rank 2.
4. Quantize `W1` to 4 bits with your code from [lab 03](../lab03_quantization/README.md), keep it
   frozen, and train the adapter on top. That is QLoRA.
5. Train two adapters for two tasks on one shared `W1` and choose between them per request.
