"""Module 06 - NAV calculation and pre-flight checks before NavOracle.publish (CTL-14, CTL-15). IDs NAV-PY-xx."""

from __future__ import annotations

import pytest
from app.services.nav_publisher import (
    FundBook,
    Holding,
    OnChainRound,
    OraclePolicy,
    deviation_bps,
    prepare,
    rescale,
    value_at,
)

NOW = 1_797_696_000
DAY = 86400
POLICY = OraclePolicy(min_price18=5 * 10**17, max_price18=15 * 10**17, max_deviation_bps=500, max_staleness=DAY)
LAST = OnChainRound(round_id=4, as_of=NOW - DAY // 2, price18=985 * 10**15)
BOOK = FundBook(
    holdings=(
        Holding("LAB-FICT-BOND-2030", 600_000 * 10**6, 98_500_000, 2_500 * 10**6),
        Holding("LAB-FICT-BOND-2032", 400_000 * 10**6, 97_250_000, 1_500 * 10**6),
    ),
    cash=10_000 * 10**6,
    accrued_fees=1_000 * 10**6,
    token_supply=1_000_000 * 10**6,
    as_of=NOW - 600,
)


def test_NAV_PY_01_nav_from_fictional_book():
    # 591,000 + 2,500 + 389,000 + 1,500 + 10,000 - 1,000 = 993,000 for 1,000,000 tokens -> 0.993
    assert BOOK.total_value() == 993_000 * 10**6
    assert BOOK.nav_per_token18() == 993 * 10**15


def test_NAV_PY_02_decimal_helpers_match_the_solidity_library():
    assert rescale(98_500_000, 8, 18) == 985 * 10**15
    assert rescale(10**18 + 1, 18, 6) == 10**6 and rescale(10**18 + 1, 18, 6, round_up=True) == 10**6 + 1
    # Same numbers as DEC-SC-02: 1,000 tokens (6 dec) at 0.985 -> 985 cash (6 dec)
    assert value_at(1_000 * 10**6, 6, 985 * 10**15, 6) == 985 * 10**6
    assert deviation_bps(10**18, 10**18 + 1) == 1  # rounds up, like NavOracle.deviationBps


def test_NAV_PY_03_valid_update_is_published_with_next_round():
    d = prepare(BOOK.nav_per_token18(), 18, BOOK.as_of, 993 * 10**15, LAST, POLICY, NOW)
    assert (d.action, d.round_id, d.price, d.decimals) == ("PUBLISH", 5, 993 * 10**15, 18)


@pytest.mark.parametrize(
    ("nav", "dec", "as_of", "second", "code"),
    [
        (99_300_000, 8, NOW + 60, 993 * 10**15, "FUTURE_DATED"),
        (99_300_000, 8, NOW - 2 * DAY, 993 * 10**15, "TOO_OLD"),
        (99_300_000, 8, LAST.as_of, 993 * 10**15, "NOT_NEWER"),
        (99_300_000, 20, NOW - 60, 993 * 10**15, "UNSUPPORTED_DECIMALS"),
        (40_000_000, 8, NOW - 60, 4 * 10**17, "OUT_OF_BOUNDS"),
        (99_300_000, 8, NOW - 60, None, "NO_SECOND_SOURCE"),
        (99_300_000, 8, NOW - 60, 980 * 10**15, "SOURCES_DISAGREE"),
    ],
)
def test_NAV_PY_04_bad_inputs_are_held(nav, dec, as_of, second, code):
    # An old on-chain round, so that "too old" is reached before "not newer" (same order as NavOracle).
    last = OnChainRound(4, NOW - 3 * DAY, 985 * 10**15) if code == "TOO_OLD" else LAST
    d = prepare(nav, dec, as_of, second, last, POLICY, NOW)
    assert (d.action, d.code) == ("HOLD", code)


def test_NAV_PY_05_decimal_mistake_caught_before_publishing():
    # A feed value with 8 decimals sent as if it had 6: 0.993 becomes 99.3, far outside the bounds.
    d = prepare(99_300_000, 6, NOW - 60, 993 * 10**15, LAST, POLICY, NOW)
    assert (d.action, d.code) == ("HOLD", "OUT_OF_BOUNDS")


def test_NAV_PY_06_large_move_is_escalated_not_published():
    # Both sources agree on 0.90 (an -8.6 % move): genuine or not, a human must confirm it.
    d = prepare(90 * 10**16, 18, NOW - 60, 90 * 10**16, LAST, POLICY, NOW)
    assert (d.action, d.code) == ("ESCALATE", "DEVIATION")
    tripped = OnChainRound(4, LAST.as_of, LAST.price18, breaker_tripped=True)
    assert prepare(993 * 10**15, 18, NOW - 60, 993 * 10**15, tripped, POLICY, NOW).action == "ESCALATE"
