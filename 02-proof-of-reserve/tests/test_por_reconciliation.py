"""Module 02 reconciliation scenarios S02-01..12, register sync and fixture drift (POR-PY-20..45)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from app.services.reconciliation import CODES, Severity
from app.services.register_sync import (
    ZERO_ADDRESS,
    OutOfOrderEvent,
    Register,
    TransferEvent,
    holder_breaks,
)
from app.tools import por_fixture
from app.tools.por_scenarios import SCENARIOS


@pytest.mark.parametrize("scenario", SCENARIOS, ids=[s.sid for s in SCENARIOS])
def test_POR_PY_20_scenarios_raise_exactly_the_expected_exceptions(scenario):
    report = scenario.run()
    assert report.codes == scenario.expected
    # Only the honest scenario may be "clean" enough to support issuance decisions.
    assert report.clean == (scenario.sid == "S02-01")


def test_POR_PY_21_clean_scenario_numbers():
    report = SCENARIOS[0].run()
    assert report.attested_value == report.recomputed_eligible_value == 5_608_125_000_000
    assert report.coverage_bps == 20_000  # supply is half the reserves in S02-01


def test_POR_PY_22_every_code_has_a_severity_and_attestation_failures_are_critical():
    assert all(isinstance(v, Severity) for v in CODES.values())
    for code in ("ATTESTATION_REJECTED", "ATTESTATION_ROOT_MISMATCH", "RESERVE_SHORTFALL"):
        assert CODES[code] is Severity.CRITICAL


def test_POR_PY_23_inflated_prices_pass_every_cryptographic_check():
    """TM-006: a consistent but dishonest custodian passes signature, root, count and total checks.
    Only the independent valuation catches it - proof of reserve is not proof of value."""
    report = next(s for s in SCENARIOS if s.sid == "S02-07").run()
    assert not report.codes & {
        "ATTESTATION_REJECTED",
        "ATTESTATION_ROOT_MISMATCH",
        "ATTESTATION_COUNT_MISMATCH",
        "ATTESTATION_VALUE_OVERSTATED",
    }
    assert "VALUATION_OUT_OF_TOLERANCE" in report.codes


def test_POR_PY_30_cross_language_fixture_has_not_drifted():
    committed = por_fixture.FIXTURE_PATH.read_text(encoding="utf-8")
    assert committed == por_fixture.render(), "run: cd backend && uv run python -m app.tools.por_fixture"
    data = json.loads(committed)
    assert data["chainId"] == 31337
    assert len(data["proofs"]) == data["recordCount"] == 5


def test_POR_PY_31_scenario_report_evidence_is_current():
    """The committed scenario report equals a fresh run (generated evidence cannot drift from code)."""
    import contextlib
    import io

    from app.tools import por_demo

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        assert por_demo.main() == 0
    path = Path(__file__).resolve().parents[1] / "evidence" / "reconciliation-scenarios.md"
    assert path.read_text(encoding="utf-8") == buf.getvalue()


# ---------------------------------------------------------------- register of record (CTL-42, CTL-34)

A1, A2, B, X = ("0x" + c * 40 for c in ("a", "b", "c", "e"))
WALLETS = {A1: "INV-0001", A2: "INV-0001", B: "INV-0002"}


def _events():
    return [
        TransferEvent(10, 0, ZERO_ADDRESS, A1, 1_000),
        TransferEvent(11, 0, ZERO_ADDRESS, B, 500),
        TransferEvent(12, 3, A1, B, 200),
        TransferEvent(13, 1, B, ZERO_ADDRESS, 100),
    ]


def test_POR_PY_40_events_build_register_matching_chain():
    reg = Register(dict(WALLETS))
    assert reg.apply_all(_events()) == 4
    assert dict(reg.holdings) == {"INV-0001": 800, "INV-0002": 600}
    assert reg.total == 1_400
    assert holder_breaks(reg, {A1: 800, B: 600}) == []
    assert reg.issues == []


def test_POR_PY_41_replayed_events_are_ignored():
    reg = Register(dict(WALLETS))
    reg.apply_all(_events())
    assert reg.apply_all(_events()) == 0
    assert reg.total == 1_400


def test_POR_PY_42_out_of_order_event_refused():
    reg = Register(dict(WALLETS))
    reg.apply(TransferEvent(12, 0, ZERO_ADDRESS, A1, 1))
    with pytest.raises(OutOfOrderEvent):
        reg.apply(TransferEvent(11, 5, ZERO_ADDRESS, A1, 1))


def test_POR_PY_43_unmapped_wallet_and_missed_event_are_breaks():
    reg = Register(dict(WALLETS))
    reg.apply(TransferEvent(10, 0, ZERO_ADDRESS, X, 50))
    assert [i.code for i in reg.issues] == ["UNMAPPED_WALLET"]
    reg2 = Register(dict(WALLETS))
    reg2.apply_all(_events()[:3])  # the burn was never applied
    assert holder_breaks(reg2, {A1: 800, B: 600}) == [("INV-0002", 600, 700)]


def test_POR_PY_44_recovered_wallet_counts_for_the_same_investor():
    reg = Register(dict(WALLETS))
    reg.apply_all(_events())
    reg.apply(TransferEvent(20, 0, A1, A2, 800))  # governed recovery, same identity
    assert holder_breaks(reg, {A1: 0, A2: 800, B: 600}) == []
    assert dict(reg.holdings)["INV-0001"] == 800
