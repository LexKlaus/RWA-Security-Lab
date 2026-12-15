"""Consistency rules for the threat model.

Each rule returns findings as (rule_id, message). Errors fail validation; warnings are reported only.
Rule catalogue (also documented in the Module 01 README, section 9):
  V-01 schema           V-02 unique ids          V-03 referential integrity
  V-04 STRIDE coverage  V-05 boundary/flow/asset coverage
  V-06 residual <= inherent                       V-07 defence in depth for High/Critical risks
  V-08 no orphan controls; every requirement implemented by a control
  V-09 implemented controls carry evidence        V-10 every lab module (01-10) has threats
  W-01 (warning) components with no threat
"""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

import jsonschema

from tmtool import SCHEMA_PATH
from tmtool.model import STRIDE, index, rating, score

Finding = tuple[str, str]
COLLECTIONS = (
    "stakeholders",
    "zones",
    "components",
    "trust_boundaries",
    "data_flows",
    "assumptions",
    "assets",
    "threats",
    "controls",
    "requirements",
)


def _schema(m: dict[str, Any]) -> list[Finding]:
    with open(SCHEMA_PATH, encoding="utf-8") as fh:
        schema = json.load(fh)
    validator = jsonschema.Draft202012Validator(schema)
    return [
        ("V-01", f"schema: {'/'.join(str(p) for p in e.absolute_path) or '<root>'}: {e.message}")
        for e in sorted(validator.iter_errors(m), key=lambda e: list(map(str, e.absolute_path)))
    ]


def _unique_ids(m: dict[str, Any]) -> list[Finding]:
    out: list[Finding] = []
    seen: Counter[str] = Counter()
    for coll in COLLECTIONS:
        ids = [x["id"] for x in m.get(coll, [])]
        for dup, n in Counter(ids).items():
            if n > 1:
                out.append(("V-02", f"{coll}: id {dup} appears {n} times"))
        seen.update(set(ids))
    for dup, n in seen.items():
        if n > 1:
            out.append(("V-02", f"id {dup} is used in more than one collection"))
    return out


def _refs(m: dict[str, Any]) -> list[Finding]:
    ix = {c: index(m.get(c, [])) for c in COLLECTIONS}
    out: list[Finding] = []

    def need(kind: str, ref: str, where: str) -> None:
        if ref not in ix[kind]:
            out.append(("V-03", f"{where} references unknown {kind[:-1]} {ref}"))

    for c in m["components"]:
        need("zones", c["zone"], c["id"])
    for tb in m["trust_boundaries"]:
        for z in tb["between"]:
            need("zones", z, tb["id"])
    for df in m["data_flows"]:
        need("components", df["source"], df["id"])
        need("components", df["target"], df["id"])
        for b in df["boundaries"]:
            need("trust_boundaries", b, df["id"])
        for a in df["data"]:
            need("assets", a, df["id"])
    for a in m["assets"]:
        need("stakeholders", a["owner"], a["id"])
        for loc in a["locations"]:
            need("components", loc, a["id"])
    for t in m["threats"]:
        need("components", t["component"], t["id"])
        for f in t["flows"]:
            need("data_flows", f, t["id"])
        for b in t["boundaries"]:
            need("trust_boundaries", b, t["id"])
        for a in t["assets"]:
            need("assets", a, t["id"])
        for c in t["controls"]:
            need("controls", c, t["id"])
    for c in m["controls"]:
        for r in c["requirements"]:
            need("requirements", r, c["id"])
    return out


def _stride(m: dict[str, Any]) -> list[Finding]:
    present = {t["stride"] for t in m["threats"]}
    return [("V-04", f"no threat in STRIDE category {s}") for s in STRIDE if s not in present]


def _coverage(m: dict[str, Any]) -> list[Finding]:
    out: list[Finding] = []
    tb_used = {b for t in m["threats"] for b in t["boundaries"]}
    df_used = {f for t in m["threats"] for f in t["flows"]}
    asset_used = {a for t in m["threats"] for a in t["assets"]}
    out += [
        ("V-05", f"trust boundary {tb['id']} has no threat") for tb in m["trust_boundaries"] if tb["id"] not in tb_used
    ]
    out += [("V-05", f"data flow {df['id']} has no threat") for df in m["data_flows"] if df["id"] not in df_used]
    out += [
        ("V-05", f"{a['criticality']} asset {a['id']} has no threat")
        for a in m["assets"]
        if a["criticality"] in {"Critical", "High"} and a["id"] not in asset_used
    ]
    return out


def _residual(m: dict[str, Any]) -> list[Finding]:
    out: list[Finding] = []
    for t in m["threats"]:
        r = t["target_residual"]
        if r["likelihood"] > t["likelihood"] or r["impact"] > t["impact"]:
            out.append(("V-06", f"{t['id']} target residual exceeds inherent rating"))
    return out


def _defence_in_depth(m: dict[str, Any]) -> list[Finding]:
    ctl = index(m["controls"])
    out: list[Finding] = []
    for t in m["threats"]:
        if rating(score(t["likelihood"], t["impact"])) not in {"High", "Critical"}:
            continue
        types = {ctl[c]["type"] for c in t["controls"] if c in ctl}
        if "preventive" not in types:
            out.append(("V-07", f"{t['id']} is High/Critical but has no preventive control"))
        if not types & {"detective", "corrective"}:
            out.append(("V-07", f"{t['id']} is High/Critical but has no detective or corrective control"))
    return out


def _orphans(m: dict[str, Any]) -> list[Finding]:
    used = {c for t in m["threats"] for c in t["controls"]}
    out = [("V-08", f"control {c['id']} mitigates no threat") for c in m["controls"] if c["id"] not in used]
    covered = {r for c in m["controls"] for r in c["requirements"]}
    out += [
        ("V-08", f"requirement {r['id']} is implemented by no control")
        for r in m["requirements"]
        if r["id"] not in covered
    ]
    return out


def _evidence(m: dict[str, Any]) -> list[Finding]:
    return [
        ("V-09", f"control {c['id']} is '{c['status']}' but has no evidence")
        for c in m["controls"]
        if c["status"] in {"implemented", "partial"} and not c.get("evidence")
    ]


def _modules(m: dict[str, Any]) -> list[Finding]:
    modules = {t["module"] for t in m["threats"]} | {c["module"] for c in m["controls"]}
    return [("V-10", f"lab module {n:02d} has no threat or control") for n in range(1, 11) if f"{n:02d}" not in modules]


def warnings(m: dict[str, Any]) -> list[Finding]:
    used = {t["component"] for t in m["threats"]}
    return [
        ("W-01", f"component {c['id']} is not the primary target of any threat")
        for c in m["components"]
        if c["id"] not in used
    ]


def validate(m: dict[str, Any]) -> list[Finding]:
    """Return all errors. Schema errors short-circuit the semantic rules (they assume a well-formed model)."""
    errors = _schema(m)
    if errors:
        return errors
    errors = _unique_ids(m) + _refs(m)
    if errors:
        return errors
    for rule in (_stride, _coverage, _residual, _defence_in_depth, _orphans, _evidence, _modules):
        errors += rule(m)
    return errors
