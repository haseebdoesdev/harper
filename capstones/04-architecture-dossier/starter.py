"""Capstone 04: a validator for architecture dossiers. Fill in the milestones; see README.md.

python starter.py [folder]     check a dossier; defaults to the worked example
"""

from __future__ import annotations

import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from dossier_schema import Dossier, Facts

HERE = Path(__file__).parent
DOCUMENTS = (
    "01-requirements.md",
    "02-architecture.md",
    "03-capacity-and-cost.md",
    "04-threat-model.md",
    "05-evals.md",
    "06-rollout.md",
)
ADR_SECTIONS = ("Status", "Context", "Options considered", "Decision", "Consequences")
MIN_ADRS = 4
CLAIM_TOLERANCE = 0.05  # documents may differ from the model by rounding, no more
MAX_QUOTA_USE = 0.8  # leave headroom for bursts and retries


class DossierError(ValueError):
    """The dossier cannot be read at all."""


@dataclass(frozen=True)
class Estimate:
    monthly_cost_usd: float
    peak_concurrency: float
    quota_use: dict[str, float]  # model -> share of its tightest limit used at peak


def load_dossier(folder: str | Path) -> Dossier:
    """Read a dossier folder. Raises DossierError with one line per problem in the YAML."""
    raise NotImplementedError("Milestone 1: read the folder")


def check_documents(d: Dossier) -> list[str]:
    """Every document is present and finished, and ids are unique."""
    raise NotImplementedError("Milestone 2: present and finished")


def _unknown(owner: str, refs: Iterable[str], known: set[str]) -> list[str]:
    return [f"{owner} refers to {ref}, which does not exist" for ref in refs if ref not in known]


def check_traceability(d: Dossier) -> list[str]:
    """Each requirement is measurable, built by something, and verified by something."""
    raise NotImplementedError("Milestone 2: requirements to components to evals")


def check_adrs(d: Dossier) -> list[str]:
    """Decision records are complete, weigh alternatives, and say when to reconsider."""
    raise NotImplementedError("Milestone 3: decision records")


def estimate(facts: Facts, days: int = 30) -> Estimate:
    """Cost, concurrency and quota use of all workloads together.

    Workloads on the same model share that model's quota, and are assumed to peak together.
    """
    raise NotImplementedError("Milestone 4: cost, concurrency, quota")


def check_costs(d: Dossier) -> list[str]:
    """The numbers in the documents match the model, and fit the budget and the quotas."""
    raise NotImplementedError("Milestone 4: claims, budget, quota")


def check_threats(d: Dossier) -> list[str]:
    """No model holds the dangerous combination, and serious threats have real controls."""
    raise NotImplementedError("Milestone 5: trust boundaries and controls")


def check_rollout(d: Dossier) -> list[str]:
    """Traffic grows in gated steps to 100%, and every step can be undone."""
    raise NotImplementedError("Milestone 5: gated stages")


CHECKS = {
    "documents": check_documents,
    "traceability": check_traceability,
    "decisions": check_adrs,
    "capacity and cost": check_costs,
    "threats": check_threats,
    "rollout": check_rollout,
}


def check_dossier(d: Dossier) -> dict[str, list[str]]:
    """Run every check. Keys are areas, values are problems. All empty means it passes."""
    return {area: check(d) for area, check in CHECKS.items()}


def main() -> int:
    """Print a report. Exit code 0 means the dossier passes. Provided."""
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "example"
    try:
        d = load_dossier(folder)
    except DossierError as e:
        print(f"Cannot read the dossier:\n{e}")
        return 2
    print(f"{d.facts.system}\n")
    results = check_dossier(d)
    for area, problems in results.items():
        print(f"[{'FAIL' if problems else ' ok '}] {area}")
        for p in problems:
            print(f"         {p}")
    if not results["capacity and cost"]:
        e = estimate(d.facts)
        print(
            f"\nModel cost   ${e.monthly_cost_usd:,.0f} a month of ${d.facts.monthly_budget_usd:,.0f}"
        )
        print(f"Concurrency  {e.peak_concurrency:.1f} runs at peak")
        for model, share in e.quota_use.items():
            print(f"Quota        {share:.1%} of the tightest limit for {model}")
    return int(any(results.values()))


if __name__ == "__main__":
    sys.exit(main())
