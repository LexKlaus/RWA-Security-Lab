"""Module 08 - cross-chain supply reconciliation (CTL-20). Test IDs XRC-PY-xx."""

from __future__ import annotations

from app.services.xchain_reconciliation import ProcessedRecord, SentRecord, reconcile

NOW = 1_797_696_000
HOUR = 3600


def codes(report):
    return sorted(b.code for b in report.breaks)


def test_XRC_PY_01_balanced_with_messages_in_flight():
    sent = [SentRecord("0x01", "A->B", 100, NOW - 60), SentRecord("0x02", "A->B", 50, NOW - 30)]
    processed = [ProcessedRecord("0x01", "A->B", 100)]
    r = reconcile(locked_a=150, supply_b=100, sent=sent, processed=processed, now=NOW, max_in_flight_age=HOUR)
    assert r.ok and r.breaks == () and r.in_flight_a_to_b == 50


def test_XRC_PY_02_return_leg_counts_as_in_flight_until_released():
    sent = [SentRecord("0x01", "A->B", 100, NOW - 600), SentRecord("0x03", "B->A", 40, NOW - 10)]
    processed = [ProcessedRecord("0x01", "A->B", 100)]
    # B burned 40 (supply 60) but A has not released yet: locked is still 100.
    r = reconcile(100, 60, sent, processed, NOW, HOUR)
    assert r.ok and r.in_flight_b_to_a == 40


def test_XRC_PY_03_minted_without_lock_is_a_supply_break():
    r = reconcile(100, 130, [SentRecord("0x01", "A->B", 100, NOW)], [ProcessedRecord("0x01", "A->B", 100)], NOW, HOUR)
    assert not r.ok and codes(r) == ["SUPPLY_MISMATCH"]


def test_XRC_PY_04_forged_replayed_and_altered_messages_reported():
    sent = [SentRecord("0x01", "A->B", 100, NOW)]
    processed = [
        ProcessedRecord("0x01", "A->B", 100),
        ProcessedRecord("0x01", "A->B", 100),
        ProcessedRecord("0xff", "A->B", 999),
    ]
    r = reconcile(100, 1199, sent, processed, NOW, HOUR)
    assert codes(r) == ["DUPLICATE_PROCESSING", "PROCESSED_WITHOUT_SEND", "SUPPLY_MISMATCH"]
    r2 = reconcile(100, 90, sent, [ProcessedRecord("0x01", "A->B", 90)], NOW, HOUR)
    assert "AMOUNT_MISMATCH" in codes(r2)


def test_XRC_PY_05_stale_in_flight_message_is_a_warning_not_dropped():
    r = reconcile(100, 0, [SentRecord("0x01", "A->B", 100, NOW - 2 * HOUR)], [], NOW, HOUR)
    assert r.ok  # still balanced: the 100 is counted as in flight
    assert codes(r) == ["STALE_IN_FLIGHT"] and r.breaks[0].severity == "warning"
