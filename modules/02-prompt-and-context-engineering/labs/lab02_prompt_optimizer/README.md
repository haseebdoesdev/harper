# Lab 02: Prompt optimizer

Your support team has a prompt that sorts tickets into `billing`, `bug`, `account` and `feature`.
Someone changes a sentence, tries two tickets, and ships it. Last week that broke refunds, and
nobody can say which wording was live at the time.

You will build the tools that end this: prompts with a version, a score, an automatic search for a
better one, and a registry that can roll back.

**You will practise:** templating, evaluation, train/validation/test discipline, prompting a model
to improve prompts, and versioned releases.

**Time:** 3 hours. **Read first:** [lesson 05](../../lessons/05-prompt-iteration-and-versioning.md).

## Files

| File | What it is |
|---|---|
| `starter.py` | Your code goes here |
| `tickets.json` | 40 labelled tickets, 10 per label. 4 per label are written to mislead, except for `bug` |
| `ticket_simulator.py` | Offline stand-ins for both models. Read it once you are done |
| `test_lab.py`, `solution.py` | Tests, and a reference answer for afterwards |

```bash
uv run pytest modules/02-prompt-and-context-engineering/labs/lab02_prompt_optimizer
```

Tests are numbered by step. Add `-k test_1_` to run only those for step 1.

## The design

```mermaid
flowchart TD
    T[current best prompt] --> E1[score on TRAIN]
    E1 -- failures --> O[optimizer model]
    O -- new prompt --> E2[score on VALIDATION]
    E2 -- strictly better --> T
    E2 -- otherwise --> X[discard, remember it]
    X --> O
    T -- when finished --> F[score once on TEST]
```

There are two models. The **task model** classifies tickets and runs thousands of times, so it is
usually small and cheap. The **optimizer model** reads failures and writes prompts. It runs a few
times, so use the best one you have.

## Step 1: Templates

Write `version`, `variables` and `render` on `PromptTemplate`.

- `version` is the first 8 hex digits of the SHA-256 of the text. Because it is computed, nobody
  can forget to bump it, and equal versions guarantee equal text.
- `render` raises `ValueError` if a value is missing *or* unexpected. A prompt that says
  `{{ticket}}` to the model in production is a classic silent failure: the model answers anyway.
- Substitute in a single pass with `PLACEHOLDER.sub(function, text)`. With a loop of
  `text.replace(...)`, a customer who types `{{secret}}` gets it expanded on the next iteration.
  Pass `sub` a function, not a string, or backslashes in the ticket are treated as group references.

**It works when** `-k test_1_` passes.

## Step 2: Evaluation

Write `evaluate`. Run `classify` on each example (in threads, since it is all waiting) and return a
`Report` with the failures. The failures matter more than the score: they are what you, or the
optimizer, will learn from.

If `classify` raises `LLMError`, record a failure whose `got` says what happened. A model that
refuses 5% of tickets is wrong on 5% of tickets. As in lab 01, let other exceptions through.

**It works when** `-k test_2_` passes.

## Step 3: Three sets of data

Write `split`: half for training, a quarter for validation, the rest for testing, taken *per label*
so that each set has the same mix. This is called a stratified split. Sort by `id` first and use
`random.Random(seed)`, so that the split does not depend on file order.

Each set has one job:

| Set | Used for | Who sees the text |
|---|---|---|
| train | finding failures to learn from | the optimizer |
| validation | deciding whether to keep a change | nobody, only the score is used |
| test | one final, honest number | nobody, and used once |

**It works when** `-k test_3_` passes.

## Step 4: Proposals

Write `OPTIMIZER_SYSTEM`, `build_optimizer_prompt` and `propose`.

The optimizer needs the current prompt, its accuracy, a sample of failures (text, wrong answer,
right answer), and the attempts that did not help, so that it does not propose them again.

The system prompt has to prevent one specific behaviour: pasting the failing tickets into the
prompt as special cases. That scores well on train and does nothing for customers. Ask for the
pattern behind the failures, and say *why*: the prompt will be judged on tickets it has not seen.

Check every proposal in code. If its placeholders differ from the original's, raise `LLMError`. A
prompt that lost `{{ticket}}` would classify thin air.

**It works when** `-k test_4_` passes.

## Step 5: The loop

Write `optimize`. Score the starting prompt on train and validation. Then, each round: propose from
the best prompt so far, score the proposal on both sets, and record an `Attempt`. Accept it only if
validation accuracy is **strictly** higher. On a tie, keep what you have: prompts otherwise grow
longer every round for no benefit.

Stop when there are no training failures left. If `propose` raises `LLMError`, use up the round and
carry on.

**It works when** `-k test_5_` passes.

## Step 6: The registry

Write `save`, `load` and `promote`. The layout on disk:

```
prompts/ticket-classifier/21177d1a.json   {"text": ..., "metrics": ...}
prompts/ticket-classifier/28276b3c.json
prompts/ticket-classifier/current         28276b3c
```

- `save` never overwrites. A version file is a record of what was measured.
- `load` recomputes the version and raises `ValueError` if the file was edited by hand.
- `promote` first loads the version, so that a typo fails now rather than in production. Then it
  writes a temporary file and calls `os.replace`, which is atomic: a reader sees the old pointer or
  the new one, never half of either. Rolling back is just promoting the older version.

**It works when** the whole suite passes. Now run the demo:

```bash
uv run python modules/02-prompt-and-context-engineering/labs/lab02_prompt_optimizer/starter.py
```

```
version     train    val
b739b06b       0%     0%  baseline
21177d1a      70%    75%  accepted
de2d2576       0%     0%  rejected
2244d4ae      85%    88%  accepted
28276b3c     100%   100%  accepted
```

The baseline scores 0% because it never says which labels exist, so the model invents its own
("billing issue"). Naming them fixes most tickets at once. The rejected attempt added a good rule
and lost the label list. A fourth proposal does not appear at all: it dropped `{{ticket}}` and was
thrown out before it was ever scored.

The offline models are simulated, so these numbers show the loop working and say nothing about how
a real model behaves. A strong model will get most of these right with the first sensible prompt.
Try it with a key, and use `LLM_MODEL` to pick the smallest model you have access to.

## How much to believe

The validation set has 8 tickets, so one ticket is worth 12.5 points. That is enough to learn the
mechanics and far too little to ship on: a real gain and a lucky one look the same. Module
[10](../../../10-evals-and-observability/README.md) shows how to size a dataset and put an interval
around a score.

## Stretch goals

1. **Per-label scores.** Overall accuracy can rise while one label collapses. Add a per-label
   breakdown to `Report` and refuse any proposal that costs a label more than 10 points.
2. **Use the schema.** Make `Classification.label` an enum. Which failures disappear without
   touching the prompt? What does that say about where to put a rule?
3. **Optimize examples.** Instead of rewriting instructions, search for the 4 training tickets
   that work best as few-shot examples. Which approach wins at the same number of model calls?
4. **Price it.** Count tokens in `evaluate` and accept a longer prompt only when the gain is worth
   its cost at 100,000 tickets a day.
