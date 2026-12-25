import pytest

from aiprep import FakeLLM, Message

DAY = 86_400.0


class Clock:
    now = 1_000_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def store(lab, clock):
    return lab.MemoryStore(clock=clock)


def texts(memories):
    return [m.text for m in memories]


def test_memories_survive_a_restart(lab, tmp_path):
    path = str(tmp_path / "m.db")
    lab.MemoryStore(path).add("ada", "The user likes tea")
    assert texts(lab.MemoryStore(path).all("ada")) == ["The user likes tea"]


def test_users_are_isolated(store):
    mine = store.add("ada", "The user likes tea")
    store.add("bob", "The user likes tea with milk")
    assert texts(store.search("ada", "tea")) == ["The user likes tea"]
    assert store.delete("bob", mine) is False
    assert store.delete("ada", mine) is True


def test_importance_is_clamped(store):
    store.add("ada", "x", importance=99)
    store.add("ada", "y", importance=-1)
    assert [m.importance for m in store.all("ada")] == [10, 1]


def test_search_ranks_by_relevance_then_recency_and_importance(store, clock):
    store.add("ada", "The user drinks green tea", importance=5)
    store.add("ada", "The user drives a van", importance=5)
    assert texts(store.search("ada", "green tea", k=1)) == ["The user drinks green tea"]

    old = store.add("eve", "Project deadline is Friday", importance=5)
    clock.now += 60 * DAY
    new = store.add("eve", "Project deadline is Friday", importance=5)
    assert [m.id for m in store.search("eve", "deadline")] == [new, old]
    vital = store.add("eve", "Project deadline is Friday", importance=10)
    assert store.search("eve", "deadline", k=1)[0].id == vital


def test_search_refreshes_last_used_but_similar_does_not(store, clock):
    store.add("ada", "The user likes tea")
    created = clock.now
    clock.now += 10 * DAY
    store.similar("ada", "tea")
    assert store.all("ada")[0].last_used == created
    store.search("ada", "tea")
    assert store.all("ada")[0].last_used == clock.now


def test_forget_stale_spares_used_and_important(store, clock):
    store.add("ada", "The user asked about buses", importance=2)
    store.add("ada", "The user is allergic to nuts", importance=10)
    store.add("ada", "The user likes tea", importance=2)
    store.add("bob", "Stale but not Ada's", importance=1)
    clock.now += 80 * DAY
    store.search("ada", "likes tea", k=1)
    clock.now += 20 * DAY
    assert store.forget_stale("ada", max_idle_days=90) == 1
    assert texts(store.all("ada")) == ["The user is allergic to nuts", "The user likes tea"]
    assert len(store.all("bob")) == 1


def test_extract_only_reads_user_messages(lab):
    llm = FakeLLM([lab.Extraction(memories=[])])
    lab.extract(llm, [Message.user("I ski"), Message.assistant("You must love snow")])
    sent = llm.requests[0]["messages"][0].content
    assert "I ski" in sent and "snow" not in sent
    assert lab.extract(FakeLLM([]), [Message.assistant("hello")]) == []


def test_first_memory_needs_no_decision(lab, store):
    fact = lab.Candidate(text="The user is vegetarian", importance=8)
    assert lab.remember(FakeLLM([]), store, "ada", fact) == "add"


@pytest.mark.parametrize(
    ("action", "expected"),
    [
        ("add", ["The user is vegetarian", "The user eats fish"]),
        ("replace", ["The user eats fish"]),
        ("delete", []),
        ("skip", ["The user is vegetarian"]),
    ],
)
def test_reconciliation_actions(lab, store, action, expected):
    old = store.add("ada", "The user is vegetarian")
    target = old if action in ("replace", "delete") else None
    llm = FakeLLM([lab.Decision(action=action, target_id=target)])
    fact = lab.Candidate(text="The user eats fish", importance=8)
    assert lab.remember(llm, store, "ada", fact) == action
    assert texts(store.all("ada")) == expected


@pytest.mark.parametrize(
    ("action", "result", "count"), [("replace", "add", 2), ("delete", "skip", 1)]
)
def test_model_cannot_touch_memories_it_was_not_shown(lab, store, action, result, count):
    store.add("ada", "The user is vegetarian")
    other = store.add("bob", "The user is vegetarian")
    llm = FakeLLM([lab.Decision(action=action, target_id=other)])
    fact = lab.Candidate(text="The user eats fish", importance=5)
    assert lab.remember(llm, store, "ada", fact) == result
    assert len(store.all("ada")) == count and len(store.all("bob")) == 1


def test_memory_block(lab, store):
    assert lab.memory_block([]) == ""
    store.add("ada", "The user likes tea")
    assert "- The user likes tea" in lab.memory_block(store.all("ada"))


def test_assistant_recalls_across_sessions(lab, store):
    first = lab.MemoryAssistant(
        FakeLLM(
            [
                "Noted",
                lab.Extraction(
                    memories=[lab.Candidate(text="The user is vegetarian", importance=8)]
                ),
            ]
        ),
        store,
        "ada",
    )
    first.chat("I'm vegetarian")
    assert first.end_session() == ["add"]
    assert first.history == []

    llm = FakeLLM(["Tacos", "Sure", lab.Extraction(memories=[])])
    second = lab.MemoryAssistant(llm, store, "ada")
    second.chat("Suggest a vegetarian dinner")
    second.chat("Another")
    first_turn, second_turn = llm.requests[0], llm.requests[1]
    assert "The user is vegetarian" in first_turn["messages"][-1].content
    assert first_turn["system"] == second_turn["system"]
    assert second_turn["messages"][0].content == first_turn["messages"][0].content

    second.end_session()
    assert "The user is vegetarian" not in llm.requests[2]["messages"][0].content
