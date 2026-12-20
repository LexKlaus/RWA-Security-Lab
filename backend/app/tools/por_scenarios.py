"""Module 02 attack and failure scenarios (S02-xx), shared by the pytest suite and the demo report.

Each scenario builds a custodian statement and attestation the way an honest, careless or dishonest party
would, runs the independent reconciliation, and declares which exception codes the lab EXPECTS. The tests
assert that the actual codes equal the expected ones; the demo prints both side by side.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace

from app.crypto.attestation import Domain
from app.crypto.merkle import Holding
from app.services.custodian import AttestationPackage, attest, lab_custodian_address, statement_from_book
from app.services.reconciliation import AttestationInput, Policy, ReconReport, reconcile
from app.services.reference import assets, custody_book, parse_ts

AS_OF = parse_ts("2026-12-19T16:00:00Z")
NOW = AS_OF + 2 * 3600
DOMAIN = Domain(31337, "0x" + "5a" * 20)
ATTACKER_KEY = bytes.fromhex("11" * 32)  # obviously fake, lab-only


@dataclass(frozen=True)
class Scenario:
    sid: str
    title: str
    threat: str
    expected: frozenset[str]
    run: Callable[[], ReconReport]


def _recon(pkg: AttestationPackage, *, now: int = NOW, total_supply: int | None = None, **kw) -> ReconReport:
    return reconcile(
        pkg.statement,
        custody_book(),
        assets(),
        now=now,
        policy=Policy(),
        attestation=AttestationInput(pkg.attestation, pkg.signature, DOMAIN, lab_custodian_address(), **kw),
        total_supply=total_supply,
    )


def _honest() -> AttestationPackage:
    return attest(statement_from_book(AS_OF), DOMAIN, sequence=1)


def s01_clean() -> ReconReport:
    pkg = _honest()
    return _recon(pkg, total_supply=pkg.attestation.eligible_reserve_value // 2)


def s02_missing_position() -> ReconReport:
    stmt = statement_from_book(AS_OF)
    return _recon(attest(stmt.with_positions(list(stmt.positions[:-1])), DOMAIN, 1))


def s03_duplicate_position() -> ReconReport:
    stmt = statement_from_book(AS_OF)
    p = stmt.positions[1]
    dup = replace(p, market_value=p.market_value + 1)  # near-identical copy so the tree can still be built
    return _recon(attest(stmt.with_positions([*stmt.positions, dup]), DOMAIN, 1))


def s04_altered_after_signing() -> ReconReport:
    pkg = _honest()
    lines = list(pkg.statement.positions)
    lines[0] = replace(lines[0], quantity=lines[0].quantity + 500_000)
    tampered = replace(pkg, statement=pkg.statement.with_positions(lines))
    return _recon(tampered)


def s05_stale_statement() -> ReconReport:
    return _recon(_honest(), now=AS_OF + 3 * 24 * 3600)


def s06_matured_asset_counted() -> ReconReport:
    stmt = statement_from_book(AS_OF)
    ref = assets()["SIM-GB-2026"]
    extra = Holding("POS-0005", "SIM-GB-2026", "ACC-ECT-SEG-02", 500_000, ref.reference_value(500_000))
    lines = [h for h in stmt.positions if h.position_code != "POS-0005"] + [extra]
    honest_total = attest(stmt, DOMAIN, 1).attestation.eligible_reserve_value
    # Dishonest custodian swaps an eligible bond for a matured one but signs the old total.
    return _recon(attest(stmt.with_positions(lines), DOMAIN, 1, eligible_value=honest_total))


def s07_inflated_prices() -> ReconReport:
    stmt = statement_from_book(AS_OF)
    lines = [replace(h, market_value=h.market_value * 110 // 100) for h in stmt.positions]
    # Internally consistent: the custodian signs the total its own inflated lines support.
    return _recon(attest(stmt.with_positions(lines), DOMAIN, 1))


def s08_unexpected_unknown_asset() -> ReconReport:
    stmt = statement_from_book(AS_OF)
    extra = Holding("POS-9999", "SIM-XX-0000", "ACC-ECT-SEG-09", 1_000, 1_000_000_000)
    return _recon(attest(stmt.with_positions([*stmt.positions, extra]), DOMAIN, 1))


def s09_forged_attestation() -> ReconReport:
    return _recon(attest(statement_from_book(AS_OF), DOMAIN, 1, private_key=ATTACKER_KEY))


def s10_replayed_attestation() -> ReconReport:
    return _recon(_honest(), last_sequence=1, last_as_of=AS_OF)


def s11_reserve_shortfall() -> ReconReport:
    pkg = _honest()
    return _recon(pkg, total_supply=pkg.attestation.eligible_reserve_value + 1)


def s12_overstated_total() -> ReconReport:
    stmt = statement_from_book(AS_OF)
    honest = attest(stmt, DOMAIN, 1).attestation.eligible_reserve_value
    return _recon(attest(stmt, DOMAIN, 1, eligible_value=honest * 2))


SCENARIOS: list[Scenario] = [
    Scenario("S02-01", "Honest statement and attestation", "-", frozenset(), s01_clean),
    Scenario(
        "S02-02",
        "Booked position missing from statement",
        "TM-002",
        frozenset({"MISSING_POSITION"}),
        s02_missing_position,
    ),
    Scenario(
        "S02-03",
        "Position reported twice (double count)",
        "TM-005",
        frozenset({"DUPLICATE_POSITION"}),
        s03_duplicate_position,
    ),
    Scenario(
        "S02-04",
        "Statement line altered after signing",
        "TM-003",
        frozenset({"QUANTITY_MISMATCH", "ATTESTATION_ROOT_MISMATCH", "VALUATION_OUT_OF_TOLERANCE"}),
        s04_altered_after_signing,
    ),
    Scenario(
        "S02-05",
        "Statement older than the freshness window",
        "TM-004",
        frozenset({"STALE_STATEMENT", "ATTESTATION_REJECTED"}),
        s05_stale_statement,
    ),
    Scenario(
        "S02-06",
        "Matured bond swapped in, old total signed",
        "TM-002",
        frozenset(
            {
                "INELIGIBLE_ASSET",
                "POSITION_DETAIL_MISMATCH",
                "ATTESTATION_VALUE_OVERSTATED",
            }
        ),
        s06_matured_asset_counted,
    ),
    Scenario(
        "S02-07",
        "Prices inflated 10%, total consistent with lines",
        "TM-006",
        frozenset({"VALUATION_OUT_OF_TOLERANCE"}),
        s07_inflated_prices,
    ),
    Scenario(
        "S02-08",
        "Unknown asset in an unbooked account",
        "TM-003",
        frozenset({"UNEXPECTED_POSITION", "UNKNOWN_ASSET"}),
        s08_unexpected_unknown_asset,
    ),
    Scenario(
        "S02-09",
        "Attestation signed by a non-custodian key",
        "TM-003",
        frozenset({"ATTESTATION_REJECTED"}),
        s09_forged_attestation,
    ),
    Scenario(
        "S02-10",
        "Previously accepted attestation replayed",
        "TM-004",
        frozenset({"ATTESTATION_REJECTED"}),
        s10_replayed_attestation,
    ),
    Scenario(
        "S02-11",
        "Token supply above recomputed reserves",
        "TM-002",
        frozenset({"RESERVE_SHORTFALL"}),
        s11_reserve_shortfall,
    ),
    Scenario(
        "S02-12",
        "Custodian signs a total its lines do not support",
        "TM-006",
        frozenset({"ATTESTATION_VALUE_OVERSTATED"}),
        s12_overstated_total,
    ),
]
