"""The shape of `dossier.yaml`, and the token arithmetic from module 14. Provided.

`dossier.yaml` holds the facts that several documents share. Keeping them in one place is what
lets a script notice when two documents disagree.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from aiprep.types import Usage


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a misspelled key is an error, not ignored


class Requirement(Strict):
    id: str = Field(pattern=r"^R\d+$")
    text: str
    target: str  # must contain a number, or the word "never"
    met_by: list[str]  # component ids
    verified_by: list[str]  # eval ids


class Component(Strict):
    id: str
    uses_model: bool = False  # does a model decide what happens in here?
    handles: list[Literal["untrusted_input", "private_data", "external_action"]] = []


class Eval(Strict):
    id: str = Field(pattern=r"^E\d+$")
    measures: str
    threshold: str
    cases: int = Field(gt=0)


class Threat(Strict):
    id: str = Field(pattern=r"^T\d+$")
    component: str
    severity: Literal["high", "medium", "low"]
    attack: str
    mitigation: str
    enforced_by: Literal["code", "person", "prompt"]
    tested_by: list[str]  # eval ids


class Workload(Strict):
    name: str
    model: str
    runs_per_day: int = Field(gt=0)
    peak_factor: float = Field(ge=1)
    system_tokens: int = Field(ge=0)
    task_tokens: int = Field(ge=0)
    steps: int = Field(ge=1)
    output_tokens: int = Field(ge=0)
    tool_result_tokens: int = Field(ge=0)
    seconds_per_step: float = Field(gt=0)


class Quota(Strict):
    """Per minute, for one model. Input counts uncached tokens only."""

    requests: int = Field(gt=0)
    input_tokens: int = Field(gt=0)
    output_tokens: int = Field(gt=0)


class Claims(Strict):
    """What the documents tell the reader. Checked against the model."""

    monthly_cost_usd: float
    peak_concurrency: float


class Stage(Strict):
    name: str
    traffic_percent: float = Field(ge=0, le=100)
    gate: list[str]  # eval ids that must pass before moving on
    rollback: str


class Facts(Strict):
    system: str
    monthly_budget_usd: float = Field(gt=0)
    requirements: list[Requirement]
    components: list[Component]
    workloads: list[Workload]
    quotas: dict[str, Quota]  # by model
    claims: Claims
    evals: list[Eval]
    threats: list[Threat]
    rollout: list[Stage]


@dataclass(frozen=True)
class Dossier:
    folder: Path
    facts: Facts
    documents: dict[str, str]  # file name -> text, for every .md in the folder
    adrs: dict[str, str]  # file name -> text, for every .md in adrs/


def usage_per_run(w: Workload) -> Usage:
    """Tokens for one run, history resent on every call, with prompt caching."""
    growth = w.output_tokens + w.tool_result_tokens
    prompts = [w.system_tokens + w.task_tokens + k * growth for k in range(w.steps)]
    return Usage(sum(prompts), w.steps * w.output_tokens, w.system_tokens + sum(prompts[:-1]))
