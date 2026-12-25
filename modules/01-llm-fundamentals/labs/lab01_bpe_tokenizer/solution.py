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
    return Counter(zip(ids, ids[1:], strict=False))


def merge(ids: list[int], pair: Pair, new_id: int) -> list[int]:
    """Replace each occurrence of `pair` with `new_id`, scanning left to right."""
    out = []
    i = 0
    while i < len(ids):
        if tuple(ids[i : i + 2]) == pair:
            out.append(new_id)
            i += 2
        else:
            out.append(ids[i])
            i += 1
    return out


def train(text: str, vocab_size: int) -> dict[Pair, int]:
    """Learn merges until the vocabulary holds `vocab_size` tokens or no pair repeats.

    Ids 0 to 255 are the raw bytes, so the first merge gets id 256. Ties between equally
    common pairs go to the smaller pair, which makes training reproducible.
    """
    ids = list(text.encode("utf-8"))
    merges: dict[Pair, int] = {}
    while 256 + len(merges) < vocab_size:
        counts = count_pairs(ids)
        if not counts:
            break
        pair = min(counts, key=lambda p: (-counts[p], p))
        if counts[pair] < 2:
            break
        merges[pair] = 256 + len(merges)
        ids = merge(ids, pair, merges[pair])
    return merges


class BPETokenizer:
    def __init__(self, merges: dict[Pair, int]):
        self.merges = merges
        self.vocab: dict[int, bytes] = {i: bytes([i]) for i in range(256)}
        for (left, right), new_id in merges.items():
            self.vocab[new_id] = self.vocab[left] + self.vocab[right]

    def encode(self, text: str) -> list[int]:
        """Turn text into token ids by applying the merges in the order they were learned."""
        ids = list(text.encode("utf-8"))
        while len(ids) > 1:
            known = [p for p in count_pairs(ids) if p in self.merges]
            if not known:
                break
            pair = min(known, key=self.merges.__getitem__)
            ids = merge(ids, pair, self.merges[pair])
        return ids

    def decode(self, ids: list[int]) -> str:
        """Turn ids back into text. A partial character becomes U+FFFD instead of raising."""
        return b"".join(self.vocab[i] for i in ids).decode("utf-8", errors="replace")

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
