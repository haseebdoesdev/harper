"""Lab 02: improve a prompt by measuring it.

Run the demo:  uv run python modules/02-prompt-and-context-engineering/labs/lab02_prompt_optimizer/solution.py
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import re
import tempfile
from collections import defaultdict
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, Field
from ticket_simulator import simulated_classifier, simulated_optimizer

from aiprep import LLM, LLMError, get_llm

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
        return hashlib.sha256(self.text.encode()).hexdigest()[:8]

    @property
    def variables(self) -> set[str]:
        return set(PLACEHOLDER.findall(self.text))

    def render(self, **values: str) -> str:
        if values.keys() != self.variables:
            raise ValueError(f"template needs {sorted(self.variables)}, got {sorted(values)}")
        # One pass, so a value that contains {{ticket}} is left alone.
        return PLACEHOLDER.sub(lambda m: values[m.group(1)], self.text)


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
    if not examples:
        raise ValueError("cannot evaluate on zero examples")

    def answer(example: Example) -> str:
        try:
            return classify(llm, template, example.text)
        except LLMError as e:
            return f"<error: {e}>"

    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(answer, examples))
    failures = [Failure(e, a) for e, a in zip(examples, answers, strict=True) if a != e.label]
    return Report(len(examples), failures)


# Step 3: three sets of data


def split(
    examples: Sequence[Example], seed: int = 0
) -> tuple[list[Example], list[Example], list[Example]]:
    """Train, validation and test (50/25/25), with every label represented in proportion."""
    by_label: dict[str, list[Example]] = defaultdict(list)
    for example in sorted(examples, key=lambda e: e.id):
        by_label[example.label].append(example)
    rng = random.Random(seed)
    train, val, test = [], [], []
    for label in sorted(by_label):
        group = by_label[label]
        rng.shuffle(group)
        half, quarter = len(group) // 2, len(group) // 4
        train += group[:half]
        val += group[half : half + quarter]
        test += group[half + quarter :]
    return train, val, test


# Step 4: let a model propose the next prompt


OPTIMIZER_SYSTEM = """You improve prompts for a classifier.

Look for the pattern behind the failures and fix that. Write general rules in plain words. Do not
paste the failing texts into the prompt: it will be judged on texts you have not seen.
Keep every {{placeholder}} exactly as it is."""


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
    failures = "\n".join(
        f"- {json.dumps(f.example.text)}: said {f.got!r}, should be {f.example.label!r}"
        for f in report.failures[:max_failures]
    )
    tried = "\n\n".join(
        f'<tried accuracy="{a.train.accuracy:.0%}">\n{a.template.text}\n</tried>'
        for a in history
        if not a.accepted
    )
    return (
        f"<current_prompt>\n{template.text}\n</current_prompt>\n\n"
        f"It gets {report.accuracy:.0%} right. Failures:\n{failures}\n\n"
        + (f"These rewrites did not help:\n{tried}\n\n" if tried else "")
        + "Write a better prompt."
    )


def propose(
    llm: LLM, template: PromptTemplate, report: Report, history: Sequence[Attempt] = ()
) -> PromptTemplate:
    prompt = build_optimizer_prompt(template, report, history)
    candidate = PromptTemplate(llm.parse(prompt, Proposal, system=OPTIMIZER_SYSTEM).prompt)
    if candidate.variables != template.variables:
        raise LLMError(
            f"proposal uses {sorted(candidate.variables)}, not {sorted(template.variables)}"
        )
    return candidate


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
    train_report = evaluate(task_llm, template, train)
    val_report = evaluate(task_llm, template, val)
    result = Optimization(template, val_report.accuracy)
    for _ in range(rounds):
        if not train_report.failures:
            break  # Nothing left to learn from.
        try:
            candidate = propose(optimizer_llm, result.best, train_report, result.history)
        except LLMError:
            continue  # An unusable proposal costs one round, not the whole run.
        new_train = evaluate(task_llm, candidate, train)
        new_val = evaluate(task_llm, candidate, val)
        accepted = new_val.accuracy > result.val_accuracy
        result.history.append(Attempt(candidate, new_train, new_val, accepted))
        if accepted:
            result.best, result.val_accuracy = candidate, new_val.accuracy
            train_report = new_train
    return result


# Step 6: a registry


class PromptRegistry:
    """Prompt versions as files, plus a pointer to the one in production.

    <root>/<name>/<version>.json   never changes once written
    <root>/<name>/current          the promoted version
    """

    def __init__(self, root: str | Path):
        self.root = Path(root)

    def save(self, name: str, template: PromptTemplate, metrics: Mapping[str, float]) -> str:
        path = self.root / name / f"{template.version}.json"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            record = {"text": template.text, "metrics": dict(metrics)}
            path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        return template.version

    def load(self, name: str, version: str = "") -> PromptTemplate:
        """The given version, or the promoted one."""
        if not version:
            version = (self.root / name / "current").read_text(encoding="utf-8").strip()
        path = self.root / name / f"{version}.json"
        template = PromptTemplate(json.loads(path.read_text(encoding="utf-8"))["text"])
        if template.version != version:
            raise ValueError(f"{path} was edited after it was saved")
        return template

    def promote(self, name: str, version: str) -> None:
        """Point production at a saved version. Rolling back is promoting an older one."""
        self.load(name, version)  # Fail now, not in production.
        pointer = self.root / name / "current"
        temporary = pointer.with_suffix(".tmp")
        temporary.write_text(version + "\n", encoding="utf-8")
        os.replace(temporary, pointer)  # Atomic: readers never see half a file.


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
