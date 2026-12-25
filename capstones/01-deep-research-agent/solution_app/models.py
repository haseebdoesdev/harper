"""Data that moves between the stages. Provided: you do not need to change it."""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import BaseModel, Field

from aiprep import Usage

# --- What the model writes. Kept separate from what our code trusts. ---


class PlanDraft(BaseModel):
    questions: list[str] = Field(description="Self-contained sub-questions, most important first")


class Finding(BaseModel):
    claim: str = Field(description="One fact that helps answer the question, in your own words")
    quote: str = Field(description="The exact sentence from the document that supports the claim")
    source_id: str = Field(description="The id of the document the quote comes from")


class NotesDraft(BaseModel):
    findings: list[Finding]
    gaps: list[str] = Field(description="Parts of the question the documents did not answer")


class Section(BaseModel):
    heading: str
    body: str = Field(description="Paragraphs separated by blank lines, each citing evidence")


class ReportDraft(BaseModel):
    title: str
    answer: str = Field(description="The direct answer in one short paragraph, citing evidence")
    sections: list[Section]
    limitations: list[str] = Field(description="What the evidence does not settle")


# --- What our code builds. ---


@dataclass(frozen=True)
class Document:
    id: str
    title: str
    text: str


@dataclass(frozen=True)
class SearchResult:
    source_id: str
    title: str
    snippet: str
    score: float


@dataclass(frozen=True)
class Question:
    id: str
    text: str


@dataclass
class Notes:
    """The outcome of researching one question. `rejected` holds findings that failed checks."""

    question: Question
    findings: list[Finding] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    rejected: list[Finding] = field(default_factory=list)
    error: str = ""


@dataclass(frozen=True)
class Evidence:
    """A verified finding with an id the writer can cite, such as E3."""

    id: str
    claim: str
    quote: str
    source_id: str


@dataclass
class ResearchResult:
    question: str
    questions: list[Question]
    notes: list[Notes]
    evidence: list[Evidence]
    draft: ReportDraft
    markdown: str
    usage: Usage
