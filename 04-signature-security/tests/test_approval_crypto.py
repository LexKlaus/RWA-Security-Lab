"""Module 04 - EIP-712 operation encoding shared with ApprovalQuorum.sol. Test IDs SIG-PY-xx."""

from __future__ import annotations

import json

from conftest import ALICE, ISSUER, NOW, QUORUM, TOKEN
from eth_utils import keccak

from app.crypto.approval import OPERATION_TYPEHASH, Operation, QuorumDomain, order_signatures, recover
from app.services.signer import encode_call, lab_approver_address, lab_approver_key
from app.tools import approval_fixture


def test_SIG_PY_20_typehash_matches_solidity_type_string():
    assert OPERATION_TYPEHASH == keccak(
        text="Operation(address target,bytes32 dataHash,address requester,uint256 nonce,uint64 deadline)"
    )


def test_SIG_PY_21_digest_changes_with_every_bound_field():
    base = Operation(TOKEN, encode_call("RWAToken", "mint", to=ALICE, amount=1), ISSUER, 1, NOW + 60)
    d = QuorumDomain(31337, QUORUM)
    variants = [
        Operation(QUORUM, base.data, base.requester, base.nonce, base.deadline).digest(d),
        Operation(base.target, base.data + b"\x00", base.requester, base.nonce, base.deadline).digest(d),
        Operation(base.target, base.data, ALICE, base.nonce, base.deadline).digest(d),
        Operation(base.target, base.data, base.requester, 2, base.deadline).digest(d),
        Operation(base.target, base.data, base.requester, base.nonce, base.deadline + 1).digest(d),
        base.digest(QuorumDomain(31338, QUORUM)),
        base.digest(QuorumDomain(31337, TOKEN)),
    ]
    assert len({base.digest(d), *variants}) == len(variants) + 1


def test_SIG_PY_22_lab_key_derivation_matches_foundry():
    from eth_account import Account

    assert Account.from_key(lab_approver_key(1)).address == lab_approver_address(1)
    # Same value Foundry reports for vm.addr(uint256(keccak256("rwa-lab:simulated-approver-key:1"))).
    assert lab_approver_address(1) == "0xaB08d1d38AD45be60F89e8aC126336F8cad72636"


def test_SIG_PY_23_order_signatures_sorts_by_address():
    signed = {"0x00000000000000000000000000000000000000ff": b"b", "0x0000000000000000000000000000000000000001": b"a"}
    assert order_signatures(signed) == [b"a", b"b"]


def test_SIG_PY_30_committed_fixture_has_no_drift():
    committed = approval_fixture.FIXTURE_PATH.read_text(encoding="utf-8")
    assert committed == approval_fixture.render(), "run: uv run python -m app.tools.approval_fixture"


def test_SIG_PY_31_fixture_signatures_recover_to_two_distinct_approvers():
    fx = json.loads(approval_fixture.FIXTURE_PATH.read_text(encoding="utf-8"))
    op = Operation(fx["target"], bytes.fromhex(fx["data"][2:]), fx["requester"], fx["nonce"], fx["deadline"])
    d = QuorumDomain(fx["chainId"], fx["quorum"])
    signers = [recover(op, d, bytes.fromhex(s[2:])) for s in fx["signatures"]]
    assert len(set(signers)) == 2 and set(signers) <= set(fx["approvers"])
    assert signers == sorted(signers, key=lambda a: int(a, 16))
