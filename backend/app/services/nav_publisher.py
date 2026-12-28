"""NAV calculation and pre-flight checks before an update is sent to NavOracle (Module 06, CTL-14 and CTL-15).

All holdings, prices and identifiers are FICTIONAL. Nothing here is a valuation methodology for a real fund.

Two layers check every NAV update. The contract (``contracts/src/oracle/NavOracle.sol``) is the boundary that
holds even if this service is compromised. This service is the first line: it refuses to publish an update the
contract would reject, and it adds one check the contract cannot do, a comparison with an independent second
source (the simulated fund administrator).

Decisions (``PublishDecision.action``):

* ``PUBLISH``: send ``publish(roundId, price, decimals, asOf)``.
* ``HOLD``: do not publish; the input is wrong or the two sources disagree. Consumers keep the last NAV until
  it goes stale, then the oracle's safe state applies (``tryPrice`` returns STALE and redemptions stop).
* ``ESCALATE``: the NAV moved more than the deviation limit. Publishing it would trip the on-chain breaker,
  which is the designed safe state, so the update is not sent; a human confirms the value, and governance
  (timelock) calls ``resetCircuitBreaker`` with the confirmed NAV.
"""

from __future__ import annotations

from dataclasses import dataclass

PRICE_DECIMALS = 18
MAX_DECIMALS = 36
BPS = 10_000


def rescale(value: int, from_decimals: int, to_decimals: int, round_up: bool = False) -> int:
    """Same arithmetic as ``Decimals.rescale``."""
    if not (0 <= from_decimals <= MAX_DECIMALS and 0 <= to_decimals <= MAX_DECIMALS):
        raise ValueError("decimals out of range")
    if from_decimals == to_decimals:
        return value
    if to_decimals > from_decimals:
        return value * 10 ** (to_decimals - from_decimals)
    factor = 10 ** (from_decimals - to_decimals)
    return -(-value // factor) if round_up else value // factor


def value_at(
    amount: int, amount_decimals: int, price18: int, out_decimals: int, round_up: bool = False
) -> int:
    """Same arithmetic as ``Decimals.valueAt``: amount x price, in ``out_decimals``."""
    exp = amount_decimals + PRICE_DECIMALS
    num = amount * price18
    if out_decimals <= exp:
        d = 10 ** (exp - out_decimals)
        return -(-num // d) if round_up else num // d
    return num * 10 ** (out_decimals - exp)


def deviation_bps(old: int, new: int) -> int:
    """Same as ``NavOracle.deviationBps``: rounded up, so a borderline jump counts against the update."""
    return (abs(new - old) * BPS + old - 1) // old


@dataclass(frozen=True)
class Holding:
    """One fictional bond line. Amounts in cash units with 6 decimals; price per 100 face, 6 decimals."""

    isin_like_id: str  # fictional identifier, never a real ISIN
    face_value: int
    clean_price_per_100: int
    accrued_interest: int


@dataclass(frozen=True)
class FundBook:
    holdings: tuple[Holding, ...]
    cash: int
    accrued_fees: int
    token_supply: int  # 6 decimals
    as_of: int

    def total_value(self) -> int:
        bonds = sum(
            h.face_value * h.clean_price_per_100 // (100 * 10**6) + h.accrued_interest for h in self.holdings
        )
        return bonds + self.cash - self.accrued_fees

    def nav_per_token18(self) -> int:
        """Cash units (6 dec) per token unit (6 dec), as an 18-decimal price. Rounded down."""
        if self.token_supply <= 0:
            raise ValueError("no tokens outstanding")
        total = self.total_value()
        if total <= 0:
            raise ValueError("non-positive fund value")
        return total * 10**18 // self.token_supply


@dataclass(frozen=True)
class OraclePolicy:
    """Mirror of the on-chain configuration (read it from the contract before each run)."""

    min_price18: int
    max_price18: int
    max_deviation_bps: int
    max_staleness: int
    second_source_tolerance_bps: int = 10


@dataclass(frozen=True)
class OnChainRound:
    round_id: int
    as_of: int
    price18: int
    breaker_tripped: bool = False


@dataclass(frozen=True)
class PublishDecision:
    action: str  # PUBLISH, HOLD or ESCALATE
    code: str
    detail: str
    round_id: int = 0
    price: int = 0
    decimals: int = PRICE_DECIMALS
    as_of: int = 0


def prepare(
    nav: int,
    nav_decimals: int,
    as_of: int,
    second_source_nav18: int | None,
    last: OnChainRound,
    policy: OraclePolicy,
    now: int,
) -> PublishDecision:
    def hold(code: str, detail: str) -> PublishDecision:
        return PublishDecision("HOLD", code, detail)

    if last.breaker_tripped:
        return PublishDecision("ESCALATE", "BREAKER_TRIPPED", "breaker is tripped; governance must reset it")
    if not 0 <= nav_decimals <= PRICE_DECIMALS:
        return hold("UNSUPPORTED_DECIMALS", f"{nav_decimals} decimals")
    if as_of > now:
        return hold("FUTURE_DATED", f"as-of {as_of} is after now {now}")
    if as_of <= last.as_of:
        return hold("NOT_NEWER", f"as-of {as_of} <= on-chain {last.as_of}")
    if now - as_of > policy.max_staleness:
        return hold("TOO_OLD", f"{now - as_of} s old > {policy.max_staleness} s")
    p18 = rescale(nav, nav_decimals, PRICE_DECIMALS)
    if not policy.min_price18 <= p18 <= policy.max_price18:
        return hold("OUT_OF_BOUNDS", f"{p18} outside [{policy.min_price18}, {policy.max_price18}]")
    if second_source_nav18 is None:
        return hold("NO_SECOND_SOURCE", "independent NAV missing; never publish on one source")
    gap = deviation_bps(second_source_nav18, p18)
    if gap > policy.second_source_tolerance_bps:
        return hold("SOURCES_DISAGREE", f"{gap} bps from the administrator's NAV")
    if last.round_id != 0:
        dev = deviation_bps(last.price18, p18)
        if dev > policy.max_deviation_bps:
            return PublishDecision(
                "ESCALATE",
                "DEVIATION",
                f"{dev} bps > {policy.max_deviation_bps} bps; needs human confirmation",
            )
    return PublishDecision("PUBLISH", "OK", "within all limits", last.round_id + 1, nav, nav_decimals, as_of)
