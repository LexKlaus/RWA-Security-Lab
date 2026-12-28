"""Module 05 - cross-contract role audit against role-matrix.yaml (CTL-01, CTL-02). Test IDs RA-PY-xx."""

from __future__ import annotations

import pytest
from app.services.role_audit import audit, lab_roles_by_address, load_matrix, role_id


def addr(n: int) -> str:
    return f"0x{n:040x}"


ACCOUNTS = {
    "timelock": addr(1),
    "quorum": addr(2),
    "approvers": [addr(10), addr(11), addr(12)],
    "issuer": addr(20),
    "issuer2": addr(21),
    "burner": addr(30),
    "pauser": addr(31),
    "compliance_officer": addr(32),
    "registrar": addr(33),
    "kyc_provider": addr(34),
    "custodian_signer": addr(35),
    "auditor": addr(36),
    "oracle_operator": addr(37),
    "deployer": addr(99),
    # Phase 4 slots (Modules 06-08)
    "settler": addr(40),
    "cash_agent": addr(41),
    "attesters": [addr(42), addr(43), addr(44)],
    "redemption_queue": addr(110),
    "endpoint_b": addr(120),
    "b_timelock": addr(121),
    "b_quorum": addr(122),
    "chain_b_compliance": addr(45),
    # contract slots present in this deployment
    "RWAToken": addr(100),
    "Compliance": addr(101),
    "IdentityRegistry": addr(102),
    "AssetRegistry": addr(103),
    "ReserveVerification": addr(104),
    "ProgrammeConfig": addr(105),
    "TimelockController": addr(1),
    "NavOracle": addr(106),
    "LabCash": addr(107),
    "RedemptionQueue": addr(110),
    "BridgeEndpoint": addr(108),
    "ChainB.BridgeEndpoint": addr(120),
    "ChainB.BridgedRWAToken": addr(123),
    "ChainB.LabCash": addr(124),
    "ChainB.TimelockController": addr(121),
}


@pytest.fixture
def matrix():
    return load_matrix()


def chain_from_matrix(matrix):
    """A synthetic chain that holds exactly what the matrix says."""
    held: set[tuple[str, str, str]] = set()
    for contract, roles in matrix["roles"].items():
        for role, slots in roles.items():
            for s in slots:
                values = ["0x" + "0" * 40] if s == "anyone" else ACCOUNTS[s]
                for a in values if isinstance(values, list) else [values]:
                    held.add((contract, role, a.lower()))
    return held


def test_RA_PY_01_clean_deployment_has_no_findings(matrix):
    held = chain_from_matrix(matrix)
    assert audit(matrix, ACCOUNTS, lambda c, r, a: (c, r, a.lower()) in held) == []


def test_RA_PY_02_deployer_keeping_admin_is_critical(matrix):
    held = chain_from_matrix(matrix) | {("RWAToken", "DEFAULT_ADMIN_ROLE", addr(99))}
    f = audit(matrix, ACCOUNTS, lambda c, r, a: (c, r, a.lower()) in held)
    assert [(x.code, x.severity, x.contract) for x in f] == [("DEPLOYER_RETAINS_ROLE", "CRITICAL", "RWAToken")]


def test_RA_PY_03_unexpected_and_missing_holders(matrix):
    held = chain_from_matrix(matrix)
    held.discard(("RWAToken", "PAUSER_ROLE", addr(31)))
    held.add(("ReserveVerification", "RESERVE_ADMIN_ROLE", addr(10)))  # an approver acting alone
    held.add(("Compliance", "DEFAULT_ADMIN_ROLE", addr(666)))  # unknown key found via event scan
    f = audit(matrix, ACCOUNTS, lambda c, r, a: (c, r, a.lower()) in held, extra_candidates=[addr(666)])
    codes = sorted((x.code, x.severity, x.role) for x in f)
    assert codes == [
        ("MISSING_HOLDER", "HIGH", "PAUSER_ROLE"),
        ("UNEXPECTED_HOLDER", "CRITICAL", "DEFAULT_ADMIN_ROLE"),
        ("UNEXPECTED_HOLDER", "HIGH", "RESERVE_ADMIN_ROLE"),
    ]


def test_RA_PY_04_cross_contract_sod_conflict(matrix):
    """The custodian signing key is also configured as an approver: no single contract can see this."""
    accounts = dict(ACCOUNTS, custodian_signer=addr(10))
    held = chain_from_matrix(matrix)
    f = audit(matrix, accounts, lambda c, r, a: (c, r, a.lower()) in held)
    assert [(x.code, x.role, x.address) for x in f] == [("SOD_CONFLICT", "custodian+governance_admin", addr(10))]


def test_RA_PY_05_issuer_as_approver_conflict(matrix):
    accounts = dict(ACCOUNTS, issuer=addr(11))
    roles = lab_roles_by_address(matrix, accounts)
    assert {"issuer", "governance_admin"} <= roles[addr(11)]


def test_RA_PY_06_role_ids_match_openzeppelin():
    assert role_id("DEFAULT_ADMIN_ROLE") == bytes(32)
    assert role_id("MINTER_ROLE").hex() == "9f2df0fed2c77648de5860a4cc508cd0818c85b8b8a1ab4ceeef8d981c8956a6"
