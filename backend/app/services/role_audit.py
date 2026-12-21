"""Role audit: compare a live deployment with ``05-access-control/role-matrix.yaml`` (Module 05, CTL-01/02).

On-chain separation of duties only sees roles inside one contract. This audit looks across contracts and
across key assignments (approver sets, custodian signer) and reports:

* MISSING_HOLDER    - a slot the matrix names does not hold its role;
* UNEXPECTED_HOLDER - a known account holds a role the matrix does not give it (critical for admin roles);
* DEPLOYER_RETAINS_ROLE - the deploying key kept any role;
* SOD_CONFLICT      - one address plays two lab roles the matrix lists as conflicting.

The caller supplies ``has_role(contract, role_name, address)``, so the same code audits Anvil (via eth_call)
and synthetic test data.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

import yaml
from eth_utils import keccak

ZERO = "0x0000000000000000000000000000000000000000"
DEFAULT_MATRIX = Path(__file__).resolve().parents[3] / "05-access-control" / "role-matrix.yaml"


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str  # CRITICAL | HIGH | MEDIUM
    contract: str
    role: str
    address: str
    detail: str


def load_matrix(path: Path = DEFAULT_MATRIX) -> dict:
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def role_id(name: str) -> bytes:
    """bytes32 role identifier as OpenZeppelin computes it."""
    return bytes(32) if name == "DEFAULT_ADMIN_ROLE" else keccak(text=name)


def _addresses(slot: str, accounts: dict[str, str | list[str]]) -> list[str]:
    if slot == "anyone":
        return [ZERO]
    value = accounts.get(slot)
    if value is None:
        return []
    return [a.lower() for a in (value if isinstance(value, list) else [value])]


def lab_roles_by_address(matrix: dict, accounts: dict[str, str | list[str]]) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for slot, meta in matrix["accounts"].items():
        for addr in _addresses(slot, accounts):
            out.setdefault(addr, set()).update(r for r in meta["lab_roles"] if r != "external")
    return out


def audit(
    matrix: dict,
    accounts: dict[str, str | list[str]],
    has_role: Callable[[str, str, str], bool],
    extra_candidates: Iterable[str] = (),
) -> list[Finding]:
    findings: list[Finding] = []
    candidates = {a for slot in accounts for a in _addresses(slot, accounts)} | {
        c.lower() for c in extra_candidates
    }
    candidates.discard(ZERO)
    deployer = str(accounts.get("deployer", "")).lower()

    for contract, roles in matrix["roles"].items():
        if contract not in accounts:
            continue
        for role, slots in roles.items():
            expected = {a for s in slots for a in _addresses(s, accounts)}
            for addr in expected:
                if not has_role(contract, role, addr):
                    findings.append(
                        Finding("MISSING_HOLDER", "HIGH", contract, role, addr, f"matrix slot(s) {slots}")
                    )
            for addr in sorted(candidates - expected):
                if has_role(contract, role, addr):
                    if addr == deployer:
                        code, sev = "DEPLOYER_RETAINS_ROLE", "CRITICAL"
                    else:
                        code = "UNEXPECTED_HOLDER"
                        sev = "CRITICAL" if role == "DEFAULT_ADMIN_ROLE" else "HIGH"
                    findings.append(Finding(code, sev, contract, role, addr, "not in the role matrix"))

    by_addr = lab_roles_by_address(matrix, accounts)
    for addr, held in sorted(by_addr.items()):
        for a, b in matrix["conflicts"]:
            if a in held and b in held:
                findings.append(
                    Finding("SOD_CONFLICT", "HIGH", "*", f"{a}+{b}", addr, "conflicting lab roles")
                )
    return findings
