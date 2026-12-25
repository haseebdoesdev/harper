import shutil
from pathlib import Path

import pytest
import yaml

HERE = Path(__file__).parent


@pytest.fixture
def folder(tmp_path):
    """A copy of the worked example that a test may damage."""
    return Path(shutil.copytree(HERE / "example", tmp_path / "dossier"))


def edit(folder, change):
    path = folder / "dossier.yaml"
    facts = yaml.safe_load(path.read_text(encoding="utf-8"))
    change(facts)
    path.write_text(yaml.safe_dump(facts), encoding="utf-8")


def replace(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def by_id(items, wanted):
    return next(i for i in items if i["id"] == wanted)


# Milestone 1: loading


def test_m1_loads_the_example(lab):
    d = lab.load_dossier(HERE / "example")
    assert d.facts.system.startswith("Corvid")
    assert set(lab.DOCUMENTS) <= set(d.documents)
    assert len(d.adrs) == 5


def test_m1_unreadable_dossiers_raise_a_clear_error(lab, folder, tmp_path):
    with pytest.raises(lab.DossierError, match="does not exist"):
        lab.load_dossier(tmp_path / "nowhere")
    edit(folder, lambda f: (f.pop("claims"), f["requirements"][0].update(targets="typo")))
    with pytest.raises(lab.DossierError) as e:
        lab.load_dossier(folder)
    assert "claims" in str(e.value) and "requirements.0.targets" in str(e.value)
    (folder / "dossier.yaml").write_text("system: [unclosed", encoding="utf-8")
    with pytest.raises(lab.DossierError, match="YAML"):
        lab.load_dossier(folder)


# The two dossiers in the repository


def test_the_example_passes_every_check(lab):
    assert not any(lab.check_dossier(lab.load_dossier(HERE / "example")).values())


def test_an_unfilled_template_loads_but_fails(lab):
    results = lab.check_dossier(lab.load_dossier(HERE / "templates"))
    assert all(results.values())


# Milestone 2: documents and traceability


def test_m2_missing_and_unfinished_documents(lab, folder):
    (folder / "05-evals.md").unlink()
    replace(folder / "06-rollout.md", "Venlo", "TODO")
    replace(folder / "adrs/0003-single-investigator.md", "9 cents", "TODO cents")
    edit(folder, lambda f: f["evals"].append(dict(f["evals"][0], measures="TODO")))
    problems = "\n".join(lab.check_documents(lab.load_dossier(folder)))
    for expected in ("05-evals.md", "06-rollout.md", "0003", "dossier.yaml", "E1 is used twice"):
        assert expected in problems


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"target": "very fast"}, "measurable"),
        ({"met_by": []}, "not met"),
        ({"verified_by": []}, "not verified"),
        ({"met_by": ["ghost"]}, "ghost"),
        ({"verified_by": ["E99"]}, "E99"),
    ],
)
def test_m2_broken_requirements(lab, folder, change, expected):
    edit(folder, lambda f: by_id(f["requirements"], "R4").update(change))
    problems = lab.check_traceability(lab.load_dossier(folder))
    assert len(problems) == 1 and "R4" in problems[0] and expected in problems[0]


def test_m2_never_is_measurable(lab, folder):
    edit(folder, lambda f: by_id(f["requirements"], "R4").update(target="Never"))
    assert lab.check_traceability(lab.load_dossier(folder)) == []


def test_m2_facts_and_documents_must_agree(lab, folder):
    replace(folder / "01-requirements.md", "| R7 |", "| R70 |")
    edit(folder, lambda f: f["components"].append({"id": "read"}))  # part of "reader"
    problems = lab.check_traceability(lab.load_dossier(folder))
    assert len(problems) == 2
    assert "R7" in problems[0] and "component read " in problems[1]


def test_m2_a_component_must_be_in_a_diagram_not_just_the_text(lab, folder):
    replace(folder / "02-architecture.md", "```mermaid", "```text")
    assert len(lab.check_traceability(lab.load_dossier(folder))) == 7


# Milestone 3: decisions


@pytest.mark.parametrize(
    ("file", "old", "new", "expected"),
    [
        ("0004-limits-in-the-action-service.md", "## Context", "## Background", "Context"),
        ("0004-limits-in-the-action-service.md", "We will put", "Someone could put", "We will"),
        ("0004-limits-in-the-action-service.md", "revisit", "keep", "revisit"),
        ("0001-one-agent-for-everything.md", "- A fixed", "A fixed", "option"),
        ("0001-one-agent-for-everything.md", "by ADR 2", "by ADR 20", "ADR 20"),
    ],
)
def test_m3_weak_records(lab, folder, file, old, new, expected):
    replace(folder / "adrs" / file, old, new)
    problems = lab.check_adrs(lab.load_dossier(folder))
    assert len(problems) == 1 and file in problems[0] and expected in problems[0]


def test_m3_enough_accepted_records(lab, folder):
    (folder / "adrs/0005-people-as-the-fallback.md").unlink()
    problems = lab.check_adrs(lab.load_dossier(folder))
    assert len(problems) == 1 and problems[0].startswith("3 accepted")


# Milestone 4: capacity and cost


def test_m4_estimate(lab):
    e = lab.estimate(lab.load_dossier(HERE / "example").facts)
    assert e.monthly_cost_usd == pytest.approx(7780.17)
    assert e.peak_concurrency == pytest.approx(3.5139, abs=1e-3)
    assert e.quota_use["claude-opus-5-6"] == pytest.approx(0.034453, abs=1e-5)


def test_m4_workloads_on_one_model_share_its_quota(lab, folder):
    edit(folder, lambda f: f["workloads"].append(dict(f["workloads"][1], name="again")))
    e = lab.estimate(lab.load_dossier(folder).facts)
    assert e.quota_use["claude-opus-5-6"] == pytest.approx(2 * 0.034453, abs=1e-5)


def test_m4_claims_must_match_the_model(lab, folder):
    edit(folder, lambda f: f["claims"].update(monthly_cost_usd=7600))  # within 5%
    assert lab.check_costs(lab.load_dossier(folder)) == []
    edit(folder, lambda f: f["claims"].update(monthly_cost_usd=5000, peak_concurrency=9))
    assert len(lab.check_costs(lab.load_dossier(folder))) == 2


def test_m4_budget_quota_and_prices(lab, folder):
    def tighten(f):
        f["monthly_budget_usd"] = 5000
        f["quotas"]["claude-opus-5-6"]["output_tokens"] = 15_000  # 92% used at peak
        del f["quotas"]["claude-sonnet-5-6"]

    edit(folder, tighten)
    problems = "\n".join(lab.check_costs(lab.load_dossier(folder)))
    assert "budget" in problems and "92%" in problems
    assert "no quota given for claude-sonnet-5-6" in problems
    edit(folder, lambda f: f["workloads"][0].update(model="mystery-1"))
    assert "mystery-1" in lab.check_costs(lab.load_dossier(folder))[0]


# Milestone 5: threats and rollout


def test_m5_the_dangerous_combination(lab, folder):
    everything = ["untrusted_input", "private_data", "external_action"]
    edit(folder, lambda f: by_id(f["components"], "reader").update(handles=everything))
    problems = lab.check_threats(lab.load_dossier(folder))
    assert len(problems) == 1 and "reader" in problems[0]
    # The review desk also has all three, but a person decides there, not a model.


def test_m5_untrusted_input_needs_a_threat(lab, folder):
    edit(
        folder,
        lambda f: by_id(f["components"], "investigator")["handles"].append("untrusted_input"),
    )
    problems = lab.check_threats(lab.load_dossier(folder))
    assert len(problems) == 1 and "investigator" in problems[0]


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"enforced_by": "prompt"}, "prompt"),
        ({"tested_by": []}, "no eval"),
        ({"tested_by": ["E42"]}, "E42"),
        ({"component": "ghost"}, "ghost"),
    ],
)
def test_m5_weak_controls(lab, folder, change, expected):
    edit(folder, lambda f: by_id(f["threats"], "T3").update(change))
    problems = lab.check_threats(lab.load_dossier(folder))
    assert len(problems) == 1 and expected in problems[0]


def test_m5_a_prompt_is_acceptable_for_lesser_threats(lab, folder):
    edit(folder, lambda f: by_id(f["threats"], "T5").update(enforced_by="prompt", tested_by=[]))
    assert lab.check_threats(lab.load_dossier(folder)) == []


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (lambda s: s[2].update(traffic_percent=10), "grow"),
        (lambda s: s.pop(), "100%"),
        (lambda s: s[1].update(gate=[]), "gate"),
        (lambda s: s[1].update(gate=["E9"]), "E9"),
        (lambda s: s[1].update(rollback=" "), "rollback"),
        (lambda s: s.__delitem__(slice(0, 3)), "at least 3"),
        (lambda s: s.clear(), "at least 3"),
    ],
)
def test_m5_rollout(lab, folder, change, expected):
    edit(folder, lambda f: change(f["rollout"]))
    assert expected in "\n".join(lab.check_rollout(lab.load_dossier(folder)))
