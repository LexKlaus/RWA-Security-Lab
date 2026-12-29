"""Module 01 security test cases (IDs TM-T-xx). See 01-threat-modeling/README.md section 9."""

import re

import pytest
from tmtool import REPO_ROOT
from tmtool.model import STRIDE, rating, score
from tmtool.render import dfd_mermaid, outputs, risk_register_csv
from tmtool.validate import validate


def rules(findings):
    return {r for r, _ in findings}


# ---------- Positive: the committed model is complete and consistent ----------


def test_TM_T_01_model_is_valid(model):
    assert validate(model) == []


def test_TM_T_02_all_stride_categories_covered(model):
    assert {t["stride"] for t in model["threats"]} == set(STRIDE)


def test_TM_T_03_every_trust_boundary_and_flow_has_threats(model):
    tbs = {b for t in model["threats"] for b in t["boundaries"]}
    dfs = {f for t in model["threats"] for f in t["flows"]}
    assert tbs == {tb["id"] for tb in model["trust_boundaries"]}
    assert dfs == {df["id"] for df in model["data_flows"]}


@pytest.mark.parametrize(
    "lk,im,expected",
    [
        (1, 1, "Low"),
        (2, 2, "Low"),
        (1, 5, "Medium"),
        (3, 3, "Medium"),
        (2, 5, "High"),
        (4, 4, "High"),
        (3, 5, "High"),
        (4, 5, "Critical"),
        (5, 5, "Critical"),
    ],
)
def test_TM_T_04_risk_rating_bands(lk, im, expected):
    assert rating(score(lk, im)) == expected


def test_TM_T_05_risk_register_csv_matches_model(model):
    lines = risk_register_csv(model).strip().splitlines()
    assert len(lines) == 1 + len(model["threats"])
    for line in lines[1:]:
        assert line.startswith("R-")


def test_TM_T_06_generated_documents_are_up_to_date(model):
    stale = [
        str(p.relative_to(REPO_ROOT))
        for p, c in outputs(model).items()
        if not p.exists() or p.read_text(encoding="utf-8") != c
    ]
    assert stale == [], f"run `make threat-model` to regenerate: {stale}"


def test_TM_T_16_dfd_contains_every_flow_and_boundary(model):
    mmd = dfd_mermaid(model)
    for df in model["data_flows"]:
        assert f'|"{df["id"]} ' in mmd
    for tb in model["trust_boundaries"]:
        assert tb["id"] in mmd


@pytest.mark.parametrize("doc", ["ARCHITECTURE.md", "THREAT_MODEL.md"])
def test_TM_T_17_handwritten_docs_reference_every_trust_boundary(model, doc):
    text = (REPO_ROOT / doc).read_text(encoding="utf-8")
    missing = [tb["id"] for tb in model["trust_boundaries"] if tb["id"] not in text]
    assert missing == []


def test_TM_T_18_model_contains_only_fictional_identifiers(model):
    blob = repr(model)
    # Real ISINs: 2 letters, 9 alphanumerics, 1 check digit. The lab uses the non-ISIN form "SIM-xxxx".
    assert not re.search(r"\b[A-Z]{2}[A-Z0-9]{9}[0-9]\b", blob)
    assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", blob), "no e-mail addresses in the model"
    assert not re.search(r"0x[0-9a-fA-F]{64}", blob), "no private keys or raw hashes in the model"
    assert "Example Issuer Bank" in blob and "Example Custody Trust" in blob


# Controls with executed-test evidence, phase by phase. Changing a status means changing this list on purpose.
VERIFIED_CONTROLS = {
    "implemented": {
        "CTL-33",  # Phase 1
        *{"CTL-08", "CTL-09", "CTL-10", "CTL-11", "CTL-12", "CTL-13"},  # Phase 2
        *{"CTL-01", "CTL-02", "CTL-03", "CTL-04", "CTL-05", "CTL-06", "CTL-07", "CTL-35", "CTL-37"},  # Phase 3
        *{"CTL-14", "CTL-15", "CTL-16", "CTL-17", "CTL-18", "CTL-19", "CTL-20", "CTL-39"},  # Phase 4
        *{"CTL-21", "CTL-22", "CTL-23", "CTL-24", "CTL-25", "CTL-26", "CTL-34"},  # Phase 5
    },
    "partial": {"CTL-27", "CTL-28", "CTL-31", "CTL-32", "CTL-36", "CTL-38", "CTL-40", "CTL-41", "CTL-42"},
}


def test_TM_T_19_control_status_not_overstated(model):
    for status, expected in VERIFIED_CONTROLS.items():
        actual = {c["id"] for c in model["controls"] if c["status"] == status}
        assert actual == expected, f"{status} controls changed without updating the evidence list"
    register = (REPO_ROOT / "docs/risk-assessments/risk-register.md").read_text(encoding="utf-8")
    assert "current residual risk equals the inherent risk" in register
    # No threat may show a target residual while one of its controls is still partial or planned.
    status = {c["id"]: c["status"] for c in model["controls"]}
    for t in model["threats"]:
        if any(status[c] != "implemented" for c in t["controls"]):
            assert f"| {t['id'].replace('TM-', 'R-')} |" in register


# ---------- Negative: the validator detects broken models (it is a control itself) ----------


def test_TM_T_07_dangling_control_reference_detected(model):
    model["threats"][0]["controls"].append("CTL-99")
    assert "V-03" in rules(validate(model))


def test_TM_T_08_invalid_stride_category_rejected(model):
    model["threats"][0]["stride"] = "Phishing"
    assert "V-01" in rules(validate(model))


def test_TM_T_09_residual_above_inherent_detected(model):
    t = model["threats"][0]
    t["target_residual"] = {"likelihood": 5, "impact": 5}
    t["likelihood"], t["impact"] = 2, 2
    assert "V-06" in rules(validate(model))


def test_TM_T_10_high_risk_without_detective_control_detected(model):
    t = next(t for t in model["threats"] if t["id"] == "TM-001")
    t["controls"] = ["CTL-36"]  # preventive only
    assert "V-07" in rules(validate(model))


def test_TM_T_11_orphan_control_detected(model):
    model["controls"].append(dict(model["controls"][0], id="CTL-98"))
    assert "V-08" in rules(validate(model))


def test_TM_T_12_implemented_control_without_evidence_detected(model):
    c = next(c for c in model["controls"] if c["id"] == "CTL-29")  # still planned, no evidence
    c["status"] = "implemented"
    assert "V-09" in rules(validate(model))


def test_TM_T_13_uncovered_trust_boundary_detected(model):
    model["threats"] = [t for t in model["threats"] if "TB-09" not in t["boundaries"]]
    findings = validate(model)
    assert any(r == "V-05" and "TB-09" in m for r, m in findings)


def test_TM_T_14_numeric_framework_ids_rejected(model):
    # Regression: unquoted YAML 8.20 becomes the float 8.2 (a different ISO control).
    c = next(c for c in model["controls"] if c["id"] == "CTL-33")
    c["mappings"]["ISO"] = [8.31, 8.2]
    assert "V-01" in rules(validate(model))


def test_TM_T_15_duplicate_id_detected(model):
    model["threats"].append(dict(model["threats"][0]))
    assert "V-02" in rules(validate(model))


def test_TM_T_20_narrative_summary_matches_model(model):
    """THREAT_MODEL.md is hand-written; its headline numbers must match the model."""
    from collections import Counter

    text = (REPO_ROOT / "THREAT_MODEL.md").read_text(encoding="utf-8")
    crit = Counter(a["criticality"] for a in model["assets"])
    inh = Counter(rating(score(t["likelihood"], t["impact"])) for t in model["threats"])
    status = Counter(c["status"] for c in model["controls"])
    expected = [
        f"| Components / trust boundaries / data flows | {len(model['components'])} / "
        f"{len(model['trust_boundaries'])} / {len(model['data_flows'])} |",
        f"| Assets | {len(model['assets'])} ({crit['Critical']} Critical, {crit['High']} High) |",
        f"| Threats | {len(model['threats'])} (",
        f"| Inherent ratings | Critical {inh['Critical']}, High {inh['High']}, "
        f"Medium {inh['Medium']}, Low {inh['Low']} |",
        f"| Controls | {len(model['controls'])} ({status['implemented']} implemented, {status['partial']} partial, "
        f"{status['planned']} planned) |",
        f"| Security requirements | {len(model['requirements'])} (",
    ]
    for line in expected:
        assert line in text, f"THREAT_MODEL.md out of date: expected {line!r}"
