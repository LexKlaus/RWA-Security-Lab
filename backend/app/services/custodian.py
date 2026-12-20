"""Simulated custodian (Module 02): produces holdings statements and signs reserve attestations.

This stands in for Example Custody Trust, a fictional custodian. A real custodian's statement would arrive
through an authenticated channel and be signed in an HSM; here the key is derived from a public label so the
lab is reproducible. THAT KEY IS PUBLIC KNOWLEDGE AND IS ONLY FOR THE LOCAL LAB (see AS-04 in the threat
model).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from eth_account import Account
from eth_utils import keccak

from app.crypto.attestation import Attestation, Domain, sign
from app.crypto.merkle import Holding, MerkleTree, code_id
from app.services.reference import AssetRef, BookPosition, assets, custodian_code, custody_book

LAB_CUSTODIAN_KEY_LABEL = "rwa-lab:simulated-custodian-signing-key:v1"


def lab_custodian_key(label: str = LAB_CUSTODIAN_KEY_LABEL) -> bytes:
    """Deterministic, PUBLIC lab key. Matches ``vm.addr(uint256(keccak256(label)))`` in the Foundry tests."""
    return keccak(text=label)


def lab_custodian_address(label: str = LAB_CUSTODIAN_KEY_LABEL) -> str:
    return Account.from_key(lab_custodian_key(label)).address


@dataclass(frozen=True)
class Statement:
    """A custodian holdings statement: what the custodian says it holds at ``as_of``."""

    statement_id: str
    custodian_code: str
    as_of: int
    positions: tuple[Holding, ...] = field(default_factory=tuple)

    def with_positions(self, positions: list[Holding]) -> Statement:
        return replace(self, positions=tuple(positions))


def statement_from_book(
    as_of: int,
    book: list[BookPosition] | None = None,
    refs: dict[str, AssetRef] | None = None,
    statement_id: str = "STMT-SIM-0001",
) -> Statement:
    """An honest statement: every booked position, valued at the reference price."""
    book = custody_book() if book is None else book
    refs = assets() if refs is None else refs
    positions = tuple(
        Holding(
            p.position_code,
            p.asset_code,
            p.account_code,
            p.quantity,
            refs[p.asset_code].reference_value(p.quantity),
        )
        for p in book
    )
    return Statement(statement_id, custodian_code(), as_of, positions)


def eligible_reserve_value(stmt: Statement, refs: dict[str, AssetRef] | None = None) -> int:
    """Sum of haircut values of eligible positions; unknown assets count zero."""
    refs = assets() if refs is None else refs
    total = 0
    for h in stmt.positions:
        ref = refs.get(h.asset_code)
        if ref is not None:
            total += ref.eligible_value(h.market_value, stmt.as_of)
    return total


@dataclass(frozen=True)
class AttestationPackage:
    attestation: Attestation
    signature: bytes
    tree: MerkleTree
    statement: Statement

    def proof_for(self, holding: Holding) -> list[bytes]:
        return self.tree.proof(holding.leaf())


def attest(
    stmt: Statement,
    domain: Domain,
    sequence: int,
    *,
    private_key: bytes | None = None,
    eligible_value: int | None = None,
    refs: dict[str, AssetRef] | None = None,
) -> AttestationPackage:
    """Build the Merkle tree over the statement and sign the attestation.

    ``eligible_value`` can be overridden to simulate a dishonest custodian that signs an inflated total.
    """
    tree = MerkleTree.from_holdings(list(stmt.positions))
    value = eligible_reserve_value(stmt, refs) if eligible_value is None else eligible_value
    att = Attestation(
        custodian_id=code_id(stmt.custodian_code),
        sequence=sequence,
        as_of=stmt.as_of,
        record_count=len(stmt.positions),
        merkle_root=tree.root,
        eligible_reserve_value=value,
    )
    key = lab_custodian_key() if private_key is None else private_key
    return AttestationPackage(att, sign(att, domain, key), tree, stmt)
