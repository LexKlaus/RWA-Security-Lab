"""Simulated KYC provider and on-chain identity references (Module 03, controls CTL-08 and CTL-10).

Personal data (name, date of birth, KYC documents) stays in the off-chain investor record. The chain only
ever sees:

* ``identity_ref``: keccak256 of a domain tag, a 32-byte random salt and the investor id. Without the salt,
  nobody can test a guessed investor id against the chain, and the same person gets unlinkable references in
  different programmes.
* ``claim_ref``: keccak256 of a domain tag, the salt, the investor id, the claim topic, the KYC case id and
  the expiry. It lets an auditor holding the off-chain file prove which KYC case backs a claim, and reveals
  nothing to anyone else.
* A numeric country code needed by the transfer rules.

Salts are secrets of the issuer's investor database (to be encrypted at rest in Module 09).
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass

from eth_utils import keccak

IDENTITY_TAG = b"rwa-lab:identity-ref:v1"
CLAIM_TAG = b"rwa-lab:claim-ref:v1"
TOPIC_KYC = 1
TOPIC_ELIGIBLE_INVESTOR = 2
MAX_CLAIM_VALIDITY = 400 * 24 * 3600  # same bound as IdentityRegistry.MAX_CLAIM_VALIDITY
ELIGIBLE_INVESTOR_TYPES = frozenset({"professional"})


@dataclass(frozen=True)
class InvestorRecord:
    """Off-chain only. Fields other than investor_id and country_code must never reach the chain."""

    investor_id: str
    legal_name: str
    date_of_birth: str
    country_code: int
    investor_type: str


def new_salt() -> bytes:
    return secrets.token_bytes(32)


def identity_ref(investor_id: str, salt: bytes) -> bytes:
    if len(salt) != 32:
        raise ValueError("salt must be 32 random bytes")
    return keccak(IDENTITY_TAG + salt + investor_id.encode())


def claim_ref(investor_id: str, salt: bytes, topic: int, kyc_case_id: str, expires_at: int) -> bytes:
    if len(salt) != 32:
        raise ValueError("salt must be 32 random bytes")
    return keccak(
        CLAIM_TAG
        + salt
        + investor_id.encode()
        + topic.to_bytes(1, "big")
        + kyc_case_id.encode()
        + expires_at.to_bytes(8, "big")
    )


@dataclass(frozen=True)
class Registration:
    """Arguments for ``IdentityRegistry.registerIdentity``: the whole on-chain footprint of an investor."""

    wallet: str
    identity_ref: bytes
    country: int


@dataclass(frozen=True)
class ClaimIssue:
    """Arguments for ``IdentityRegistry.issueClaim``."""

    identity_ref: bytes
    topic: int
    claim_ref: bytes
    expires_at: int


def registration(record: InvestorRecord, wallet: str, salt: bytes) -> Registration:
    return Registration(
        wallet=wallet, identity_ref=identity_ref(record.investor_id, salt), country=record.country_code
    )


class KycRefused(ValueError):
    pass


def kyc_claims(
    record: InvestorRecord, salt: bytes, *, kyc_case_id: str, now: int, validity: int = 365 * 24 * 3600
) -> list[ClaimIssue]:
    """What the simulated KYC provider would write on-chain after a successful (fictional) check.

    Every investor that passes KYC gets TOPIC_KYC; only professional investors also get
    TOPIC_ELIGIBLE_INVESTOR, so a retail investor is registered but not eligible to hold the restricted token.
    """
    if not 0 < validity <= MAX_CLAIM_VALIDITY:
        raise KycRefused("claim validity must be positive and at most 400 days")
    expires = now + validity
    ref = identity_ref(record.investor_id, salt)
    topics = [TOPIC_KYC]
    if record.investor_type in ELIGIBLE_INVESTOR_TYPES:
        topics.append(TOPIC_ELIGIBLE_INVESTOR)
    return [
        ClaimIssue(ref, t, claim_ref(record.investor_id, salt, t, kyc_case_id, expires), expires)
        for t in topics
    ]
