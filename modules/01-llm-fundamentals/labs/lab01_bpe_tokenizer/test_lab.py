import pytest


def test_step1_count_pairs(lab):
    counts = lab.count_pairs([1, 2, 3, 1, 2])
    assert counts[(1, 2)] == 2
    assert counts[(2, 3)] == 1
    assert not lab.count_pairs([1])


@pytest.mark.parametrize(
    ("ids", "expected"),
    [
        ([1, 2, 3, 1, 2], [9, 3, 9]),
        ([1, 3, 2], [1, 3, 2]),
        ([5, 1], [5, 1]),
        ([], []),
    ],
)
def test_step2_merge(lab, ids, expected):
    assert lab.merge(ids, (1, 2), 9) == expected


def test_step2_merge_does_not_overlap(lab):
    # Three in a row hold one merge and a leftover, not two merges.
    assert lab.merge([7, 7, 7], (7, 7), 9) == [9, 7]
    assert lab.merge([7, 7, 7, 7], (7, 7), 9) == [9, 9]


def test_step2_merge_leaves_the_input_alone(lab):
    ids = [1, 2, 3]
    lab.merge(ids, (1, 2), 9)
    assert ids == [1, 2, 3]


def test_step3_train_merges_the_most_common_pair_first(lab):
    merges = lab.train("aaabdaaabac", vocab_size=259)
    a, b = ord("a"), ord("b")
    # After "aa" becomes 256 the text is [256, a, b, d, 256, a, b, a, c].
    assert list(merges.items())[0] == ((a, a), 256)
    assert merges[(a, b)] == 257
    assert merges[(256, 257)] == 258


def test_step3_train_respects_limits(lab):
    assert lab.train("aaaa", vocab_size=256) == {}
    assert lab.train("", vocab_size=300) == {}
    # No pair appears twice, so there is nothing worth merging.
    assert lab.train("abcdef", vocab_size=300) == {}


def test_step4_known_words_get_shorter(lab):
    tokenizer = lab.BPETokenizer(lab.train(lab.CORPUS, vocab_size=320))
    assert len(tokenizer.encode("the agent")) < len("the agent") / 2
    assert len(tokenizer.encode("zqxj")) == 4


def test_step4_encode_applies_merges_in_training_order(lab):
    a, b, c = b"abc"
    # Learned "bc" first. "abc" must become [a, bc], although "ab" comes first in the text.
    tokenizer = lab.BPETokenizer({(b, c): 256, (a, b): 257})
    assert tokenizer.encode("abc") == [a, 256]


@pytest.mark.parametrize("text", ["", "a", "hello world", "naïve café", "日本語", "👩‍💻\n\t"])
def test_step5_round_trip(lab, text):
    tokenizer = lab.BPETokenizer(lab.train(lab.CORPUS, vocab_size=300))
    assert tokenizer.decode(tokenizer.encode(text)) == text


def test_step5_decode_survives_half_a_character(lab):
    tokenizer = lab.BPETokenizer({})
    ids = tokenizer.encode("é")
    assert len(ids) == 2
    assert tokenizer.decode(ids[:1]) == "\ufffd"
