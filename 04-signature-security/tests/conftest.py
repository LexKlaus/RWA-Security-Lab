"""Shared fixtures for the Module 04 off-chain tests (fictional lab addresses, fixed clock)."""

from __future__ import annotations

import pytest

from app.crypto.approval import QuorumDomain
from app.services.signer import SignerFleet, SignerPolicy, lab_approver_address

NOW = 1_797_696_000  # 2026-12-19T16:00:00Z, same instant as the Foundry fixtures
QUORUM = "0x00000000000000000000000000000000000a0001"
TOKEN = "0x00000000000000000000000000000000000a0002"
TIMELOCK = "0x00000000000000000000000000000000000a0003"
RESERVES = "0x00000000000000000000000000000000000a0004"
ISSUER = "0x000000000000000000000000000000000000155e"
ALICE = "0x00000000000000000000000000000000000a11ce"
MALLORY = "0x000000000000000000000000000000000000bad0"


class Clock:
    def __init__(self, t: int = NOW):
        self.t = t

    def __call__(self) -> float:
        return float(self.t)


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def policy() -> SignerPolicy:
    return SignerPolicy(
        chain_ids=frozenset({31337}),
        quorum=QUORUM,
        contracts={TOKEN: "RWAToken", TIMELOCK: "TimelockController", RESERVES: "ReserveVerification"},
        allowed=frozenset({"RWAToken.mint", "TimelockController.schedule", "TimelockController.cancel"}),
        schedulable=frozenset(
            {"RWAToken.unpause", "RWAToken.executeRecovery", "ReserveVerification.setCustodianSigner"}
        ),
        max_mint_per_operation=1_000_000 * 10**6,
        max_mint_per_day=1_500_000 * 10**6,
        min_timelock_delay=2 * 86400,
    )


@pytest.fixture
def fleet(policy: SignerPolicy, clock: Clock) -> SignerFleet:
    return SignerFleet.lab(policy, clock)


@pytest.fixture
def domain() -> QuorumDomain:
    return QuorumDomain(31337, QUORUM)


@pytest.fixture
def approver_addresses() -> list[str]:
    return [lab_approver_address(n) for n in (1, 2, 3)]
