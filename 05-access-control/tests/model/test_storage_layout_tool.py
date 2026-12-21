"""Module 05 - storage-layout checker used for upgrade safety (CTL-35). Test IDs SL-PY-xx."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("check_layout", ROOT / "tools" / "storage-layout" / "check_layout.py")
check_layout = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_layout)

SNAPSHOT = json.loads((ROOT / "contracts" / "storage-layouts" / "ProgrammeConfig.json").read_text(encoding="utf-8"))


def v(label, slot, offset, typ, size, ns=""):
    return {"label": label, "slot": str(slot), "offset": offset, "type": typ, "bytes": str(size), "namespace": ns}


OLD = [v("a", 0, 0, "uint256", 32), v("b", 1, 0, "uint16", 2), v("c", 1, 2, "uint64", 8)]


def test_SL_PY_01_identical_and_appended_layouts_compatible():
    assert check_layout.compare(OLD, OLD) == []
    assert check_layout.compare(OLD, [*OLD, v("d", 2, 0, "bytes32", 32)]) == []


def test_SL_PY_02_insertion_detected():
    new = [
        v("a", 0, 0, "uint256", 32),
        v("x", 1, 0, "uint256", 32),
        v("b", 2, 0, "uint16", 2),
        v("c", 2, 2, "uint64", 8),
    ]
    problems = check_layout.compare(OLD, new)
    assert any(p.startswith("RENAMED slot 1+0: b -> x") for p in problems)
    assert any(p.startswith("MOVED c") for p in problems)


def test_SL_PY_03_type_change_and_removal_detected():
    assert check_layout.compare(OLD, [v("a", 0, 0, "int256", 32), *OLD[1:]])[0].startswith("TYPE_CHANGED a")
    assert check_layout.compare(OLD, OLD[:2])[0].startswith("REMOVED c")


def test_SL_PY_04_namespaced_storage_may_be_added():
    ns = v("openzeppelin.storage.X.y", 123456789, 0, "uint64", 8, "erc7201(openzeppelin.storage.X)")
    assert check_layout.compare(OLD, [*OLD, ns]) == []


def test_SL_PY_05_raw_forge_output_is_normalised():
    raw = {
        "storage": [{"astId": 1, "contract": "C", "label": "a", "offset": 0, "slot": "0", "type": "t_uint256"}],
        "types": {"t_uint256": {"encoding": "inplace", "label": "uint256", "numberOfBytes": "32"}},
    }
    assert check_layout.normalize(raw) == [v("a", 0, 0, "uint256", 32)]


def test_SL_PY_06_committed_snapshot_is_the_expected_v1_layout():
    labels = [e["label"] for e in SNAPSHOT["storage"] if not e["namespace"]]
    assert labels == ["_roles", "couponBps", "maturity", "termsHash", "noticeCount"]
