# Lab 01: a BPE tokenizer

**Time:** about 90 minutes. **You need:** [lesson 2](../../lessons/02-tokens-and-context-windows.md).

You will build byte-pair encoding, the algorithm that decides what a "token" is in many LLMs. Afterwards you will know why some text costs three times as much as other text of the same length.

Work in `starter.py`. From the course root:

```bash
uv run pytest modules/01-llm-fundamentals/labs/lab01_bpe_tokenizer -k step1
```

A `Pair` is a tuple of two token ids. Ids 0 to 255 are the raw bytes. Ids from 256 up are the merges you learn.

## Step 1: count pairs

Write `count_pairs(ids)`. It returns a `Counter` of all neighbouring pairs. `[1, 2, 3, 1, 2]` contains `(1, 2)` twice, and `(2, 3)` and `(3, 1)` once each.

*Hint:* `zip(ids, ids[1:])`.

## Step 2: merge a pair

Write `merge(ids, pair, new_id)`. It returns a **new** list in which each occurrence of the pair is replaced.

Scan from left to right, and skip both items when you merge. `[7, 7, 7]` with the pair `(7, 7)` holds one merge and a leftover, and not two merges.

*Why a new list:* deleting from a list while walking through it is a classic source of bugs.

## Step 3: train

Write `train(text, vocab_size)`:

1. Turn the text into UTF-8 bytes, and those into a list of ints.
2. Count the pairs and find the most frequent. If several are equally frequent, take the smallest pair, so that training always gives the same result.
3. Give it the next free id, starting at 256, record it, and merge.
4. Stop when the vocabulary has `vocab_size` entries, or when no pair appears at least twice.

Return the merges as a dictionary from pair to new id. Python dictionaries keep insertion order, so it also records the order of learning.

*Check by hand:* on `aaabdaaabac` the first merge is `(a, a)`, as in lesson 2.

## Step 4: encode

In `BPETokenizer.__init__`, store the merges and build `self.vocab`, which maps each id to its bytes. A merged token's bytes are those of its two parts joined.

Then write `encode`. Start from bytes. Among the pairs that are present *and* in the merges, apply the one that was **learned first**, meaning the one with the lowest id. Repeat until none is left.

*Why the order matters:* later merges are built from earlier ones. If you apply them in the order in which they appear in the text, you get different tokens from those the model was trained on.

## Step 5: decode

Look up the bytes of each id, join them, and decode as UTF-8 with `errors="replace"`.

*Why join first:* one character can be spread over several tokens, so decoding token by token breaks every "é". And the list you are given may end in the middle of a character, as happens when streaming, which must not crash.

## See it work

```bash
uv run python modules/01-llm-fundamentals/labs/lab01_bpe_tokenizer/starter.py
```

Compare the token counts of the English sentence, the unfamiliar English words, and the Japanese text. All use the same tokenizer, trained on one English paragraph.

## If you are stuck

| Symptom | Likely cause |
|---|---|
| `train` never ends on short text | no check for "no pair appears twice" |
| the ordering test fails, others pass | you apply the first pair in the text, and not the first learned |
| `UnicodeDecodeError` | decoding pieces separately, or without `errors="replace"` |

## Stretch goals

1. **Measure compression.** Train on a long text of your own with vocabulary sizes 300, 500, 1,000 and 2,000. Plot tokens per character. Where does it level off?
2. **Compare languages.** Train on English, then encode the same paragraph in English and another language. What is the ratio?
3. **Make it fast.** `train` recounts all pairs after each merge. Update only the counts next to a merge, and measure the difference on 1 MB of text.
4. **Add special tokens.** Real tokenizers reserve ids for markers such as "end of message". Add one that `encode` never produces from ordinary user text. Why does that matter for security?
