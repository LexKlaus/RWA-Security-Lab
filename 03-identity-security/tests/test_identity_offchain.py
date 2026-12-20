"""Module 03 off-chain identity: salted references, KYC claims, no personal data on-chain (ID-PY-01..08)."""

from __future__ import annotations

import pytest
from app.services.identity import (
    MAX_CLAIM_VALIDITY,
    TOPIC_ELIGIBLE_INVESTOR,
    TOPIC_KYC,
    InvestorRecord,
    KycRefused,
    claim_ref,
    identity_ref,
    kyc_claims,
    new_salt,
    registration,
)
from app.services.reference import investors_data
from eth_abi import encode
from eth_utils import keccak

NOW = 1_797_696_000
WALLET = "0x" + "ab" * 20
RECORDS = [InvestorRecord(**r) for r in investors_data()["investors"]]


def test_ID_PY_01_same_salt_same_ref_new_salt_unlinkable():
    salt = new_salt()
    assert identity_ref("INV-0001", salt) == identity_ref("INV-0001", salt)
    assert identity_ref("INV-0001", salt) != identity_ref("INV-0001", new_salt())


def test_ID_PY_02_unsalted_ids_would_be_guessable_salted_are_not():
    """Why the salt matters: investor ids are low-entropy, so an unsalted hash is reversed by enumeration."""
    target = "INV-0003"
    unsalted = keccak(text=target)
    guesses = {keccak(text=f"INV-{i:04d}"): f"INV-{i:04d}" for i in range(10_000)}
    assert guesses[unsalted] == target  # unsalted design: deanonymised in milliseconds
    salted = identity_ref(target, new_salt())
    assert salted not in guesses
    assert all(identity_ref(f"INV-{i:04d}", bytes(32)) != salted for i in range(10_000))


def test_ID_PY_03_onchain_payload_contains_no_personal_data():
    salt = new_salt()
    for rec in RECORDS:
        reg = registration(rec, WALLET, salt)
        calldata = encode(["address", "bytes32", "uint16"], [reg.wallet, reg.identity_ref, reg.country])
        for c in kyc_claims(rec, salt, kyc_case_id="KYC-CASE-77", now=NOW):
            calldata += encode(
                ["bytes32", "uint8", "bytes32", "uint64"], [c.identity_ref, c.topic, c.claim_ref, c.expires_at]
            )
        for pii in (rec.legal_name, rec.date_of_birth, rec.investor_id, "KYC-CASE-77"):
            assert pii.encode() not in calldata
            assert pii.encode().hex() not in calldata.hex()


def test_ID_PY_04_retail_investor_gets_kyc_but_not_eligibility():
    retail = next(r for r in RECORDS if r.investor_type == "retail")
    pro = next(r for r in RECORDS if r.investor_type == "professional")
    salt = new_salt()
    assert [c.topic for c in kyc_claims(retail, salt, kyc_case_id="K1", now=NOW)] == [TOPIC_KYC]
    assert [c.topic for c in kyc_claims(pro, salt, kyc_case_id="K2", now=NOW)] == [TOPIC_KYC, TOPIC_ELIGIBLE_INVESTOR]


def test_ID_PY_05_claim_validity_bounded():
    with pytest.raises(KycRefused):
        kyc_claims(RECORDS[0], new_salt(), kyc_case_id="K", now=NOW, validity=MAX_CLAIM_VALIDITY + 1)
    with pytest.raises(KycRefused):
        kyc_claims(RECORDS[0], new_salt(), kyc_case_id="K", now=NOW, validity=0)


def test_ID_PY_06_salt_must_be_32_bytes():
    with pytest.raises(ValueError):
        identity_ref("INV-0001", b"short")


@pytest.mark.parametrize("field", ["investor", "topic", "case", "expiry", "salt"])
def test_ID_PY_07_claim_ref_binds_every_input(field):
    salt = b"\x07" * 32
    base = dict(investor_id="INV-0001", salt=salt, topic=1, kyc_case_id="K1", expires_at=NOW)
    changed = dict(base)
    changed.update(
        {
            "investor": {"investor_id": "INV-0002"},
            "topic": {"topic": 2},
            "case": {"kyc_case_id": "K2"},
            "expiry": {"expires_at": NOW + 1},
            "salt": {"salt": b"\x08" * 32},
        }[field]
    )
    assert claim_ref(**base) != claim_ref(**changed)


def test_ID_PY_08_fictional_investor_data_only():
    countries = investors_data()["countries"]
    assert all("fictional" in v for v in countries.values())
    assert all(r.investor_id.startswith("INV-") for r in RECORDS)
