"""Capstone 04: a validator for architecture dossiers. Reference solution.

python solution.py [folder]     check a dossier; defaults to the worked example
"""

from __future__ import annotations

import re
import sys
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import yaml
from dossier_schema import Dossier, Facts, usage_per_run
from pydantic import ValidationError

from aiprep.cost import PRICES, cost_usd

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
    folder = Path(folder)
    path = folder / "dossier.yaml"
    if not path.exists():
        raise DossierError(f"{path} does not exist")
    try:
        facts = Facts.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except yaml.YAMLError as e:
        raise DossierError(f"{path} is not valid YAML: {e}") from e
    except ValidationError as e:
        lines = [f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()]
        raise DossierError("\n".join(lines)) from e

    def read(where: Path) -> dict[str, str]:
        return {p.name: p.read_text(encoding="utf-8") for p in sorted(where.glob("*.md"))}

    return Dossier(folder, facts, read(folder), read(folder / "adrs"))


def check_documents(d: Dossier) -> list[str]:
    """Every document is present and finished, and ids are unique."""
    problems = [f"{name} is missing" for name in DOCUMENTS if name not in d.documents]
    for name, text in {**d.documents, **d.adrs}.items():
        if "TODO" in text:
            problems.append(f"{name} still contains TODO")
    if "TODO" in d.facts.model_dump_json():
        problems.append("dossier.yaml still contains TODO")
    f = d.facts
    for kind, items in (
        ("requirement", f.requirements),
        ("component", f.components),
        ("eval", f.evals),
        ("threat", f.threats),
    ):
        ids = [item.id for item in items]
        problems += [
            f"{kind} id {i} is used twice" for i in sorted({i for i in ids if ids.count(i) > 1})
        ]
    return problems


def _unknown(owner: str, refs: Iterable[str], known: set[str]) -> list[str]:
    return [f"{owner} refers to {ref}, which does not exist" for ref in refs if ref not in known]


def check_traceability(d: Dossier) -> list[str]:
    """Each requirement is measurable, built by something, and verified by something."""
    f = d.facts
    components = {c.id for c in f.components}
    evals = {e.id for e in f.evals}
    problems = []
    for r in f.requirements:
        if not re.search(r"\d|\bnever\b", r.target, flags=re.I):
            problems.append(f"{r.id} has no measurable target: {r.target!r}")
        if not r.met_by:
            problems.append(f"{r.id} is not met by any component")
        if not r.verified_by:
            problems.append(f"{r.id} is not verified by any eval")
        problems += _unknown(r.id, r.met_by, components) + _unknown(r.id, r.verified_by, evals)
        if not re.search(rf"\b{r.id}\b", d.documents.get("01-requirements.md", "")):
            problems.append(f"{r.id} does not appear in 01-requirements.md")
    diagrams = "\n".join(
        re.findall(
            r"^```mermaid\n(.*?)^```", d.documents.get("02-architecture.md", ""), re.M | re.S
        )
    )
    for c in f.components:
        if not re.search(rf"(?<![\w-]){re.escape(c.id)}(?![\w-])", diagrams):
            problems.append(f"component {c.id} is not in any diagram in 02-architecture.md")
    return problems


def check_adrs(d: Dossier) -> list[str]:
    """Decision records are complete, weigh alternatives, and say when to reconsider."""
    problems = []
    accepted = 0
    for name, text in d.adrs.items():
        parts = re.split(r"^## (.+)$", text, flags=re.M)
        sections = {k.strip(): v.strip() for k, v in zip(parts[1::2], parts[2::2], strict=True)}
        problems += [f"{name}: missing section {s}" for s in ADR_SECTIONS if not sections.get(s)]
        status = sections.get("Status", "").lower()
        accepted += status.startswith("accepted")
        if len(re.findall(r"^[-*] ", sections.get("Options considered", ""), flags=re.M)) < 2:
            problems.append(f"{name}: fewer than two options")
        if "we will" not in sections.get("Decision", "").lower():
            problems.append(f"{name}: the decision does not say 'We will ...'")
        if "revisit" not in sections.get("Consequences", "").lower():
            problems.append(f"{name}: the consequences do not say when to revisit the decision")
        replaced_by = re.search(r"superseded by adr (\d+)", status)
        if replaced_by and not any(
            re.search(rf"^# ADR {replaced_by[1]}:", other, flags=re.M) for other in d.adrs.values()
        ):
            problems.append(f"{name}: superseded by ADR {replaced_by[1]}, which does not exist")
    if accepted < MIN_ADRS:
        problems.append(f"{accepted} accepted decision records, need at least {MIN_ADRS}")
    return problems


def estimate(facts: Facts, days: int = 30) -> Estimate:
    """Cost, concurrency and quota use of all workloads together.

    Workloads on the same model share that model's quota, and are assumed to peak together.
    """
    cost = concurrency = 0.0
    per_minute: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0])
    for w in facts.workloads:
        usage = usage_per_run(w)
        peak_per_second = w.runs_per_day / 86_400 * w.peak_factor
        cost += cost_usd(w.model, usage) * w.runs_per_day * days
        concurrency += peak_per_second * w.steps * w.seconds_per_step
        fresh = usage.input_tokens - usage.cached_tokens
        for i, amount in enumerate((w.steps, fresh, usage.output_tokens)):
            per_minute[w.model][i] += peak_per_second * 60 * amount
    use = {}
    for model, (requests, fresh, output) in per_minute.items():
        if quota := facts.quotas.get(model):
            use[model] = max(
                requests / quota.requests,
                fresh / quota.input_tokens,
                output / quota.output_tokens,
            )
    return Estimate(cost, concurrency, use)


def check_costs(d: Dossier) -> list[str]:
    """The numbers in the documents match the model, and fit the budget and the quotas."""
    f = d.facts
    unpriced = sorted({w.model for w in f.workloads} - set(PRICES))
    if unpriced:
        return [f"no price for {m}: add it to aiprep.cost.PRICES" for m in unpriced]
    e = estimate(f)
    problems = []
    for name in ("monthly_cost_usd", "peak_concurrency"):
        claimed, modelled = getattr(f.claims, name), getattr(e, name)
        if abs(claimed - modelled) > CLAIM_TOLERANCE * modelled:
            problems.append(
                f"{name}: documents claim {claimed:,.1f}, the model says {modelled:,.1f}"
            )
    if e.monthly_cost_usd > f.monthly_budget_usd:
        problems.append(
            f"${e.monthly_cost_usd:,.0f} a month is over the ${f.monthly_budget_usd:,.0f} budget"
        )
    for model in sorted({w.model for w in f.workloads}):
        if model not in e.quota_use:
            problems.append(f"no quota given for {model}")
        elif e.quota_use[model] > MAX_QUOTA_USE:
            problems.append(f"{model} uses {e.quota_use[model]:.0%} of its quota at peak")
    return problems


def check_threats(d: Dossier) -> list[str]:
    """No model holds the dangerous combination, and serious threats have real controls."""
    f = d.facts
    evals = {e.id for e in f.evals}
    problems = _unknown(
        "threat model", (t.component for t in f.threats), {c.id for c in f.components}
    )
    threatened = {t.component for t in f.threats}
    for c in f.components:
        if c.uses_model and len(set(c.handles)) == 3:
            problems.append(
                f"{c.id} lets a model combine untrusted input, private data and external actions: split it"
            )
        if c.uses_model and "untrusted_input" in c.handles and c.id not in threatened:
            problems.append(f"{c.id} reads untrusted input but has no threat listed")
    for t in f.threats:
        problems += _unknown(t.id, t.tested_by, evals)
        if t.severity == "high" and t.enforced_by == "prompt":
            problems.append(f"{t.id} is high severity but only a prompt stands in the way")
        if t.severity == "high" and not t.tested_by:
            problems.append(f"{t.id} is high severity but no eval tests it")
    return problems


def check_rollout(d: Dossier) -> list[str]:
    """Traffic grows in gated steps to 100%, and every step can be undone."""
    stages = d.facts.rollout
    evals = {e.id for e in d.facts.evals}
    problems = []
    shares = [s.traffic_percent for s in stages]
    if len(stages) < 3:
        problems.append(f"{len(stages)} rollout stages, need at least 3")
    if any(b <= a for a, b in zip(shares, shares[1:], strict=False)):
        problems.append("traffic must grow at every stage")
    if not shares or shares[-1] != 100:
        problems.append("the last stage must reach 100% of traffic")
    for s in stages:
        if not s.gate:
            problems.append(f"stage {s.name!r} has no gate")
        if not s.rollback.strip():
            problems.append(f"stage {s.name!r} has no rollback")
        problems += _unknown(f"stage {s.name!r}", s.gate, evals)
    return problems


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
