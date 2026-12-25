import json
from collections import Counter
from pathlib import Path

import pytest

from aiprep import FakeLLM, LLMError

HERE = Path(__file__).parent
LONG = "Open Settings, choose Security, then select the option you need."


def ticket(lab, id="t1", customer="c1", question="How do I log in?", answer=LONG, rating=5):
    return lab.Ticket(id, customer, question, answer, rating)


def test_rejection_reasons(lab):
    assert lab.rejection_reason(ticket(lab)) is None
    assert lab.rejection_reason(ticket(lab, question="  ")) == "empty question"
    assert lab.rejection_reason(ticket(lab, answer="idk")) == "answer too short"
    assert lab.rejection_reason(ticket(lab, rating=2)) == "low rating"
    assert lab.rejection_reason(ticket(lab, rating=4)) is None


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("Write to dana.lee+x@mail.example.co.uk.", "Write to [EMAIL]."),
        ("Call +1 415 555 0134 today", "Call [PHONE] today"),
        ("Card 4242 4242 4242 4242 failed", "Card [CARD] failed"),
        ("Card 4242-4242-4242-4242, me@x.io", "Card [CARD], [EMAIL]"),
        ("Order 1234567890123456 is late", "Order 1234567890123456 is late"),
        ("Valid for 30 minutes in 2026", "Valid for 30 minutes in 2026"),
    ],
)
def test_scrub_pii(lab, raw, clean):
    assert lab.scrub_pii(raw) == clean


def test_deduplicate_prefers_higher_rating_and_keeps_order(lab):
    tickets = [
        ticket(lab, "a", question="How do I reset my password?", rating=4),
        ticket(lab, "b", question="Where are my invoices?", rating=4),
        ticket(lab, "c", question="how do I reset my password", rating=5),
    ]
    assert [t.id for t in lab.deduplicate(tickets)] == ["b", "c"]


def test_deduplicate_keeps_first_on_a_tie(lab):
    tickets = [ticket(lab, "a"), ticket(lab, "b")]
    assert [t.id for t in lab.deduplicate(tickets)] == ["a"]


def test_remove_contamination(lab):
    tickets = [ticket(lab, "a"), ticket(lab, "b", question="Where are my invoices?")]
    left = lab.remove_contamination(tickets, (q for q in ["how do i log in"]))
    assert [t.id for t in left] == ["b"], "check every ticket, even if questions is an iterator"


def test_split_keeps_customers_apart_and_is_stable(lab):
    tickets = [ticket(lab, f"t{i}", customer=f"c{i % 200}") for i in range(600)]
    train, validation = lab.split_by_customer(tickets, 0.2)
    assert len(train) + len(validation) == 600
    assert not {t.customer for t in train} & {t.customer for t in validation}
    assert 0.1 < len(validation) / 600 < 0.3

    _, again = lab.split_by_customer(list(reversed(tickets))[:300], 0.2)
    assert {t.id for t in again} <= {t.id for t in validation}, "adding data moved a customer"


def test_example_format(lab):
    example = lab.to_example(ticket(lab))
    assert set(example) == {"prompt", "completion"}
    assert [m["role"] for m in example["prompt"]] == ["system", "user"]
    assert example["completion"] == [{"role": "assistant", "content": LONG}]


def test_labels_cover_only_the_answer_and_its_end_marker(lab):
    example = {
        "prompt": [{"role": "user", "content": "hi there"}],
        "completion": [{"role": "assistant", "content": "hello you"}],
    }
    tokens, labels = lab.render_with_labels(example)
    assert tokens == [
        "<|user|>", "hi", "there", "<|end|>", "<|assistant|>", "hello", "you", "<|end|>",
    ]  # fmt: skip
    assert labels == [-100] * 5 + ["hello", "you", "<|end|>"]


def test_grade_requires_every_check(lab):
    def verdict(tone, answers):
        return lab.Grade(correct_tone=tone, answers_question=answers, reason="x")

    llm = FakeLLM([verdict(True, True), verdict(True, False), verdict(False, True)])
    assert [lab.grade(llm, ticket(lab)) for _ in range(3)] == [True, False, False]
    assert "How do I log in?" in llm.requests[0]["messages"][0].content
    with pytest.raises(LLMError):
        lab.grade(FakeLLM(["looks good to me"]), ticket(lab))


def test_build_dataset_accounts_for_every_ticket(lab):
    tickets = lab.load_tickets(HERE / "raw_tickets.jsonl")
    questions = json.loads((HERE / "eval_questions.json").read_text(encoding="utf-8"))
    llm = FakeLLM(
        lambda m: lab.Grade(
            correct_tone=True, answers_question="CSV" not in m[-1].content, reason="x"
        )
    )
    report = lab.build_dataset(tickets, questions, llm)
    kept = report.train + report.validation
    assert len(kept) + report.dropped.total() == len(tickets)
    assert report.dropped == Counter(
        {
            "near duplicate": 2,
            "answer too short": 1,
            "empty question": 1,
            "in evaluation set": 1,
            "rejected by reviewer": 1,
        }
    )
    text = " ".join(t.question + t.answer for t in kept)
    assert "@" not in text and "4242" not in text and "555" not in text


def test_reviewer_runs_last_and_never_sees_pii(lab):
    tickets = [
        ticket(lab, "a", question="Reach me at me@x.io please"),
        ticket(lab, "b", answer="idk"),
        ticket(lab, "c", question="Reach me at you@x.io please"),
    ]
    llm = FakeLLM(lambda _: lab.Grade(correct_tone=True, answers_question=True, reason="x"))
    lab.build_dataset(tickets, [], llm)
    assert len(llm.requests) == 1, "filter and deduplicate before paying for reviews"
    assert "me@x.io" not in llm.requests[0]["messages"][0].content


def test_write_jsonl_round_trips(lab, tmp_path):
    path = tmp_path / "out.jsonl"
    lab.write_jsonl([ticket(lab, question="Où est ma facture ?"), ticket(lab, "b")], path)
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 2 and rows[0]["prompt"][1]["content"] == "Où est ma facture ?"
