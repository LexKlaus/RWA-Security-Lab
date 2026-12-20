"""Module 02 off-chain cryptography: Merkle tree and signed attestations (POR-PY-01..15).

Runs with the backend test suite: ``cd backend && uv run pytest``.
"""

from __future__ import annotations

import dataclasses

import pytest
from app.crypto.attestation import Attestation, Domain, check_attestation, recover, sign
from app.crypto.merkle import DuplicateLeafError, Holding, MerkleTree, code_id, verify
from app.services.custodian import lab_custodian_address, lab_custodian_key
from eth_account import Account
from eth_account.messages import encode_typed_data
from hypothesis import given, settings
from hypothesis import strategies as st

DOMAIN = Domain(31337, "0x" + "5a" * 20)
NOW = 1_797_696_000

holdings_st = st.lists(
    st.builds(
        Holding,
        position_code=st.text(alphabet="ABCDEFGHJK0123456789-", min_size=1, max_size=12).map(lambda s: "POS-" + s),
        asset_code=st.sampled_from(["SIM-GB-2029", "SIM-GB-2031", "SIM-TB-2027A"]),
        account_code=st.sampled_from(["ACC-ECT-SEG-01", "ACC-ECT-SEG-02"]),
        quantity=st.integers(min_value=0, max_value=10**15),
        market_value=st.integers(min_value=0, max_value=10**18),
    ),
    min_size=1,
    max_size=40,
    unique_by=lambda h: h.position_code,
)


def _att(**kw) -> Attestation:
    base = dict(
        custodian_id=code_id("ECT-SIM-01"),
        sequence=1,
        as_of=NOW - 3600,
        record_count=5,
        merkle_root=b"\x01" * 32,
        eligible_reserve_value=1_000_000,
    )
    base.update(kw)
    return Attestation(**base)


def _check(att, sig, **kw):
    params = dict(expected_signer=lab_custodian_address(), now=NOW, freshness_window=86_400)
    params.update(kw)
    return check_attestation(att, sig, DOMAIN, **params)


# ---------------------------------------------------------------- Merkle tree


@settings(max_examples=200, deadline=None)
@given(holdings_st)
def test_POR_PY_01_every_leaf_proves_inclusion(holdings):
    tree = MerkleTree.from_holdings(holdings)
    for h in holdings:
        assert verify(tree.proof(h.leaf()), tree.root, h.leaf())


@settings(max_examples=200, deadline=None)
@given(holdings_st, st.integers(min_value=1, max_value=10**6), st.booleans())
def test_POR_PY_02_tampered_holding_fails(holdings, delta, tamper_value):
    tree = MerkleTree.from_holdings(holdings)
    h = holdings[0]
    forged = (
        dataclasses.replace(h, market_value=h.market_value + delta)
        if tamper_value
        else dataclasses.replace(h, quantity=h.quantity + delta)
    )
    assert not verify(tree.proof(h.leaf()), tree.root, forged.leaf())


def test_POR_PY_03_exact_duplicate_refused():
    h = Holding("POS-1", "SIM-GB-2031", "ACC-ECT-SEG-01", 10, 100)
    with pytest.raises(DuplicateLeafError):
        MerkleTree.from_holdings([h, h])


@settings(max_examples=100, deadline=None)
@given(holdings_st, st.randoms(use_true_random=False))
def test_POR_PY_04_root_independent_of_input_order(holdings, rnd):
    shuffled = list(holdings)
    rnd.shuffle(shuffled)
    assert MerkleTree.from_holdings(holdings).root == MerkleTree.from_holdings(shuffled).root


def test_POR_PY_05_empty_tree_and_foreign_root():
    with pytest.raises(ValueError):
        MerkleTree([])
    a = MerkleTree.from_holdings([Holding("POS-1", "SIM-GB-2031", "ACC-1", 1, 1)])
    b = MerkleTree.from_holdings([Holding("POS-2", "SIM-GB-2031", "ACC-1", 1, 1)])
    leaf = Holding("POS-1", "SIM-GB-2031", "ACC-1", 1, 1).leaf()
    assert not verify(a.proof(leaf), b.root, leaf)


def test_POR_PY_06_leaf_is_double_hashed():
    """A leaf is keccak(keccak(...)): no leaf equals the single hash of its own encoding."""
    from eth_abi import encode
    from eth_utils import keccak

    h = Holding("POS-1", "SIM-GB-2031", "ACC-1", 7, 9)
    once = keccak(encode(["bytes32", "bytes32", "bytes32", "uint256", "uint256"], list(h.abi_values())))
    assert h.leaf() == keccak(once) != once


# ---------------------------------------------------------------- signed attestations


def test_POR_PY_10_sign_recover_roundtrip_low_s():
    att = _att()
    sig = sign(att, DOMAIN, lab_custodian_key())
    assert len(sig) == 65 and sig[64] in (27, 28)
    assert int.from_bytes(sig[32:64], "big") <= 0x7FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF5D576E7357A4501DDFE92F46681B20A0
    assert recover(att, DOMAIN, sig) == lab_custodian_address()


def test_POR_PY_11_digest_matches_independent_eip712_implementation():
    """Our hand-written EIP-712 encoding equals eth-account's generic typed-data encoder."""
    att = _att()
    typed = {
        "types": {
            "EIP712Domain": [
                {"name": "name", "type": "string"},
                {"name": "version", "type": "string"},
                {"name": "chainId", "type": "uint256"},
                {"name": "verifyingContract", "type": "address"},
            ],
            "ReserveAttestation": [
                {"name": "custodianId", "type": "bytes32"},
                {"name": "sequence", "type": "uint64"},
                {"name": "asOf", "type": "uint64"},
                {"name": "recordCount", "type": "uint32"},
                {"name": "merkleRoot", "type": "bytes32"},
                {"name": "eligibleReserveValue", "type": "uint256"},
            ],
        },
        "primaryType": "ReserveAttestation",
        "domain": {
            "name": "RWA Lab Reserve Verification",
            "version": "1",
            "chainId": DOMAIN.chain_id,
            "verifyingContract": DOMAIN.verifying_contract,
        },
        "message": {
            "custodianId": att.custodian_id,
            "sequence": att.sequence,
            "asOf": att.as_of,
            "recordCount": att.record_count,
            "merkleRoot": att.merkle_root,
            "eligibleReserveValue": att.eligible_reserve_value,
        },
    }
    signed = Account.sign_message(encode_typed_data(full_message=typed), lab_custodian_key())
    assert bytes(signed.message_hash) == att.digest(DOMAIN)
    assert bytes(signed.signature) == sign(att, DOMAIN, lab_custodian_key())


def test_POR_PY_12_clean_attestation_accepted():
    att = _att()
    assert _check(att, sign(att, DOMAIN, lab_custodian_key())).accepted


def test_POR_PY_13_wrong_key_rejected():
    att = _att()
    res = _check(att, sign(att, DOMAIN, bytes.fromhex("11" * 32)))
    assert res.problems == ("BAD_SIGNATURE",)


@pytest.mark.parametrize(
    ("change", "kw", "problem"),
    [
        ({"as_of": NOW - 86_401}, {}, "STALE"),
        ({"as_of": NOW + 1}, {}, "FUTURE_DATED"),
        ({}, {"last_sequence": 1, "last_as_of": NOW - 3600}, "UNEXPECTED_SEQUENCE"),
        ({"sequence": 2}, {"last_sequence": 1, "last_as_of": NOW - 60}, "NOT_NEWER"),
        ({"record_count": 0}, {}, "EMPTY"),
        ({"merkle_root": bytes(32)}, {}, "EMPTY"),
    ],
)
def test_POR_PY_14_freshness_replay_and_empty_rules(change, kw, problem):
    att = _att(**change)
    res = _check(att, sign(att, DOMAIN, lab_custodian_key()), **kw)
    assert not res.accepted and problem in res.problems


def test_POR_PY_15_domain_binds_chain_and_contract():
    att = _att()
    other = Domain(31337, "0x" + "6b" * 20)
    assert att.digest(DOMAIN) != att.digest(other) != att.digest(Domain(31338, DOMAIN.verifying_contract))
    assert _check(att, sign(att, other, lab_custodian_key())).problems == ("BAD_SIGNATURE",)
    with pytest.raises(ValueError):
        Domain(1, DOMAIN.verifying_contract)  # attestations are never produced for public chains
