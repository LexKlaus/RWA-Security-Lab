"""Module 05 - the role matrix is consistent with the Solidity sources and the on-chain test (CTL-01, CTL-02).

Test IDs RM-PY-xx. If a privileged function is added to a contract and not to role-matrix.yaml and
RoleMatrix.t.sol, these tests fail.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
MATRIX = yaml.safe_load((ROOT / "05-access-control" / "role-matrix.yaml").read_text(encoding="utf-8"))
SRC = ROOT / "contracts" / "src"
RBAC_TEST = "".join(
    (ROOT / "contracts" / "test" / p).read_text(encoding="utf-8")
    for p in ("governance/RoleMatrix.t.sol", "lifecycle/LifecycleRoleMatrix.t.sol")
)
NINE = {
    "governance_admin",
    "issuer",
    "minter",
    "burner",
    "custodian",
    "compliance_officer",
    "oracle_operator",
    "pauser",
    "auditor",
}
# Functions inherited from OpenZeppelin, guarded there (role admin, proposer, canceller, self, upgrade authority).
INHERITED = {"grantRole", "revokeRole", "upgradeToAndCall", "schedule", "cancel", "updateDelay", "execute"}
FUNC_RE = re.compile(r"function\s+(\w+)\s*\(([^)]*)\)([^{;]*)\{", re.S)


def guarded_functions() -> dict[tuple[str, str], str]:
    """(contract, function) -> guard, for every external/public function with onlyRole(...) or onlySelf."""
    found = {}
    for path in SRC.rglob("*.sol"):
        text = path.read_text(encoding="utf-8")
        contract = re.search(r"^(?:abstract\s+)?contract\s+(\w+)", text, re.M)
        if not contract:
            continue
        for m in FUNC_RE.finditer(text):
            name, _, mods = m.groups()
            if not re.search(r"\b(external|public)\b", mods):
                continue
            role = re.search(r"onlyRole\((\w+)\)", mods)
            if role:
                found[(contract.group(1), name)] = role.group(1)
            elif re.search(r"\bonlySelf\b", mods):
                found[(contract.group(1), name)] = "onlySelf"
    return found


def matrix_functions() -> dict[tuple[str, str], dict]:
    return {(c, f["name"]): f for c, fs in MATRIX["functions"].items() for f in fs}


def test_RM_PY_01_nine_lab_roles_defined():
    assert {r["id"] for r in MATRIX["lab_roles"]} == NINE


def test_RM_PY_02_every_slot_and_role_reference_is_known():
    slots = set(MATRIX["accounts"])
    for meta in MATRIX["accounts"].values():
        assert set(meta["lab_roles"]) <= NINE | {"external"}
    for roles in MATRIX["roles"].values():
        for holders in roles.values():
            assert set(holders) <= slots
    for f in matrix_functions().values():
        assert set(f["holders"]) <= slots, f
    for a, b in MATRIX["conflicts"]:
        assert {a, b} <= NINE


def test_RM_PY_03_every_guarded_solidity_function_is_in_the_matrix_with_the_same_guard():
    listed = matrix_functions()
    missing = [k for k in guarded_functions() if k not in listed]
    assert missing == [], f"add to role-matrix.yaml: {missing}"
    wrong = {k: (g, listed[k]["guard"]) for k, g in guarded_functions().items() if listed[k]["guard"] != g}
    assert wrong == {}


def test_RM_PY_04_every_matrix_function_exists_in_source_or_openzeppelin():
    sources = {p.stem: p.read_text(encoding="utf-8") for p in SRC.rglob("*.sol")}
    for (contract, name), _ in matrix_functions().items():
        if name in INHERITED:
            continue
        assert re.search(rf"function\s+{name}\s*\(", sources[contract]), f"{contract}.{name} not found"


@pytest.mark.parametrize("key", [k for k, f in matrix_functions().items() if f["rbac_test"]])
def test_RM_PY_05_rbac_functions_are_exercised_on_chain(key):
    assert f'"{key[0]}.{key[1]}"' in RBAC_TEST, f"{key} missing from RoleMatrix.t.sol"


def test_RM_PY_06_functions_not_in_the_rbac_test_name_their_tests():
    for key, f in matrix_functions().items():
        if not f["rbac_test"]:
            assert f.get("tested_by"), key


def test_RM_PY_07_static_wiring_has_no_cross_contract_conflict():
    for slot, meta in MATRIX["accounts"].items():
        held = set(meta["lab_roles"])
        for a, b in MATRIX["conflicts"]:
            assert not (a in held and b in held), (slot, a, b)


def test_RM_PY_08_no_eoa_holds_an_admin_role():
    eoas = {s for s, m in MATRIX["accounts"].items() if m["kind"].startswith("eoa")}
    for contract, roles in MATRIX["roles"].items():
        assert not set(roles["DEFAULT_ADMIN_ROLE"]) & eoas, contract
