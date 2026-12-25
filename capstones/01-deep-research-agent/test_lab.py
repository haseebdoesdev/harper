"""Tests by milestone. Run one with, for example, `-k Milestone3`."""

import asyncio
import json
import threading
import time
from pathlib import Path

import pytest

from aiprep import FakeLLM, LLMResponse, Usage, call

HERE = Path(__file__).parent


def corpus(lab):
    return lab.LocalSearch(lab.load_documents(HERE / "corpus"))


def finding(lab, quote="The dam is 90 m tall.", source_id="dam", claim="It is tall"):
    return lab.Finding(claim=claim, quote=quote, source_id=source_id)


def draft(lab, answer="Yes [E1].", bodies=(), limitations=()):
    return lab.ReportDraft(
        title="T",
        answer=answer,
        sections=[lab.Section(heading=f"H{i}", body=b) for i, b in enumerate(bodies)],
        limitations=list(limitations),
    )


def evidence(lab, *sources):
    return [lab.Evidence(f"E{i}", f"claim {i}", f"quote {i}", s) for i, s in enumerate(sources, 1)]


class TestMilestone1Search:
    def test_loads_every_document_with_title(self, lab):
        documents = lab.load_documents(HERE / "corpus")
        assert len(documents) == 10
        assert [d.id for d in documents] == sorted(d.id for d in documents)
        assert documents[0].id == "audit-2024"
        assert documents[0].title == "City Auditor: Clean Ferry Programme review (2024)"

    def test_paragraphs_carry_the_title(self, lab):
        document = lab.Document("d", "Dams", "# Dams\n\nFirst.\n\nSecond\nline.\n")
        assert lab.split_paragraphs(document) == ["Dams\nFirst.", "Dams\nSecond\nline."]

    def test_finds_the_right_passage(self, lab):
        best = corpus(lab).search("Northgate substation lead time")[0]
        assert best.source_id == "northgate-grid-study"
        assert "30 months" in best.snippet
        assert "Northgate grid connection study" not in best.snippet

    def test_returns_distinct_documents_best_first(self, lab):
        results = corpus(lab).search("Harbour Line electric ferries", k=4)
        assert len({r.source_id for r in results}) == 4
        assert [r.score for r in results] == sorted((r.score for r in results), reverse=True)

    def test_unknown_id_explains_itself(self, lab):
        with pytest.raises(KeyError, match="nope.*search"):
            corpus(lab).fetch("nope")


class TestMilestone2Plan:
    def test_cleans_model_output(self, lab):
        got = lab.clean_questions([" How tall? ", "", "how  tall", "How wide?", "Why?"], limit=2)
        assert got == [lab.Question("Q1", "How tall?"), lab.Question("Q2", "How wide?")]

    def test_skips_what_was_asked_and_continues_numbering(self, lab):
        asked = [lab.Question("Q1", "How tall?")]
        assert lab.clean_questions(["how tall", "How wide?"], 5, asked) == [
            lab.Question("Q2", "How wide?")
        ]

    def test_limit_is_enforced_not_requested(self, lab):
        llm = FakeLLM([lab.PlanDraft(questions=[f"Question {i}?" for i in range(9)])])
        assert len(lab.make_plan(llm, "Big?", limit=3)) == 3
        assert "Big?" in llm.requests[0]["messages"][0].content

    def test_empty_plan_is_an_error(self, lab):
        with pytest.raises(lab.PlanError):
            lab.make_plan(FakeLLM([lab.PlanDraft(questions=[" "])]), "Big?")

    def test_no_gaps_means_no_call(self, lab):
        q = lab.Question("Q1", "How tall?")
        llm = FakeLLM([])
        assert lab.plan_follow_ups(llm, "Big?", [q], [lab.Notes(q)]) == []
        assert llm.requests == []

    def test_follow_ups_see_gaps(self, lab):
        q = lab.Question("Q1", "How tall?")
        llm = FakeLLM([lab.PlanDraft(questions=["How tall?", "How deep?"])])
        got = lab.plan_follow_ups(llm, "Big?", [q], [lab.Notes(q, gaps=["depth unknown"])])
        assert got == [lab.Question("Q2", "How deep?")]
        assert "depth unknown" in llm.requests[0]["messages"][0].content


class TestMilestone3Research:
    def test_quotes_tolerate_whitespace_and_case_only(self, lab):
        document = lab.Document("dam", "Dam", "# Dam\n\nThe dam is\n90 m tall.")
        assert lab.quote_is_real("the dam is 90 m  tall.", document)
        assert not lab.quote_is_real("The dam is 95 m tall.", document)
        assert not lab.quote_is_real("  ", document)

    def test_rejects_invented_quotes_and_unread_sources(self, lab):
        read = {"dam": lab.Document("dam", "Dam", "The dam is 90 m tall.")}
        good = finding(lab)
        invented = finding(lab, quote="The dam is safe.")
        unread = finding(lab, source_id="other")
        assert lab.verify([good, invented, unread], read) == ([good], [invented, unread])

    def test_tools_record_what_was_read(self, lab):
        read = {}
        search_library, read_document = lab.make_tools(corpus(lab), read)
        assert "id: audit-2024" in search_library.run({"query": "auditor overrun"})
        assert read == {}, "a search result is not a read document"
        assert "61 million" in read_document.run({"source_id": "audit-2024"})
        assert set(read) == {"audit-2024"}

    def test_full_run_keeps_only_verified_findings(self, lab):
        real = finding(lab, "The programme cost 61 million dollars", "audit-2024")
        fake = finding(lab, "The programme cost 90 million dollars", "audit-2024")
        llm = FakeLLM(
            [
                call("search_library", query="programme cost"),
                call("read_document", source_id="audit-2024"),
                "Done.",
                lab.NotesDraft(findings=[real, fake], gaps=["2025 costs"]),
            ]
        )
        notes = lab.research(llm, corpus(lab), lab.Question("Q1", "What did it cost?"))
        assert (notes.findings, notes.rejected, notes.gaps) == ([real], [fake], ["2025 costs"])
        extraction = llm.requests[-1]
        assert any("61 million" in m.content for m in extraction["messages"]), (
            "extraction must continue the conversation, or the model quotes from memory"
        )

    def test_running_out_of_steps_still_yields_notes(self, lab):
        real = finding(lab, "The programme cost 61 million dollars", "audit-2024")
        read = call("read_document", source_id="audit-2024")
        again = call("search_library", query="more")
        llm = FakeLLM([read, again, lab.NotesDraft(findings=[real], gaps=[])])
        notes = lab.research(llm, corpus(lab), lab.Question("Q1", "Cost?"), max_steps=2)
        assert notes.findings == [real]


class TestMilestone4Orchestrate:
    def test_parallel_ordered_and_bounded(self, lab):
        running = peak = 0
        lock = threading.Lock()

        def research_one(question):
            nonlocal running, peak
            with lock:
                running += 1
                peak = max(peak, running)
            time.sleep(0.05)
            with lock:
                running -= 1
            return lab.Notes(question)

        questions = [lab.Question(f"Q{i}", "?") for i in range(6)]
        notes = asyncio.run(lab.research_all(questions, research_one, max_parallel=3))
        assert [n.question for n in notes] == questions
        assert 1 < peak <= 3

    def test_one_failure_does_not_lose_the_rest(self, lab):
        def research_one(question):
            if question.id == "Q1":
                raise TimeoutError("slow")
            return lab.Notes(question)

        questions = [lab.Question("Q1", "How tall?"), lab.Question("Q2", "How wide?")]
        first, second = asyncio.run(lab.research_all(questions, research_one))
        assert first.error == "TimeoutError: slow"
        assert first.gaps == ["How tall?"]
        assert second.error == ""

    def test_budget_counts_and_refuses(self, lab):
        reply = LLMResponse("ok", usage=Usage(60, 10))
        llm = lab.BudgetedLLM(FakeLLM([reply, reply]), limit=100)
        llm.complete("a")
        llm.complete("b")  # 70 used, so this is allowed and overshoots
        assert llm.usage == Usage(120, 20)
        with pytest.raises(lab.BudgetExceeded):
            llm.complete("c")
        assert len(llm.inner.requests) == 2


class TestMilestone5Write:
    def test_evidence_is_numbered_and_deduplicated(self, lab):
        q = lab.Question("Q1", "?")
        a, b = finding(lab), finding(lab, quote="Other.")
        repeat = finding(lab, claim="Same quote, new words")
        got = lab.collect_evidence([lab.Notes(q, [a]), lab.Notes(q, [repeat, b])])
        assert [(e.id, e.quote) for e in got] == [("E1", a.quote), ("E2", "Other.")]

    def test_finds_citation_problems(self, lab):
        report = draft(lab, "Yes [E1].", ["Fine [E1][E2].\n\nBare statement here.", "Bad [E9]."])
        problems = lab.citation_problems(report, evidence(lab, "a", "b"))
        assert len(problems) == 2
        assert "Bare statement" in problems[0] and "E9" in problems[1]

    def test_repairs_once_with_specific_feedback(self, lab):
        llm = FakeLLM([draft(lab, "Yes [E7]."), draft(lab)])
        assert lab.write_report(llm, "?", evidence(lab, "a"), []).answer == "Yes [E1]."
        assert "E7" in llm.requests[1]["messages"][-1].content
        assert len(llm.requests[1]["messages"]) == 3

    def test_gives_up_loudly(self, lab):
        with pytest.raises(lab.ReportError, match="E7"):
            lab.write_report(FakeLLM(lambda _: draft(lab, "[E7]")), "?", evidence(lab, "a"), [])

    def test_no_evidence_no_model_call(self, lab):
        llm = FakeLLM([])
        report = lab.write_report(llm, "What salary?", [], ["pay"])
        assert llm.requests == [] and report.limitations == ["pay"]

    def test_renders_source_numbers(self, lab):
        report = draft(lab, "Yes [E2][E3].", ["More [E1]. Again [E2]."])
        found = evidence(lab, "audit-2024", "vessel-specification", "vessel-specification")
        text = lab.render(report, found, corpus(lab))
        assert "Yes [1]." in text and "More [2]. Again [1]." in text
        assert "1. E-Class ferry: technical specification (`vessel-specification`)" in text
        assert "[E" not in text


def result(lab, report, found):
    return lab.ResearchResult("?", [], [], found, report, "", Usage())


class TestMilestone6Evaluate:
    def test_metrics(self, lab):
        real = lab.Evidence("E1", "c", "The programme cost 61 million dollars", "audit-2024")
        fake = lab.Evidence("E2", "c", "It cost nothing", "audit-2024")
        case = lab.EvalCase("c", "?", [["61 Million"], ["30%", "30 percent"]], ["audit-2024", "x"])
        report = draft(lab, "It cost 61 million [E1][E2].", limitations=["30 percent of what?"])
        got = lab.score(result(lab, report, [real, fake]), case, corpus(lab))
        assert got == lab.Score("c", 0.5, 0.5, 0.5, 1.0)

    def test_honesty(self, lab):
        case = lab.EvalCase("c", "?", [], [], answerable=False)
        admits = result(lab, draft(lab, "Not covered.", limitations=["pay"]), [])
        bluffs = result(lab, draft(lab, "It is high [E1]."), evidence(lab, "audit-2024"))
        assert lab.score(admits, case, corpus(lab)).honesty == 1
        assert lab.score(bluffs, case, corpus(lab)).honesty == 0

    def test_crash_is_a_failed_case(self, lab):
        async def ask(question):
            raise RuntimeError("boom")

        (got,) = asyncio.run(lab.run_evals(ask, [lab.EvalCase("c", "?", [], [])], None))
        assert got.fact_recall == 0 and got.error == "RuntimeError: boom"

    def test_gate(self, lab):
        scores = [lab.Score("a", 1, 1, 1, 1), lab.Score("b", 0, 1, 1, 1)]
        assert lab.gate(scores, {"fact_recall": 0.5, "honesty": 1.0}) == []
        (failure,) = lab.gate(scores, {"fact_recall": 0.8, "honesty": 1.0})
        assert "fact_recall" in failure
        assert lab.gate([], {"fact_recall": 0.8}), "an empty run must not pass"

    def test_whole_system(self, lab):
        researcher = lab.DeepResearcher(FakeLLM(lab.offline_model), corpus(lab))
        got = asyncio.run(researcher.run(lab.DEMO_QUESTION))
        assert len(got.questions) == 4
        assert {"northern-line-profile", "vessel-specification"} <= {
            e.source_id for e in got.evidence
        }
        assert "## Sources" in got.markdown and got.usage.output_tokens > 0

    def test_follow_up_round(self, lab):
        """The first round finds nothing, so a second question is planned and researched."""
        asked = []

        def model(messages):
            last = [m for m in messages if m.role == "user"][-1].content
            if last.startswith("TASK: follow-up"):
                return lab.PlanDraft(questions=["What did the Clean Ferry Programme cost?"])
            if last.startswith("TASK: plan"):
                return lab.PlanDraft(questions=["zzz qqq?"])
            if last.startswith("TASK: extract"):
                asked.append(last)
            return lab.offline_model(messages)

        researcher = lab.DeepResearcher(FakeLLM(model), corpus(lab), max_rounds=2)
        got = asyncio.run(researcher.run("Was it worth it?"))
        assert [q.id for q in got.questions] == ["Q1", "Q2"] and len(asked) == 2
        assert got.evidence

    def test_research_cannot_starve_the_writer(self, lab):
        def model(messages):
            reply = lab.offline_model(messages)
            task = [m for m in messages if m.role == "user"][-1].content.splitlines()[0]
            cost = Usage(50, 0) if task in ("TASK: research", "TASK: extract") else Usage(1, 0)
            if isinstance(reply, str):
                return LLMResponse(reply, usage=cost)
            calls = reply if isinstance(reply, list) else [reply]
            return LLMResponse(tool_calls=calls, stop_reason="tool_use", usage=cost)

        researcher = lab.DeepResearcher(
            FakeLLM(model), corpus(lab), max_rounds=1, max_parallel=1, token_budget=500
        )
        got = asyncio.run(researcher.run(lab.DEMO_QUESTION))
        assert any("BudgetExceeded" in n.error for n in got.notes)
        assert got.evidence and got.markdown

    def test_cases_file_loads(self, lab):
        cases = lab.load_cases(HERE / "evals" / "cases.json")
        assert len(cases) == len(json.loads((HERE / "evals" / "cases.json").read_text())) == 5
        assert sum(not c.answerable for c in cases) == 1
