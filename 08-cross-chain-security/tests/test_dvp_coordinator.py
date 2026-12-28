"""Module 08 - cross-chain DvP timing and leg checks (CTL-39). Test IDs DVP-PY-xx."""

from __future__ import annotations

import dataclasses

import pytest
from app.services.dvp import (
    DvpPolicy,
    DvpRefused,
    LockView,
    Trade,
    buyer_deadline,
    check_bond_lock,
    check_counter_lock,
    may_reveal,
    settlement_status,
)
from eth_utils import keccak

NOW = 1_797_696_000
H = 3600
SELLER = "0x00000000000000000000000000000000000a11ce"
BUYER = "0x0000000000000000000000000000000000000b0b"
BOND = "0x00000000000000000000000000000000000b0d0a"
CASH = "0x0000000000000000000000000000000000ca5b0b"
SECRET = keccak(text="rwa-lab:fixture:dvp-secret")
HASHLOCK = keccak(SECRET)
POLICY = DvpPolicy(margin=6 * H, reveal_window=30 * 60)
TRADE = Trade(SELLER, BUYER, BOND, 1_000 * 10**6, CASH, 985 * 10**6, HASHLOCK)


def bond_lock(**kw) -> LockView:
    v = LockView(31337, "0xe1", SELLER, BUYER, BOND, 1_000 * 10**6, HASHLOCK, NOW + 48 * H)
    return dataclasses.replace(v, **kw)


def cash_lock(**kw) -> LockView:
    v = LockView(31338, "0xe2", BUYER, SELLER, CASH, 985 * 10**6, HASHLOCK, NOW + 24 * H)
    return dataclasses.replace(v, **kw)


def refused(fn, *args) -> str:
    with pytest.raises(DvpRefused) as e:
        fn(*args)
    return e.value.code


def test_DVP_PY_01_well_formed_legs_pass_both_checks():
    check_bond_lock(TRADE, bond_lock(), NOW, POLICY)
    check_counter_lock(TRADE, bond_lock(), cash_lock(), NOW, POLICY)
    assert may_reveal(cash_lock(), NOW, POLICY)


def test_DVP_PY_02_cash_lock_without_margin_is_refused():
    # The DVP-SC-07 ordering: cash expires after (or too close to) the bond lock.
    assert refused(check_counter_lock, TRADE, bond_lock(), cash_lock(timeout=NOW + 48 * H), NOW, POLICY) == (
        "MARGIN_TOO_SMALL"
    )
    assert refused(check_counter_lock, TRADE, bond_lock(), cash_lock(timeout=NOW + 43 * H), NOW, POLICY) == (
        "MARGIN_TOO_SMALL"
    )
    check_counter_lock(TRADE, bond_lock(), cash_lock(timeout=NOW + 42 * H), NOW, POLICY)


def test_DVP_PY_03_wrong_terms_are_refused():
    assert refused(check_bond_lock, TRADE, bond_lock(amount=1), NOW, POLICY) == "WRONG_ASSET"
    assert refused(check_bond_lock, TRADE, bond_lock(recipient=SELLER), NOW, POLICY) == "WRONG_PARTIES"
    assert refused(check_bond_lock, TRADE, bond_lock(hashlock=bytes(32)), NOW, POLICY) == "WRONG_HASHLOCK"
    assert refused(check_counter_lock, TRADE, bond_lock(), cash_lock(amount=1), NOW, POLICY) == "WRONG_ASSET"
    assert refused(check_counter_lock, TRADE, bond_lock(), cash_lock(chain_id=31337), NOW, POLICY) == "SAME_CHAIN"


def test_DVP_PY_04_no_reveal_close_to_the_cash_timeout():
    late = NOW + 24 * H - 20 * 60
    assert not may_reveal(cash_lock(), late, POLICY)
    assert refused(check_counter_lock, TRADE, bond_lock(), cash_lock(), late, POLICY) == "TOO_LATE"
    assert refused(check_bond_lock, TRADE, bond_lock(timeout=NOW + 10 * H), NOW, POLICY) == "TOO_LATE"


def test_DVP_PY_05_buyer_deadline_flags_too_little_time():
    left, urgent = buyer_deadline(bond_lock(), NOW + 24 * H, POLICY)
    assert left == 24 * H and not urgent
    _, urgent = buyer_deadline(bond_lock(), NOW + 44 * H, POLICY)
    assert urgent


def test_DVP_PY_06_settlement_status_detects_one_leg_final():
    b, c = bond_lock(), cash_lock()
    assert settlement_status(b, c, NOW) == "IN_PROGRESS"
    assert settlement_status(b, dataclasses.replace(c, state="Claimed"), NOW) == "BUYER_MUST_CLAIM"
    assert settlement_status(dataclasses.replace(b, state="Claimed"), dataclasses.replace(c, state="Claimed"), NOW) == (
        "SETTLED"
    )
    one = settlement_status(dataclasses.replace(b, state="Refunded"), dataclasses.replace(c, state="Claimed"), NOW)
    assert one == "ONE_LEG_FINAL"
    assert settlement_status(b, c, NOW + 25 * H) == "REFUND_DUE"


def test_DVP_PY_07_policy_rejects_unsafe_parameters():
    with pytest.raises(ValueError):
        DvpPolicy(margin=60)
    with pytest.raises(ValueError):
        DvpPolicy(margin=6 * H, reveal_window=7 * H)
