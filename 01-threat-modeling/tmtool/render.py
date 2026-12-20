"""Render generated documents from the model. Output is deterministic so drift can be checked in CI."""

from __future__ import annotations

import csv
import io
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from tmtool import REPO_ROOT
from tmtool.model import STRIDE, index, rating, score

BANNER = (
    "<!-- GENERATED FILE - do not edit by hand. Source: 01-threat-modeling/model/*.yaml. "
    "Regenerate with `make threat-model`. -->\n"
)
DIMS = {"C": "Confidentiality", "I": "Integrity", "A": "Availability", "O": "Ownership records"}


def _row(cells: list[Any]) -> str:
    return "| " + " | ".join(str(c).replace("|", "\\|").replace("\n", " ") for c in cells) + " |"


def _table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = [_row(headers), "|" + "|".join("---" for _ in headers) + "|"]
    lines += [_row(r) for r in rows]
    return "\n".join(lines) + "\n"


def _threat_scores(t: dict[str, Any]) -> tuple[int, str, int, str]:
    inh = score(t["likelihood"], t["impact"])
    res = score(t["target_residual"]["likelihood"], t["target_residual"]["impact"])
    return inh, rating(inh), res, rating(res)


def _current_residual(t: dict[str, Any], ctl: dict[str, dict[str, Any]]) -> str:
    """Honest current state: the rating drops to target only when EVERY listed control is implemented.

    Until then the current residual stays at the inherent rating, and the verified controls are named so progress
    is visible without being overstated.
    """
    statuses = {ctl[c]["status"] for c in t["controls"]}
    if statuses == {"implemented"}:
        return "target (controls implemented)"
    done = [c for c in t["controls"] if ctl[c]["status"] == "implemented"]
    if done:
        pending = [c for c in t["controls"] if ctl[c]["status"] != "implemented"]
        return f"= inherent; verified {', '.join(done)}; pending {', '.join(pending)}"
    return "= inherent (controls not yet verified)"


def heatmap(m: dict[str, Any], residual: bool = False) -> str:
    grid: dict[tuple[int, int], list[str]] = defaultdict(list)
    for t in m["threats"]:
        lk, im = (
            (t["target_residual"]["likelihood"], t["target_residual"]["impact"])
            if residual
            else (t["likelihood"], t["impact"])
        )
        grid[(lk, im)].append(t["id"].replace("TM-", ""))
    rows = []
    for lk in range(5, 0, -1):
        rows.append([f"**L{lk}**"] + [", ".join(grid[(lk, im)]) or "." for im in range(1, 6)])
    return _table(["Likelihood \\ Impact", "I1", "I2", "I3", "I4", "I5"], rows)


def risk_register_md(m: dict[str, Any]) -> str:
    ctl = index(m["controls"])
    threats = sorted(m["threats"], key=lambda t: (-score(t["likelihood"], t["impact"]), t["id"]))
    rows = []
    for t in threats:
        inh, inh_r, res, res_r = _threat_scores(t)
        rows.append(
            [
                t["id"].replace("TM-", "R-"),
                t["title"],
                t["stride"],
                t["component"],
                "".join(t["impact_dims"]),
                t["likelihood"],
                t["impact"],
                f"{inh} {inh_r}",
                ", ".join(t["controls"]),
                f"{res} {res_r}",
                _current_residual(t, ctl),
                f"M{t['module']}",
            ]
        )
    counts = Counter(_threat_scores(t)[1] for t in m["threats"])
    summary = ", ".join(f"{k}: {counts.get(k, 0)}" for k in ("Critical", "High", "Medium", "Low"))
    return (
        BANNER
        + f"# Risk Register - RWA Security Lab ({m['metadata']['status'].split(' - ')[0]})\n\n"
        + f"Model version {m['metadata']['version']}, dated {m['metadata']['date']}. {len(threats)} risks. "
        + f"Inherent rating distribution: {summary}.\n\n"
        + "Scoring: likelihood (L) x impact (I), each 1-5; Critical >= 20, High 10-19, Medium 5-9, Low 1-4. "
        + "See [methodology](methodology.md). Impact dimensions: C confidentiality, I integrity, A availability, "
        + "O ownership-record integrity.\n\n"
        + "> **Read this first.** *Target residual* is the rating the lab expects **after** the listed controls are "
        + "implemented and verified. A risk's *current residual* drops to target only when **every** listed control "
        + "is implemented with executed-test evidence; until then the **current residual risk equals the inherent "
        + "risk**, and the column names the controls already verified. "
        + "Risk IDs R-xxx correspond one-to-one to threats TM-xxx.\n\n"
        + _table(
            [
                "Risk",
                "Title",
                "STRIDE",
                "Component",
                "Dims",
                "L",
                "I",
                "Inherent",
                "Controls",
                "Target residual",
                "Current residual",
                "Module",
            ],
            rows,
        )
        + "\n## Inherent risk heat map (threat numbers)\n\n"
        + heatmap(m)
        + "\n## Target residual heat map (after planned controls are verified)\n\n"
        + heatmap(m, residual=True)
    )


def risk_register_csv(m: dict[str, Any]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(
        [
            "risk_id",
            "threat_id",
            "title",
            "stride",
            "component",
            "impact_dims",
            "likelihood",
            "impact",
            "inherent_score",
            "inherent_rating",
            "controls",
            "target_residual_likelihood",
            "target_residual_impact",
            "target_residual_score",
            "target_residual_rating",
            "module",
        ]
    )
    for t in sorted(m["threats"], key=lambda t: t["id"]):
        inh, inh_r, res, res_r = _threat_scores(t)
        w.writerow(
            [
                t["id"].replace("TM-", "R-"),
                t["id"],
                t["title"],
                t["stride"],
                t["component"],
                "".join(t["impact_dims"]),
                t["likelihood"],
                t["impact"],
                inh,
                inh_r,
                " ".join(t["controls"]),
                t["target_residual"]["likelihood"],
                t["target_residual"]["impact"],
                res,
                res_r,
                t["module"],
            ]
        )
    return buf.getvalue()


def _fmt_map(mp: dict[str, list[Any]], key: str) -> str:
    vals = mp.get(key) or []
    return ", ".join(str(v) for v in vals) or "-"


def control_matrix_md(m: dict[str, Any]) -> str:
    by_ctl: dict[str, list[str]] = defaultdict(list)
    for t in m["threats"]:
        for c in t["controls"]:
            by_ctl[c].append(t["id"])
    rows = []
    for c in m["controls"]:
        rows.append(
            [
                c["id"],
                c["name"],
                c["type"],
                c["layer"],
                f"M{c['module']}",
                c["status"],
                ", ".join(by_ctl[c["id"]]),
                ", ".join(c["requirements"]),
            ]
        )
    maprows = [
        [
            c["id"],
            _fmt_map(c["mappings"], "ISO"),
            _fmt_map(c["mappings"], "CSF"),
            _fmt_map(c["mappings"], "ASVS"),
            _fmt_map(c["mappings"], "API"),
            _fmt_map(c["mappings"], "SCSVS"),
        ]
        for c in m["controls"]
    ]
    verrows = [[c["id"], c["verification"], c.get("evidence", "-")] for c in m["controls"]]
    status = Counter(c["status"] for c in m["controls"])
    return (
        BANNER
        + "# Security Control Matrix - RWA Security Lab\n\n"
        + f"{len(m['controls'])} controls. Status: implemented {status.get('implemented', 0)}, "
        + f"partial {status.get('partial', 0)}, planned {status.get('planned', 0)}.\n\n"
        + "## 1. Controls, threats and requirements\n\n"
        + _table(["Control", "Name", "Type", "Layer", "Module", "Status", "Mitigates", "Requirements"], rows)
        + "\n## 2. Verification and evidence\n\n"
        + _table(["Control", "Verification method", "Evidence"], verrows)
        + "\n## 3. Indicative framework mapping\n\n"
        + "> These mappings are reference points for learning and gap analysis. Mapping a lab control to a "
        + "framework item does **not** mean the lab complies with, or is certified against, that framework. "
        + "ISO = ISO/IEC 27001:2022 Annex A control; CSF = NIST CSF 2.0 category; ASVS = OWASP ASVS 5.0 chapter; "
        + "API = OWASP API Security Top 10 (2023); SCSVS = OWASP Smart Contract Security Verification Standard "
        + "category identifier. Mappings will be reviewed in Module 10.\n\n"
        + _table(
            ["Control", "ISO/IEC 27001:2022", "NIST CSF 2.0", "OWASP ASVS 5.0", "OWASP API Top 10", "OWASP SCSVS"],
            maprows,
        )
    )


def threat_catalogue_md(m: dict[str, Any]) -> str:
    out = [BANNER, "# Threat Catalogue (STRIDE)\n"]
    for s in STRIDE:
        ts = [t for t in m["threats"] if t["stride"] == s]
        out.append(f"\n## {s} ({len(ts)})\n")
        for t in ts:
            inh, inh_r, res, res_r = _threat_scores(t)
            out.append(
                f"\n### {t['id']} - {t['title']}\n\n"
                f"- **Component:** {t['component']}  |  **Flows:** {', '.join(t['flows']) or '-'}  |  "
                f"**Trust boundaries:** {', '.join(t['boundaries'])}\n"
                f"- **Assets:** {', '.join(t['assets'])}  |  **Impact:** "
                f"{', '.join(DIMS[d] for d in t['impact_dims'])}\n"
                f"- **Inherent:** L{t['likelihood']} x I{t['impact']} = {inh} ({inh_r})  |  "
                f"**Target residual:** {res} ({res_r})\n"
                f"- **Controls:** {', '.join(t['controls'])}  |  **Validated in:** Module {t['module']}\n\n"
                f"{t['description']}\n"
            )
    return "".join(out)


def stride_matrix_md(m: dict[str, Any]) -> str:
    comps = [c for c in m["components"]]
    counts = Counter((t["component"], t["stride"]) for t in m["threats"])
    abbrev = {
        "Spoofing": "S",
        "Tampering": "T",
        "Repudiation": "R",
        "Information Disclosure": "I",
        "Denial of Service": "D",
        "Elevation of Privilege": "E",
    }
    rows = [[c["id"], c["layer"]] + [counts.get((c["id"], s), "") or "" for s in STRIDE] for c in comps]
    return (
        BANNER + "# STRIDE x Component Matrix\n\nNumber of threats whose primary target is each component. "
        "Empty rows are components that are only indirectly threatened (see W-01 warnings).\n\n"
        + _table(["Component", "Layer"] + [abbrev[s] for s in STRIDE], rows)
    )


def asset_inventory_md(m: dict[str, Any]) -> str:
    sh = index(m["stakeholders"])
    by_asset: dict[str, list[str]] = defaultdict(list)
    for t in m["threats"]:
        for a in t["assets"]:
            by_asset[a].append(t["id"])
    rows = [
        [
            a["id"],
            a["name"],
            a["type"],
            a["classification"],
            a["criticality"],
            f"{a['confidentiality']}/{a['integrity']}/{a['availability']}/{a['ownership']}",
            sh[a["owner"]]["name"],
            ", ".join(a["locations"]),
            len(by_asset[a["id"]]),
        ]
        for a in m["assets"]
    ]
    shrows = [[s["id"], s["name"], s["interest"]] for s in m["stakeholders"]]
    return (
        BANNER + "# Asset Inventory and Stakeholders\n\n## Assets\n\nSecurity needs are given as "
        "C/I/A/O = confidentiality / integrity / availability / ownership-record integrity (H, M, L).\n\n"
        + _table(
            ["Asset", "Name", "Type", "Classification", "Criticality", "C/I/A/O", "Owner", "Locations", "Threats"], rows
        )
        + "\n## Stakeholders\n\n"
        + _table(["Id", "Stakeholder", "Interest"], shrows)
    )


def trust_boundary_md(m: dict[str, Any]) -> str:
    zones = index(m["zones"])
    out = [BANNER, "# Trust Boundary Analysis\n"]
    for tb in m["trust_boundaries"]:
        flows = [df for df in m["data_flows"] if tb["id"] in df["boundaries"]]
        threats = sorted(
            (t for t in m["threats"] if tb["id"] in t["boundaries"]), key=lambda t: -score(t["likelihood"], t["impact"])
        )
        top = threats[0] if threats else None
        out.append(
            f"\n## {tb['id']} - {tb['name']}\n\n"
            f"**Between:** {zones[tb['between'][0]]['name']} and {zones[tb['between'][1]]['name']}\n\n"
            f"{tb['description']}\n\n"
            f"- **Crossing data flows:** {', '.join(f'{d["id"]} ({d["name"]})' for d in flows) or 'none'}\n"
            f"- **Threats at this boundary:** {', '.join(t['id'] for t in threats)}\n"
        )
        if top:
            s = score(top["likelihood"], top["impact"])
            out.append(f"- **Highest inherent risk:** {top['id']} {top['title']} ({s}, {rating(s)})\n")
    return "".join(out)


def dfd_mermaid(m: dict[str, Any]) -> str:
    zones = index(m["zones"])
    used = {df["source"] for df in m["data_flows"]} | {df["target"] for df in m["data_flows"]}
    comps = [c for c in m["components"] if c["id"] in used]
    lines = ["flowchart LR"]
    for z in m["zones"]:
        members = [c for c in comps if c["zone"] == z["id"]]
        if not members:
            continue
        lines.append(f'  subgraph {z["id"].replace("-", "_")}["{zones[z["id"]]["name"]}"]')
        for c in members:
            shape = ("[(", ")]") if c["id"].startswith("DS-") else ("[", "]")
            lines.append(f'    {c["id"].replace("-", "_")}{shape[0]}"{c["name"]}"{shape[1]}')
        lines.append("  end")
    for df in m["data_flows"]:
        label = f"{df['id']} {'/'.join(df['boundaries'])}"
        lines.append(f'  {df["source"].replace("-", "_")} -->|"{label}"| {df["target"].replace("-", "_")}')
    return "\n".join(lines) + "\n"


def dfd_md(m: dict[str, Any]) -> str:
    return (
        BANNER + "# Data Flow Diagram (generated)\n\nEach subgraph is a trust zone; every edge is a data flow "
        "labelled with its id and the trust boundaries it crosses. Generated from `model/system.yaml`, so it "
        "cannot drift from the threat model.\n\n```mermaid\n" + dfd_mermaid(m) + "```\n"
    )


def security_requirements_md(m: dict[str, Any]) -> str:
    impl: dict[str, list[str]] = defaultdict(list)
    for c in m["controls"]:
        for r in c["requirements"]:
            impl[r].append(c["id"])
    threats_by_ctl: dict[str, set[str]] = defaultdict(set)
    for t in m["threats"]:
        for c in t["controls"]:
            threats_by_ctl[c].add(t["id"])
    out = [
        BANNER,
        "# Security Requirements - RWA Security Lab\n\n",
        "Security requirements are derived from the [threat model](THREAT_MODEL.md) and the project acceptance "
        "criteria (AC-01..AC-10, see [README](README.md#6-acceptance-criteria)). Each requirement is implemented "
        "by one or more controls in the [security control matrix](docs/control-matrix/security-control-matrix.md) "
        "and verified by automated tests in the module listed. MUST = required for the module to be accepted; "
        "SHOULD = expected unless a documented exception exists.\n\n",
        "This file is generated from `01-threat-modeling/model/requirements.yaml` so that requirements, controls "
        "and threats stay traceable; the test suite fails if it drifts.\n",
    ]
    domains: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in m["requirements"]:
        domains[r["domain"]].append(r)
    for d, reqs in domains.items():
        out.append(f"\n## {d}\n\n")
        rows = []
        for r in reqs:
            ctls = impl[r["id"]]
            ths = sorted({t for c in ctls for t in threats_by_ctl[c]})
            rows.append(
                [
                    r["id"],
                    r["priority"],
                    f"**{r['title']}.** {r['statement']}",
                    ", ".join(ctls),
                    ", ".join(ths),
                    ", ".join(r["acceptance"]) or "-",
                    f"M{r['module']}",
                ]
            )
        out.append(_table(["Id", "Priority", "Requirement", "Controls", "Threats", "Acceptance", "Module"], rows))
    return "".join(out)


def outputs(m: dict[str, Any]) -> dict[Path, str]:
    gen = REPO_ROOT / "01-threat-modeling" / "generated"
    return {
        REPO_ROOT / "docs" / "risk-assessments" / "risk-register.md": risk_register_md(m),
        REPO_ROOT / "docs" / "risk-assessments" / "risk-register.csv": risk_register_csv(m),
        REPO_ROOT / "docs" / "control-matrix" / "security-control-matrix.md": control_matrix_md(m),
        REPO_ROOT / "SECURITY_REQUIREMENTS.md": security_requirements_md(m),
        gen / "threat-catalogue.md": threat_catalogue_md(m),
        gen / "stride-matrix.md": stride_matrix_md(m),
        gen / "asset-inventory.md": asset_inventory_md(m),
        gen / "trust-boundary-analysis.md": trust_boundary_md(m),
        gen / "data-flow-diagram.md": dfd_md(m),
        gen / "data-flow-diagram.mmd": dfd_mermaid(m),
    }
