"""Lab 02: improve a prompt by measuring it. Follow README.md."""

from __future__ import annotations

import hashlib  # noqa: F401
import json
import os  # noqa: F401
import random  # noqa: F401
import re
import tempfile
from collections import defaultdict  # noqa: F401
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor  # noqa: F401
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, Field  # noqa: F401
from ticket_simulator import simulated_classifier, simulated_optimizer

from aiprep import LLM, LLMError, get_llm  # noqa: F401

DATA = Path(__file__).parent / "tickets.json"
PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")


@dataclass(frozen=True)
class Example:
    id: str
    text: str
    label: str


class Classification(BaseModel):
    label: str


class Proposal(BaseModel):
    diagnosis: str = Field(description="The pattern behind the failures, in one or two sentences")
    prompt: str = Field(description="The complete new prompt, including its {{placeholders}}")


# Step 1: templates with an identity


@dataclass(frozen=True)
class PromptTemplate:
    """Text with {{placeholders}}. The version comes from the text, so it can never be stale."""

    text: str

    @property
    def version(self) -> str:
        """Identifies this exact text."""
        raise NotImplementedError("Step 1: the first 8 hex digits of the text's SHA-256")

    @property
    def variables(self) -> set[str]:
        """The placeholder names in the text."""
        raise NotImplementedError("Step 1: the names inside {{...}}")

    def render(self, **values: str) -> str:
        """Fill in every placeholder. Raise ValueError if a value is missing or unexpected."""
        raise NotImplementedError("Step 1: check the names, then substitute in one pass")


# Step 2: a score, and the failures behind it


@dataclass(frozen=True)
class Failure:
    example: Example
    got: str


@dataclass(frozen=True)
class Report:
    total: int
    failures: list[Failure]

    @property
    def accuracy(self) -> float:
        return 1 - len(self.failures) / self.total


def classify(llm: LLM, template: PromptTemplate, text: str) -> str:
    prompt = template.render(ticket=text)
    return llm.parse(prompt, Classification).label.strip().lower()


def evaluate(llm: LLM, template: PromptTemplate, examples: Sequence[Example]) -> Report:
    """Score a template. A reply that cannot be used is a failure, not a crash."""
    raise NotImplementedError("Step 2: classify every example and collect the failures")


# Step 3: three sets of data


def split(
    examples: Sequence[Example], seed: int = 0
) -> tuple[list[Example], list[Example], list[Example]]:
    """Train, validation and test (50/25/25), with every label represented in proportion."""
    raise NotImplementedError("Step 3: a stratified, repeatable split")


# Step 4: let a model propose the next prompt


# Step 4: tell the optimizer how to improve a prompt without memorising the failures.
OPTIMIZER_SYSTEM = ""


@dataclass(frozen=True)
class Attempt:
    template: PromptTemplate
    train: Report
    val: Report
    accepted: bool


def build_optimizer_prompt(
    template: PromptTemplate, report: Report, history: Sequence[Attempt], max_failures: int = 10
) -> str:
    """Show the current prompt, a sample of its training failures, and what was already tried."""
    raise NotImplementedError("Step 4: current prompt, failures, rejected attempts")


def propose(
    llm: LLM, template: PromptTemplate, report: Report, history: Sequence[Attempt] = ()
) -> PromptTemplate:
    """Ask for a better template. Raise LLMError if its placeholders are not the same."""
    raise NotImplementedError("Step 4: ask for a Proposal and check its placeholders")


# Step 5: the loop


@dataclass
class Optimization:
    best: PromptTemplate
    val_accuracy: float
    history: list[Attempt] = field(default_factory=list)


def optimize(
    task_llm: LLM,
    optimizer_llm: LLM,
    template: PromptTemplate,
    train: Sequence[Example],
    val: Sequence[Example],
    rounds: int = 5,
) -> Optimization:
    """Hill-climb: keep a proposal only if it scores strictly better on validation data."""
    raise NotImplementedError("Step 5: propose, measure, keep or discard")


# Step 6: a registry


class PromptRegistry:
    """Prompt versions as files, plus a pointer to the one in production.

    <root>/<name>/<version>.json   never changes once written
    <root>/<name>/current          the promoted version
    """

    def __init__(self, root: str | Path):
        self.root = Path(root)

    def save(self, name: str, template: PromptTemplate, metrics: Mapping[str, float]) -> str:
        """Store a template with its scores and return its version. Never overwrites."""
        raise NotImplementedError("Step 6: write the version file once")

    def load(self, name: str, version: str = "") -> PromptTemplate:
        """The given version, or the promoted one."""
        raise NotImplementedError("Step 6: read a version and verify it")

    def promote(self, name: str, version: str) -> None:
        """Point production at a saved version. Rolling back is promoting an older one."""
        raise NotImplementedError("Step 6: check the version, then replace the pointer atomically")


def load_examples() -> list[Example]:
    return [Example(**row) for row in json.loads(DATA.read_text(encoding="utf-8"))]


def main() -> None:
    # Only used when no provider is configured.
    offline_task, offline_optimizer = simulated_classifier(), simulated_optimizer()
    task_llm = get_llm(fallback=lambda history: offline_task.complete(history))
    optimizer_llm = get_llm(fallback=lambda history: offline_optimizer.complete(history))

    train, val, test = split(load_examples())
    baseline = PromptTemplate("What kind of support ticket is this?\n\n<ticket>{{ticket}}</ticket>")
    result = optimize(task_llm, optimizer_llm, baseline, train, val)

    print(f"{'version':10} {'train':>6} {'val':>6}")
    print(f"{baseline.version:10} {evaluate(task_llm, baseline, train).accuracy:6.0%} ", end="")
    print(f"{evaluate(task_llm, baseline, val).accuracy:6.0%}  baseline")
    for a in result.history:
        verdict = "accepted" if a.accepted else "rejected"
        print(f"{a.template.version:10} {a.train.accuracy:6.0%} {a.val.accuracy:6.0%}  {verdict}")

    test_accuracy = evaluate(task_llm, result.best, test).accuracy
    print(f"\nBest prompt, {test_accuracy:.0%} on the {len(test)} held-out tickets:\n")
    print(result.best.text)

    with tempfile.TemporaryDirectory() as folder:
        registry = PromptRegistry(folder)
        metrics = {"val": result.val_accuracy, "test": test_accuracy}
        version = registry.save("ticket-classifier", result.best, metrics)
        registry.promote("ticket-classifier", version)
        print(f"\nPromoted {registry.load('ticket-classifier').version}")


if __name__ == "__main__":
    main()
