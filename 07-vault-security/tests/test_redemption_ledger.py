"""Module 07 - redemption ledger rebuilt from queue events (CTL-16, TM-026, TM-029). Test IDs RED-PY-xx."""

from __future__ import annotations

from app.services.redemption_ledger import QueueEvent, RedemptionLedger

ALICE = "0x00000000000000000000000000000000000a11ce"
SETTLER = "0x0000000000000000000000000000000000005e77"
NAV = 985 * 10**15


def ev(kind: str, rid: int, block: int, **kw) -> QueueEvent:
    return QueueEvent(kind, rid, block, f"0x{block:064x}", **kw)


def happy(ledger: RedemptionLedger, rid: int = 1, start: int = 10) -> None:
    ledger.apply(ev("Requested", rid, start, actor=ALICE, shares=1_000 * 10**6))
    ledger.apply(ev("Approved", rid, start + 1, actor=SETTLER, assets=985 * 10**6, price18=NAV, nav_as_of=1))
    ledger.apply(ev("Claimed", rid, start + 2, actor=ALICE, assets=985 * 10**6))


def test_RED_PY_01_full_lifecycle_is_traceable():
    led = RedemptionLedger()
    happy(led)
    assert led.breaks == []
    assert led.requests[1].status == "Claimed" and led.requests[1].paid_assets == 985 * 10**6
    trail = led.trail(1)
    assert len(trail) == 3 and "approved 985000000 cash units at NAV" in trail[1] and SETTLER in trail[1]


def test_RED_PY_02_second_claim_is_reported_as_double_settlement():
    led = RedemptionLedger()
    happy(led)
    led.apply(ev("Claimed", 1, 20, actor=ALICE, assets=985 * 10**6))
    assert [b.code for b in led.breaks] == ["DOUBLE_SETTLEMENT"]
    assert led.totals()["paid_assets"] == 2 * 985 * 10**6  # the ledger shows what actually left


def test_RED_PY_03_claim_without_approval_and_amount_drift_reported():
    led = RedemptionLedger()
    led.apply(ev("Requested", 1, 1, actor=ALICE, shares=10))
    led.apply(ev("Claimed", 1, 2, actor=ALICE, assets=10))
    led.apply(ev("Requested", 2, 3, actor=ALICE, shares=10))
    led.apply(ev("Approved", 2, 4, actor=SETTLER, assets=9))
    led.apply(ev("Claimed", 2, 5, actor=ALICE, assets=10))
    assert [b.code for b in led.breaks] == ["INVALID_TRANSITION", "AMOUNT_MISMATCH"]


def test_RED_PY_04_totals_match_chain_or_report_mismatch():
    led = RedemptionLedger()
    happy(led, 1)
    led.apply(ev("Requested", 2, 30, actor=ALICE, shares=500))
    led.apply(ev("Requested", 3, 31, actor=ALICE, shares=700))
    led.apply(ev("Approved", 3, 32, actor=SETTLER, assets=690))
    led.apply(ev("Requested", 4, 33, actor=ALICE, shares=5))
    led.apply(ev("Cancelled", 4, 34, actor=ALICE))
    assert led.totals() == {"pending_shares": 500, "reserved_assets": 690, "paid_assets": 985 * 10**6}
    assert led.check_against_chain(pending_shares=500, reserved_assets=690) == []
    assert [b.code for b in led.check_against_chain(500, 0)] == ["RESERVED_MISMATCH"]
