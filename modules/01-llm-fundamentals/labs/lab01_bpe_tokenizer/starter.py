"""Lab 01.1: a byte-level BPE tokenizer, the algorithm behind most LLM tokenizers."""

from collections import Counter

Pair = tuple[int, int]

CORPUS = """\
An agent is a model that uses tools in a loop. The agent reads the task, the agent picks a
tool, the tool runs, and the agent reads the result. The loop ends when the agent answers.
A token is the unit the model reads and the unit you pay for. Tokens are not words: a common
word is one token, and a rare word is several tokens.
"""


def count_pairs(ids: list[int]) -> Counter[Pair]:
    """Count every pair of neighbouring ids."""
    raise NotImplementedError("Step 1: count neighbouring pairs")


def merge(ids: list[int], pair: Pair, new_id: int) -> list[int]:
    """Replace each occurrence of `pair` with `new_id`, scanning left to right."""
    raise NotImplementedError("Step 2: replace the pair, left to right")


def train(text: str, vocab_size: int) -> dict[Pair, int]:
    """Learn merges until the vocabulary holds `vocab_size` tokens or no pair repeats.

    Ids 0 to 255 are the raw bytes, so the first merge gets id 256. Ties between equally
    common pairs go to the smaller pair, which makes training reproducible.
    """
    raise NotImplementedError("Step 3: repeatedly merge the most common pair")


class BPETokenizer:
    def __init__(self, merges: dict[Pair, int]):
        raise NotImplementedError("Step 4: store the merges and build self.vocab, id -> bytes")

    def encode(self, text: str) -> list[int]:
        """Turn text into token ids by applying the merges in the order they were learned."""
        raise NotImplementedError("Step 4: apply the earliest-learned merge that fits, repeat")

    def decode(self, ids: list[int]) -> str:
        """Turn ids back into text. A partial character becomes U+FFFD instead of raising."""
        raise NotImplementedError("Step 5: look up the bytes, join, decode")

    def pieces(self, text: str) -> list[str]:
        """The text of each token, for display."""
        return [self.decode([i]) for i in self.encode(text)]


def main() -> None:
    tokenizer = BPETokenizer(train(CORPUS, vocab_size=320))
    print("First ten merges learned:")
    for new_id in range(256, 266):
        print(f"  {new_id}: {tokenizer.vocab[new_id].decode()!r}")
    print()
    for text in ("the agent reads the task", "zebra quickly jumps", "日本語", "🙂"):
        ids = tokenizer.encode(text)
        print(f"{text!r}: {len(text)} characters, {len(ids)} tokens")
        print(f"  {tokenizer.pieces(text)}")
        assert tokenizer.decode(ids) == text


if __name__ == "__main__":
    main()
