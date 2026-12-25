"""A scripted stand-in for a real model, so the project runs with no API key. Provided.

It is not intelligent. It searches for the question it is given, reads the first two
results and copies out the sentences that share the most words with the question.
"""

from __future__ import annotations

import json
import re

from aiprep import Message, ToolCall, call

DEMO_QUESTION = "Should Port Ellery extend its electric ferries to the Northern Line?"

DEMO_PLAN = [
    "What is the battery range and required reserve of the E-Class ferry?",
    "How long is the Northern Line route and how many passengers does it carry?",
    "What would a shore charger at Northgate terminal cost and how long would it take?",
    "What did the city auditor find about the Clean Ferry Programme cost?",
]

STOPWORDS = set(
    "a an and are at by did do does for from how in is it its many much of on or per should "
    "that the to was were what when which who why will with would".split()
)


def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower())) - STOPWORDS


def field(text: str, name: str) -> str:
    return re.search(rf"^.*{name}: (.+)$", text, re.M | re.I)[1].strip()


def offline_model(messages: list[Message]) -> str | ToolCall | list[ToolCall]:
    """Decide what to say from the last user message and the transcript so far."""
    asks = [m.content for m in messages if m.role == "user"]
    task = asks[-1].splitlines()[0]
    if task == "TASK: plan":
        question = field(asks[-1], "Research question")
        return json.dumps({"questions": DEMO_PLAN if question == DEMO_QUESTION else [question]})
    if task == "TASK: follow-up":
        return json.dumps({"questions": []})
    if task == "TASK: research":
        return _research(messages, field(asks[-1], "Question"))
    if task == "TASK: extract":
        return _extract(messages, field(asks[-1], "this question"))
    if task == "TASK: write":
        return _write(asks[-1])
    raise ValueError(f"the offline model does not know how to handle {task!r}")


def _research(messages: list[Message], question: str) -> str | ToolCall | list[ToolCall]:
    results = [m.content for m in messages if m.role == "tool"]
    if not results:
        return call("search_library", query=question)
    if len(results) == 1:
        ids = re.findall(r"^id: (.+)$", results[0], re.M)[:2]
        return [call("read_document", source_id=i) for i in ids] or "Nothing found."
    return "I have read the relevant documents."


def _extract(messages: list[Message], question: str) -> str:
    wanted = words(question)
    scored = []
    for m in messages:
        document = re.match(r'<document id="(.+?)">\n(.*)</document>', m.content, re.S)
        if m.role != "tool" or not document:
            continue
        body = " ".join(line for line in document[2].splitlines() if not line.startswith("#"))
        for sentence in re.split(r"(?<=\.)\s+", body.strip()):
            overlap = len(wanted & words(sentence))
            if overlap >= 2 and not sentence.startswith("Published"):
                scored.append((overlap, sentence.strip(), document[1]))
    scored.sort(key=lambda s: -s[0])
    findings = [{"claim": s, "quote": s, "source_id": i} for _, s, i in scored[:4]]
    return json.dumps({"findings": findings, "gaps": [] if findings else [question]})


def _write(prompt: str) -> str:
    question = field(prompt, "Research question")
    evidence = re.findall(r"^\[(E\d+)\] \((.+?)\) (.+?) \"", prompt, re.M)
    by_source: dict[str, list[str]] = {}
    for evidence_id, source, claim in evidence:
        by_source.setdefault(source, []).append(f"{claim} [{evidence_id}]")
    first_id, _, first_claim = evidence[0]
    return json.dumps(
        {
            "title": question,
            "answer": f"The closest evidence found: {first_claim} [{first_id}]",
            "sections": [
                {"heading": source.replace("-", " ").capitalize(), "body": " ".join(claims)}
                for source, claims in by_source.items()
            ],
            "limitations": [
                "Written offline by a script that copies evidence and draws no conclusions."
            ],
        }
    )
