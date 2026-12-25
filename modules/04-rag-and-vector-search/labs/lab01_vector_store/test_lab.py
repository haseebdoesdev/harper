import numpy as np
import pytest

from aiprep import HashEmbedder


class CountingEmbedder(HashEmbedder):
    """Records every text it is asked to embed."""

    def __init__(self):
        super().__init__()
        self.seen = []

    def embed(self, texts):
        self.seen += texts
        return super().embed(texts)


@pytest.fixture
def embedder():
    return CountingEmbedder()


def make_store(lab, embedder):
    s = lab.VectorStore(embedder, "hash-512")
    s.upsert(
        ["refund", "ship", "password"],
        ["refunds go to your card", "orders ship in one day", "reset your password online"],
        [{"team": "billing"}, {"team": "logistics"}, {"team": "accounts"}],
    )
    return s


# Step 1


def test_normalize_gives_unit_rows_without_touching_the_input(lab):
    original = np.array([[3.0, 4.0], [0.0, 0.0]])
    result = lab.normalize(original)
    assert np.allclose(result, [[0.6, 0.8], [0.0, 0.0]])
    assert np.array_equal(original, [[3.0, 4.0], [0.0, 0.0]])


def test_top_k_is_sorted_best_first(lab):
    vectors = np.array([[0.0, 1.0], [1.0, 0.0], [0.6, 0.8], [-1.0, 0.0]])
    result = lab.top_k(np.array([1.0, 0.0]), vectors, 3)
    assert [row for row, _ in result] == [1, 2, 0]
    assert [score for _, score in result] == pytest.approx([1.0, 0.6, 0.0])


def test_top_k_breaks_ties_by_row_and_handles_odd_k(lab):
    same = np.tile([1.0, 0.0], (6, 1))
    query = np.array([1.0, 0.0])
    assert [row for row, _ in lab.top_k(query, same, 3)] == [0, 1, 2]
    assert len(lab.top_k(query, same, 99)) == 6
    assert lab.top_k(query, same, 0) == []
    assert lab.top_k(query, np.empty((0, 2)), 3) == []


# Step 2


def test_upsert_replaces_instead_of_duplicating(lab, embedder):
    store = make_store(lab, embedder)
    store.upsert(["refund"], ["we no longer offer refunds"], [{"team": "legal"}])
    assert len(store) == 3
    hit = store.search("refunds", k=1)[0]
    assert (hit.id, hit.text, hit.metadata) == (
        "refund",
        "we no longer offer refunds",
        {"team": "legal"},
    )


def test_unchanged_text_is_not_embedded_again_but_metadata_updates(lab, embedder):
    store = make_store(lab, embedder)
    embedder.seen.clear()
    embedded = store.upsert(
        ["refund", "ship", "new"],
        ["refunds go to your card", "orders ship in two days", "brand new text"],
        [{"team": "finance"}, {"team": "logistics"}, {}],
    )
    assert embedded == 2
    assert embedder.seen == ["orders ship in two days", "brand new text"]
    assert store.search("refunds", k=1)[0].metadata == {"team": "finance"}
    assert store.search("brand new text", k=1)[0].id == "new"


def test_bad_upserts_are_rejected_and_change_nothing(lab, embedder):
    store = make_store(lab, embedder)
    with pytest.raises(ValueError):
        store.upsert(["a", "b"], ["only one text"])
    with pytest.raises(ValueError):
        store.upsert(["a", "a"], ["one", "two"])
    assert len(store) == 3


def test_failed_embedding_leaves_the_store_usable(lab):
    class Flaky(HashEmbedder):
        broken = False

        def embed(self, texts):
            if self.broken:
                raise ConnectionError("embedding service down")
            return super().embed(texts)

    flaky = Flaky()
    store = lab.VectorStore(flaky, "flaky")
    store.upsert(["a"], ["apples"])
    flaky.broken = True
    with pytest.raises(ConnectionError):
        store.upsert(["a", "b"], ["apricots", "bananas"])
    flaky.broken = False
    assert len(store) == 1
    assert store.search("apples", k=5)[0].text == "apples"


def test_delete_keeps_ids_and_texts_lined_up(lab, embedder):
    store = make_store(lab, embedder)
    assert store.delete(["refund", "never existed"]) == 1
    assert len(store) == 2
    hit = store.search("reset password", k=1)[0]
    assert (hit.id, hit.metadata) == ("password", {"team": "accounts"})
    store.upsert(["ship"], ["parcels leave tomorrow"])
    assert store.search("parcels leave tomorrow", k=1)[0].id == "ship"
    assert store.delete(["ship", "password"]) == 2
    assert store.search("anything") == []
    store.upsert(["again"], ["still works after emptying"])
    assert store.search("works", k=1)[0].id == "again"


# Step 3


def test_filter_runs_before_top_k(lab, embedder):
    store = make_store(lab, embedder)
    # "refund" is the best match overall. Filtering after taking the top 1 would return nothing.
    hits = store.search("refunds to my card", k=1, where=lambda m: m["team"] == "logistics")
    assert [h.id for h in hits] == ["ship"]
    assert store.search("refunds", where=lambda m: False) == []


def test_search_on_an_empty_store(lab, embedder):
    assert lab.VectorStore(embedder, "x").search("hello") == []


def test_scores_are_cosines_even_if_the_embedder_does_not_normalize(lab):
    class Raw:
        def embed(self, texts):
            return np.array([[len(t), 0.0] if "x" in t else [0.0, len(t)] for t in texts], float)

    store = lab.VectorStore(Raw(), "raw")
    store.upsert(["short", "long"], ["x", "y" * 50])
    hits = store.search("xxx", k=2)
    assert [h.id for h in hits] == ["short", "long"]
    assert hits[0].score == pytest.approx(1.0)


# Step 4


def test_save_and_load_round_trip(lab, embedder, tmp_path):
    store = make_store(lab, embedder)
    store.delete(["ship"])
    store.save(tmp_path / "index")
    embedder.seen.clear()
    loaded = lab.VectorStore.load(tmp_path / "index", embedder, "hash-512")
    assert embedder.seen == [], "loading must not re-embed"
    assert loaded.search("card refund") == store.search("card refund")
    loaded.upsert(["extra"], ["a new record"])
    assert len(loaded) == 3


def test_load_refuses_a_different_embedder(lab, embedder, tmp_path):
    store = make_store(lab, embedder)
    store.save(tmp_path)
    with pytest.raises(ValueError, match="hash-512"):
        lab.VectorStore.load(tmp_path, HashEmbedder(), "hash-256")


def test_empty_store_round_trips(lab, embedder, tmp_path):
    lab.VectorStore(embedder, "x").save(tmp_path)
    loaded = lab.VectorStore.load(tmp_path, embedder, "x")
    assert len(loaded) == 0 and loaded.search("hello") == []


# Step 5


def test_kmeans_separates_obvious_clusters(lab):
    rng = np.random.default_rng(1)
    a = rng.normal([5, 0, 0], 0.1, (30, 3))
    b = rng.normal([0, 5, 0], 0.1, (30, 3))
    vectors = lab.normalize(np.vstack([a, b]))
    centroids, labels = lab.kmeans(vectors, 2, seed=3)
    assert centroids.shape == (2, 3)
    assert np.allclose(np.linalg.norm(centroids, axis=1), 1)
    assert len(set(labels[:30])) == len(set(labels[30:])) == 1
    assert labels[0] != labels[30]


def test_kmeans_survives_empty_clusters(lab):
    vectors = np.tile([1.0, 0.0], (5, 1))
    centroids, labels = lab.kmeans(vectors, 3)
    assert not np.isnan(centroids).any()
    assert len(labels) == 5


def test_ivf_trades_recall_for_work(lab):
    vectors = lab.synthetic_vectors(3_050)
    corpus, queries = vectors[:3_000], vectors[3_000:]
    index = lab.IVFIndex(corpus, n_lists=30)

    def measure(n_probe):
        scores, work = [], []
        for q in queries:
            exact = [row for row, _ in lab.top_k(q, corpus, 10)]
            rows, compared = index.search(q, 10, n_probe)
            scores.append(lab.recall(rows, exact))
            work.append(compared)
        return np.mean(scores), np.mean(work)

    recall_1, work_1 = measure(1)
    recall_5, work_5 = measure(5)
    recall_all, work_all = measure(30)
    assert work_1 < 0.2 * len(corpus)
    assert recall_1 > 0.4
    assert recall_1 <= recall_5 <= recall_all
    assert work_1 < work_5 < work_all
    assert recall_all == 1.0 and work_all == len(corpus)


# Step 6


def test_recall(lab):
    assert lab.recall([1, 2, 3], [3, 4, 1, 9]) == 0.5
    assert lab.recall([], [1]) == 0.0


def test_demo_prints_a_table(lab, capsys):
    lab.main()
    assert "recall" in capsys.readouterr().out
