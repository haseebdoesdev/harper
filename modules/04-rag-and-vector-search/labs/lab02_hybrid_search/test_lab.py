import math

import pytest

from aiprep import FakeLLM, HashEmbedder, LLMResponse

PASSAGES = {
    "a": "backup failed with error LK-1",
    "b": "backup backup backup",
    "c": "the invoice was sent and the invoice was paid after a long and careful review process",
    "d": "invoice paid",
}


# Step 1


def test_recall_counts_only_the_first_k(lab):
    relevant = frozenset({"x", "y"})
    assert lab.recall_at_k(["x", "z", "y"], relevant, 2) == 0.5
    assert lab.recall_at_k(["x", "z", "y"], relevant, 3) == 1.0
    assert lab.recall_at_k([], relevant, 3) == 0.0


def test_reciprocal_rank_uses_the_first_relevant_result(lab):
    assert lab.reciprocal_rank(["z", "x", "y"], frozenset({"x", "y"})) == 0.5
    assert lab.reciprocal_rank(["z"], frozenset({"x"})) == 0.0


def test_evaluate_averages_over_queries(lab):
    queries = [
        lab.Query("first", frozenset({"a"}), "t"),
        lab.Query("second", frozenset({"b"}), "t"),
    ]
    result = lab.evaluate(lambda q, k: ["a", "b", "c"][:k], queries, k=1)
    assert result["recall"] == 0.5
    # MRR looks past k, so the second query still earns 1/2.
    assert result["mrr"] == pytest.approx(0.75)


# Step 2


def test_tokenize_keeps_identifiers_whole(lab):
    assert lab.tokenize("What is LK-4012? See larkspurd.log.") == [
        "lk-4012",
        "see",
        "larkspurd.log",
    ]
    assert lab.tokenize("Settings > Network, 5 Mbps") == ["settings", "network", "5", "mbps"]


def test_idf_matches_the_formula(lab):
    index = lab.BM25(PASSAGES)
    assert index.idf("lk-1") == pytest.approx(math.log(1 + 3.5 / 1.5))
    assert index.idf("invoice") == pytest.approx(math.log(1 + 2.5 / 2.5))
    assert index.idf("lk-1") > index.idf("invoice")


def test_bm25_score_matches_a_hand_calculation(lab):
    index = lab.BM25({"x": "red red blue", "y": "green"}, k1=1.5, b=0.75)
    # "red": 1 of 2 passages has it, so idf = ln(1 + 1.5/1.5) = ln 2. It occurs twice.
    # Length 3 against an average of 2: damping = 0.25 + 0.75 * 1.5 = 1.375.
    expected = math.log(2) * 2 * 2.5 / (2 + 1.5 * 1.375)
    assert index.scores("red") == {"x": pytest.approx(expected)}


def test_bm25_repetition_saturates_and_length_is_damped(lab):
    index = lab.BM25({"once": "cat w x y", "ten": "cat " * 10, "other": "dog"})
    scores = index.scores("cat")
    assert scores["once"] < scores["ten"] < 5 * scores["once"]
    scores = lab.BM25(PASSAGES).scores("paid")
    assert scores["d"] > scores["c"]


def test_bm25_returns_only_matches(lab):
    index = lab.BM25(PASSAGES)
    assert index.search("LK-1 backup", 5) == ["a", "b"]
    assert index.search("paid", 1) == ["d"]
    assert index.search("zebra", 5) == []


# Step 3


def test_vector_searcher_returns_ids(lab):
    search = lab.vector_searcher(PASSAGES, HashEmbedder())
    assert search("invoices paid", 1) == ["d"]
    assert len(search("invoices", 3)) == 3


def test_fusion_rewards_agreement(lab):
    # b is second in both lists. That beats being first in only one.
    assert lab.reciprocal_rank_fusion([["a", "b"], ["c", "b"]])[0] == "b"
    assert lab.reciprocal_rank_fusion([["a", "b"], []]) == ["a", "b"]
    assert lab.reciprocal_rank_fusion([]) == []


def test_fusion_constant_controls_how_much_the_top_matters(lab):
    rankings = [["a", "x", "y", "b"], ["z", "w", "v", "b"]]
    assert lab.reciprocal_rank_fusion(rankings, c=60)[0] == "b"
    assert lab.reciprocal_rank_fusion(rankings, c=0)[0] == "a"


def test_hybrid_searches_deeper_than_k(lab):
    asked = []

    def searcher(ids):
        def search(query, k):
            asked.append(k)
            return ids[:k]

        return search

    hybrid = lab.hybrid_searcher([searcher(["a", "both"]), searcher(["b", "both"])], depth=20)
    # With k=1 passed straight through, "both" would never be seen.
    assert hybrid("q", 1) == ["both"]
    assert asked == [20, 20]


# Step 4


def test_rerank_applies_the_models_order(lab):
    llm = FakeLLM([lab.Ranking(order=[3, 1])])
    assert lab.rerank(llm, "who paid?", ["a", "b", "d"], PASSAGES) == ["d", "a", "b"]
    prompt = llm.requests[0]["messages"][0].content
    assert "who paid?" in prompt and all(PASSAGES[i] in prompt for i in ("a", "b", "d"))
    assert llm.requests[0]["schema"] is lab.Ranking


@pytest.mark.parametrize(
    ("order", "expected"),
    [
        ([99, 2, 0, -1], ["b", "a", "d"]),
        ([2, 2, 2], ["b", "a", "d"]),
        ([], ["a", "b", "d"]),
    ],
)
def test_rerank_never_loses_or_repeats_a_passage(lab, order, expected):
    llm = FakeLLM([lab.Ranking(order=order)])
    assert lab.rerank(llm, "q", ["a", "b", "d"], PASSAGES) == expected


@pytest.mark.parametrize("bad", ["not json", LLMResponse("", stop_reason="refusal")])
def test_rerank_falls_back_to_the_original_order(lab, bad):
    assert lab.rerank(FakeLLM([bad]), "q", ["b", "a"], PASSAGES) == ["b", "a"]


def test_rerank_skips_the_model_when_there_is_nothing_to_order(lab):
    llm = FakeLLM([])
    assert lab.rerank(llm, "q", ["a"], PASSAGES) == ["a"]
    assert lab.rerank(llm, "q", [], PASSAGES) == []
    assert llm.requests == []


def test_reranked_searcher_can_promote_a_result_from_below_k(lab):
    llm = FakeLLM([lab.Ranking(order=[4])])
    search = lab.reranked_searcher(llm, lambda q, k: list("abcd")[:k], PASSAGES, candidates=4)
    assert search("q", 1) == ["d"]


# Step 5


def test_on_the_real_corpus(lab):
    passages, queries = lab.load_corpus()
    keyword = lab.BM25(passages).search
    vector = lab.vector_searcher(passages, HashEmbedder())
    hybrid = lab.hybrid_searcher([keyword, vector])
    exact = [q for q in queries if q.kind == "exact"]
    variant = [q for q in queries if q.kind == "variant"]
    assert lab.evaluate(keyword, exact)["recall"] == 1.0
    assert lab.evaluate(vector, variant)["recall"] > lab.evaluate(keyword, variant)["recall"]
    scores = {
        n: lab.evaluate(s, queries)["mrr"]
        for n, s in {"keyword": keyword, "vector": vector, "hybrid": hybrid}.items()
    }
    assert max(scores, key=scores.get) == "hybrid"
