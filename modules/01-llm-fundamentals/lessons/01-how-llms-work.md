# 1. How LLMs work

## The problem

A language model will explain quantum mechanics and then tell you, with equal confidence, about a court case
that never happened. If you think of it as a database, or as a person, that is baffling. If you know the one
thing it actually does, it is what you would expect.

That one thing is this: **given some text, estimate how likely each possible next piece of text is.** All the
rest, including conversation, code and tool use, is built on it.

## The intuition

Complete these:

- "The capital of France is ..."
- "Once upon a ..."
- "def add(a, b): return ..."

You did not look anything up. Having read a great deal, you have a strong sense of what comes next. Now try "My
neighbour's dog is called ...". Many answers are plausible and none is certain, but you could still say a name if
pressed.

A model is always pressed. It has to produce *something*, and it chooses among what seems likely. Where its training
text was rich and consistent, likely and true usually coincide. Where it was thin, likely is only
likely. That is the root of **hallucination**: fluent output with no basis in fact.

## A language model in twenty lines

The simplest language model counts which word follows which. This is a complete one:

```python
import random
from collections import Counter, defaultdict

corpus = (
    "the agent reads the task . the agent calls a tool . "
    "the tool returns a result . the agent reads the result . the agent answers ."
).split()

counts = defaultdict(Counter)
for word, following in zip(corpus, corpus[1:]):
    counts[word][following] += 1


def next_word_probabilities(word):
    total = sum(counts[word].values())
    return {w: n / total for w, n in counts[word].most_common()}


print(next_word_probabilities("the"))
print(next_word_probabilities("agent"))


def generate(word, n, rng):
    out = [word]
    for _ in range(n):
        p = next_word_probabilities(out[-1])
        out.append(rng.choices(list(p), weights=p.values())[0])
    return " ".join(out)


for seed in range(3):
    print(generate("the", 9, random.Random(seed)))
```

```text
{'agent': 0.5714285714285714, 'task': 0.14285714285714285, 'tool': 0.14285714285714285, 'result': 0.14285714285714285}
{'reads': 0.5, 'calls': 0.25, 'answers': 0.25}
the tool returns a tool returns a result . the
the agent answers . the agent reads the tool .
the result . the agent answers . the agent calls
```

It has every essential part of an LLM:

- a **vocabulary**, the set of pieces it can produce,
- **parameters**, the numbers learned from data (here, the counts),
- a **distribution** over the next piece, given what came before,
- **sampling**, picking one piece according to that distribution,
- a loop that appends the pick and repeats. This is **autoregressive** generation.

Look at the second sample: "the agent reads the tool". That sentence is not in the corpus. The model combined
patterns that it had seen into something new, grammatical and false. It is a hallucination, in a model small enough
to inspect. There is no bug to fix: the same mechanism produces the correct sentences.

This is a **bigram** model, because it looks at only one previous word. It forgets everything earlier, which is why
the output wanders. Counting longer histories does not work either. With a vocabulary of 50,000, there are 2.5
billion possible pairs, and 125 trillion possible triples. Almost any ten-word sequence you type has never been
written before, so its count is zero.

## From counting to computing

The solution is to replace the lookup table by a function. The function takes the previous pieces of text, does
arithmetic on them with adjustable numbers, and outputs a score for every item in the vocabulary. Because it computes
instead of looking up, it can handle sequences it has never seen, and it can treat similar contexts similarly.

That function is a **neural network**. The kind used in nearly all current LLMs is the **transformer**, published in
2017. The path through it is:

```mermaid
flowchart LR
    A["Text"] --> B["Tokens<br/>(integers)"] --> C["Embeddings<br/>(vectors)"] --> D["Layer 1<br/>attention + MLP"] --> E["..."] --> F["Layer N"] --> G["Score for every<br/>vocabulary item"] --> H["Probabilities"]
```

1. The text is cut into **tokens**, chunks of a few characters, each with an integer id
   ([lesson 2](02-tokens-and-context-windows.md)).
2. Each id is looked up in a table and becomes a vector, a list of perhaps several thousand numbers. This is its
   **embedding**. Tokens used in similar ways end up with similar vectors.
3. The vectors pass through dozens of layers. In each layer, **attention** lets every token gather information from the
   tokens before it ([lesson 3](03-attention-from-scratch.md)), and a small network called an **MLP** then processes each
   position by itself.
4. The final vector at the last position is turned into one score per vocabulary item. These raw scores are called
   **logits**.
5. The **softmax** function converts logits to probabilities that sum to 1.

The adjustable numbers are the **parameters**, or **weights**. Large models have billions to trillions. Everything
the model "knows" is encoded in them, spread out so that you cannot point at the fact that Paris is the capital of
France.

## Training: how the numbers are found

### Pre-training

Start with random parameters. Take a passage of real text, hide what comes next, and have the model predict it. Compare
with what was actually there, and adjust each parameter slightly in the direction that would have made the right answer
more likely. Repeat over trillions of tokens.

"How wrong was it" is measured by the **cross-entropy loss**: minus the logarithm of the probability that the model gave
to the correct token. Probability 1 gives loss 0. Probability 0.01 gives loss 4.6. The adjustment is **gradient
descent**. Here is the final layer learning that "The capital of France is" continues with "Paris":

```python
import numpy as np

vocab = ["Paris", "Lyon", "London", "a"]
scores = np.array([2.0, 1.0, 0.5, 1.5])
target = vocab.index("Paris")


def softmax(x):
    e = np.exp(x - x.max())
    return e / e.sum()


for step in range(4):
    p = softmax(scores)
    print(f"step {step}: P(Paris)={p[target]:.3f}  loss={-np.log(p[target]):.3f}")
    gradient = p - np.eye(4)[target]  # derivative of the loss with respect to each score
    scores = scores - 1.0 * gradient  # learning rate 1.0
```

```text
step 0: P(Paris)=0.455  loss=0.787
step 1: P(Paris)=0.639  loss=0.447
step 2: P(Paris)=0.744  loss=0.296
step 3: P(Paris)=0.804  loss=0.218
```

A real model pushes that same correction backwards through all its layers (**backpropagation**) and does it for every
position of every passage.

Why does so simple a goal produce something useful? Because predicting text *well* requires a lot. To continue "2,847 +
1,196 =", it helps to be able to add. To predict the last page of a detective novel, it helps to follow the plot. Nobody
asks for these abilities. They emerge because they lower the loss.

The result is a **base model**. It continues documents. Ask it "What is the capital of France?" and it may continue with
"What is the capital of Germany?", because lists of quiz questions look like that.

### Post-training

A second phase turns this text-continuer into an assistant:

- **Instruction tuning** trains on examples of requests with good responses, so that the model answers instead of
  continuing the quiz.
- **Preference tuning** compares pairs of responses, chosen by people or by other models, and shifts the model towards the
  preferred kind. Reinforcement learning from human feedback (RLHF) is the best-known version.
- **Reinforcement learning on checkable tasks** has the model attempt problems whose answers can be verified, such as maths,
  code with tests, or multi-step tool use, and reinforces what succeeded. This is how **reasoning models** learn to work
  through a problem before answering.

Post-training explains much of what you see as a user: the tone, the willingness to follow instructions, the refusals, and
the ability to emit a well-formed tool call. It also explains a bias worth knowing. If raters prefer confident, complete
answers, models learn to give confident, complete answers, even when "I don't know" would be right.

### What this means for you

- **Knowledge has a date.** The model learned from text up to its **training cutoff**. It does not know what happened
  since, and often does not realize that. Supply current facts in the prompt.
- **It does not learn from your calls.** The parameters are fixed when you use the model. If it appears to learn during a
  conversation, that is because the conversation is in its input.
- **It cannot reliably say where it learned something.** Asked for a source, it generates text that looks like a source.

## Inference: how text is generated

Using a trained model is called **inference**. It has two phases with different performance.

**Prefill** reads the whole prompt. All its tokens are processed in parallel, so this is fast per token.

**Decode** writes the output one token at a time, because each depends on the one before. This is slow per token.

So the time until a reply is complete is roughly:

```text
total time = time to first token + output tokens / tokens per second
```

With 0.8 seconds to the first token and 60 tokens per second, a 300-token answer takes 0.8 + 5 = 5.8 seconds. Halving the
*output* saves 2.5 seconds. Halving the prompt might save a few tenths. When something is slow, shorten the answer first.

This also explains why providers charge several times more for output tokens than for input tokens.

### Sampling

Given the probabilities, how is a token picked? Always taking the most likely is **greedy** decoding. Picking at random in
proportion to probability is **sampling**. **Temperature** adjusts between them: divide the logits by the temperature before
the softmax.

```python
import numpy as np

vocab = ["Paris", "Lyon", "London", "a"]
scores = np.array([2.0, 1.0, 0.5, 1.5])

for t in (0.2, 1.0, 2.0):
    e = np.exp(scores / t)
    print(t, dict(zip(vocab, (e / e.sum()).round(3).tolist())))
```

```text
0.2 {'Paris': 0.918, 'Lyon': 0.006, 'London': 0.001, 'a': 0.075}
1.0 {'Paris': 0.455, 'Lyon': 0.167, 'London': 0.102, 'a': 0.276}
2.0 {'Paris': 0.35, 'Lyon': 0.212, 'London': 0.165, 'a': 0.273}
```

Low temperature concentrates on the favourite; high temperature spreads out. A related setting, **top-p**, samples only from the
smallest set of tokens whose probabilities add up to p, which cuts off the unlikely tail.

You will see these settings in many tutorials, and in open models you control them fully. But the trend in hosted models is
to take them away: as of December 2026, current Claude models reject a request that sets `temperature`, and OpenAI's reasoning
models have long restricted it. For those, you steer through the prompt instead. Note also that temperature 0 never guaranteed
identical outputs. Tiny numerical differences between servers can change which of two close candidates wins, and everything after
that differs too. Do not build anything that requires identical output.

### Reasoning before answering

A model computes a fixed amount per token. A hard question answered in one word gets very little computation. If the model
first writes out intermediate steps, each step becomes input for the next, and it gets more computation and a place to keep
partial results.

**Reasoning models** are trained to do this by themselves. They generate **thinking** tokens before the visible answer. APIs
typically hide them or return a summary, but **you pay for them as output tokens**, and they take time. Most providers offer a
setting for how much to think, often called **effort**. Higher effort helps with hard, multi-step problems and is wasted on
simple ones.

## What goes wrong

| Symptom | Cause in the mechanism | What to do |
|---|---|---|
| Invented citations, functions, facts | likely is not the same as true | supply sources, ask for quotes, verify in code |
| Wrong about recent events | training cutoff | retrieval or search tools |
| Different answer each time | sampling | judge by properties, measure over many runs |
| Agrees when you push back, even wrongly | post-training rewards agreeableness | ask for evidence for and against; avoid leading questions |
| Bad at exact arithmetic or counting letters | tokens and approximate computation | give it a calculator or code tool |
| Follows instructions hidden in a document | everything in the input is just text | see [module 11](../../11-safety-and-security/README.md) |

None of these is a passing flaw that the next model will remove. Better models fail less often, but the mechanism stays, so design
as though each will happen.

## When this knowledge is not what you need

You will not implement backpropagation in this job. Do not spend a month on the mathematics of training before you
have built something. The working knowledge you need is: next-token prediction, tokens, attention as information lookup, prefill
and decode, and the gap between likely and true. If you want more, [module 13](../../13-open-models-and-multimodal/README.md)
fine-tunes a model and goes further.

## Check yourself

1. The bigram model produced "the agent reads the tool", which was not in its training text. Is this good or bad?
2. A base model is asked "How do I reset my password?" and replies "How do I change my email address? How do I delete my account?"
   What happened?
3. A summarization feature takes 12 seconds. The time to first token is 1 second. A colleague suggests trimming the prompt. What do
   you suggest?
4. A model gives a wrong answer. You tell it, and it apologizes and gives the right one. The next user asks the same question. What
   will happen?
5. You ask a reasoning model a yes/no question and are billed for 900 output tokens. Why?

<details>
<summary>Answers</summary>

1. Both. Recombining patterns is generalization, without which it could only recite. It is also how false statements arise. The
   same mechanism does both, so you cannot remove one and keep the other.
2. It continued the document. Text that starts with one FAQ question often continues with more. Post-training teaches models to
   answer.
3. Eleven of the twelve seconds are decoding, so ask for a shorter summary, use a faster model, or stream the output so that the user
   can start reading after one second.
4. The same wrong answer is likely. Parameters do not change at inference time, and the correction was only in the first user's
   conversation.
5. The hidden thinking tokens are billed as output. Lower the effort setting for simple questions.

</details>

## Next

[Lesson 2: Tokens and context windows](02-tokens-and-context-windows.md)

## Further reading

- [Attention Is All You Need](https://arxiv.org/abs/1706.03762) (2017), the transformer paper.
- [Language Models are Few-Shot Learners](https://arxiv.org/abs/2005.14165) (2020), the GPT-3 paper.
- [Training language models to follow instructions with human feedback](https://arxiv.org/abs/2203.02155) (2022).
- [DeepSeek-R1](https://arxiv.org/abs/2501.12948) (2025), on training a reasoning model with reinforcement learning.
- [Why Language Models Hallucinate](https://arxiv.org/abs/2509.04664) (2025).
