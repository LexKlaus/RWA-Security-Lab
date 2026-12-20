"""Independent reserve and ledger reconciliation (Module 02, controls CTL-13, CTL-34, CTL-42).

"Independent" means the checks use sources the custodian does not control: the issuer's custody book (what
should be held), the issuer's asset register and reference prices (what it is worth and whether it is
eligible), the token ledger read from the chain (what was issued) and the off-chain register of record (who
owns it).

The reconciler never trusts the custodian's own total. It recomputes the eligible reserve value from the
statement lines and compares it with what the custodian signed. A Merkle root proves inclusion of the lines
it covers; only this comparison catches a custodian that signs a total the lines do not support.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from enum import StrEnum

from app.crypto.attestation import Attestation, Domain, check_attestation
from app.crypto.merkle import DuplicateLeafError, MerkleTree, code_id
from app.services.custodian import Statement, eligible_reserve_value
from app.services.reference import AssetRef, BookPosition, format_ts


class Severity(StrEnum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    INFO = "INFO"


# Exception codes and their severities. Grouped by the four record problems SR-14 names
# (missing, duplicated, inconsistent, outdated) plus attestation and ledger checks.
CODES: dict[str, Severity] = {
    # outdated
    "STALE_STATEMENT": Severity.HIGH,
    "FUTURE_DATED_STATEMENT": Severity.HIGH,
    # missing / unexpected
    "MISSING_POSITION": Severity.HIGH,
    "UNEXPECTED_POSITION": Severity.MEDIUM,
    # duplicated
    "DUPLICATE_POSITION": Severity.HIGH,
    # inconsistent
    "QUANTITY_MISMATCH": Severity.HIGH,
    "POSITION_DETAIL_MISMATCH": Severity.HIGH,
    "UNKNOWN_ASSET": Severity.HIGH,
    "INELIGIBLE_ASSET": Severity.MEDIUM,
    "VALUATION_OUT_OF_TOLERANCE": Severity.HIGH,
    # attestation
    "ATTESTATION_REJECTED": Severity.CRITICAL,
    "ATTESTATION_ROOT_MISMATCH": Severity.CRITICAL,
    "ATTESTATION_COUNT_MISMATCH": Severity.CRITICAL,
    "ATTESTATION_VALUE_OVERSTATED": Severity.CRITICAL,
    "ATTESTATION_VALUE_UNDERSTATED": Severity.MEDIUM,
    # supply and register
    "RESERVE_SHORTFALL": Severity.CRITICAL,
    "SUPPLY_REGISTER_BREAK": Severity.HIGH,
    "HOLDER_REGISTER_BREAK": Severity.HIGH,
}


@dataclass(frozen=True)
class ReconException:
    code: str
    ref: str
    detail: str

    @property
    def severity(self) -> Severity:
        return CODES[self.code]


@dataclass
class ReconReport:
    statement_id: str
    as_of: int
    exceptions: list[ReconException] = field(default_factory=list)
    recomputed_eligible_value: int = 0
    attested_value: int | None = None
    total_supply: int | None = None

    def add(self, code: str, ref: str, detail: str) -> None:
        if code not in CODES:
            raise KeyError(code)
        self.exceptions.append(ReconException(code, ref, detail))

    @property
    def codes(self) -> set[str]:
        return {e.code for e in self.exceptions}

    @property
    def clean(self) -> bool:
        """No exception above INFO/MEDIUM: reserves may be relied on for issuance decisions."""
        return not any(e.severity in (Severity.CRITICAL, Severity.HIGH) for e in self.exceptions)

    @property
    def coverage_bps(self) -> int | None:
        if not self.total_supply:
            return None
        return self.recomputed_eligible_value * 10_000 // self.total_supply


@dataclass(frozen=True)
class Policy:
    freshness_window: int = 24 * 3600
    valuation_tolerance_bps: int = 50


@dataclass(frozen=True)
class AttestationInput:
    attestation: Attestation
    signature: bytes
    domain: Domain
    expected_signer: str
    last_sequence: int = 0
    last_as_of: int = 0


def reconcile(
    stmt: Statement,
    book: list[BookPosition],
    refs: dict[str, AssetRef],
    *,
    now: int,
    policy: Policy = Policy(),
    attestation: AttestationInput | None = None,
    total_supply: int | None = None,
    register_total: int | None = None,
    holder_breaks: list[tuple[str, int, int]] | None = None,
) -> ReconReport:
    report = ReconReport(stmt.statement_id, stmt.as_of)

    # --- outdated
    if stmt.as_of > now:
        report.add(
            "FUTURE_DATED_STATEMENT", stmt.statement_id, f"as_of {format_ts(stmt.as_of)} is in the future"
        )
    elif now - stmt.as_of > policy.freshness_window:
        report.add(
            "STALE_STATEMENT",
            stmt.statement_id,
            f"as_of {format_ts(stmt.as_of)} older than {policy.freshness_window // 3600} h",
        )

    # --- duplicated
    counts = Counter(h.position_code for h in stmt.positions)
    for code, n in sorted(counts.items()):
        if n > 1:
            report.add("DUPLICATE_POSITION", code, f"appears {n} times in the statement")

    # --- missing / unexpected / inconsistent against the issuer's book
    booked = {p.position_code: p for p in book}
    seen = {h.position_code: h for h in stmt.positions}
    for code in sorted(booked.keys() - seen.keys()):
        report.add("MISSING_POSITION", code, "booked by the issuer but absent from the custodian statement")
    for code in sorted(seen.keys() - booked.keys()):
        report.add("UNEXPECTED_POSITION", code, "in the statement but not in the issuer's custody book")
    for code in sorted(seen.keys() & booked.keys()):
        h, b = seen[code], booked[code]
        if (h.asset_code, h.account_code) != (b.asset_code, b.account_code):
            report.add(
                "POSITION_DETAIL_MISMATCH",
                code,
                f"statement {h.asset_code}/{h.account_code} vs book {b.asset_code}/{b.account_code}",
            )
        if h.quantity != b.quantity:
            report.add("QUANTITY_MISMATCH", code, f"statement {h.quantity} vs book {b.quantity}")

    # --- asset eligibility and independent valuation
    for h in stmt.positions:
        ref = refs.get(h.asset_code)
        if ref is None:
            report.add("UNKNOWN_ASSET", h.position_code, f"{h.asset_code} is not in the asset register")
            continue
        if not ref.is_eligible_at(stmt.as_of):
            why = "matured" if stmt.as_of >= ref.maturity else "not programme-eligible"
            report.add(
                "INELIGIBLE_ASSET", h.position_code, f"{h.asset_code} {why}; counts zero towards reserves"
            )
        expected = ref.reference_value(h.quantity)
        if expected and abs(h.market_value - expected) * 10_000 > expected * policy.valuation_tolerance_bps:
            report.add(
                "VALUATION_OUT_OF_TOLERANCE",
                h.position_code,
                f"market value {h.market_value} vs reference {expected}"
                f" (tolerance {policy.valuation_tolerance_bps} bps)",
            )

    report.recomputed_eligible_value = eligible_reserve_value(stmt, refs)

    # --- attestation: authentic, fresh, and consistent with the lines it claims to cover
    if attestation is not None:
        att = attestation.attestation
        report.attested_value = att.eligible_reserve_value
        acc = check_attestation(
            att,
            attestation.signature,
            attestation.domain,
            expected_signer=attestation.expected_signer,
            now=now,
            freshness_window=policy.freshness_window,
            last_sequence=attestation.last_sequence,
            last_as_of=attestation.last_as_of,
        )
        if not acc.accepted:
            report.add("ATTESTATION_REJECTED", f"seq {att.sequence}", ", ".join(acc.problems))
        if att.custodian_id != code_id(stmt.custodian_code) or att.as_of != stmt.as_of:
            report.add(
                "ATTESTATION_REJECTED", f"seq {att.sequence}", "custodian or as_of differs from the statement"
            )
        try:
            root = MerkleTree.from_holdings(list(stmt.positions)).root
        except DuplicateLeafError:
            root = None  # identical duplicate lines: already flagged as DUPLICATE_POSITION
        if root is not None and root != att.merkle_root:
            report.add(
                "ATTESTATION_ROOT_MISMATCH",
                f"seq {att.sequence}",
                "statement lines do not hash to the signed root",
            )
        if att.record_count != len(stmt.positions):
            report.add(
                "ATTESTATION_COUNT_MISMATCH",
                f"seq {att.sequence}",
                f"signed {att.record_count} records, statement has {len(stmt.positions)}",
            )
        if att.eligible_reserve_value > report.recomputed_eligible_value:
            report.add(
                "ATTESTATION_VALUE_OVERSTATED",
                f"seq {att.sequence}",
                f"signed {att.eligible_reserve_value}, lines support {report.recomputed_eligible_value}",
            )
        elif att.eligible_reserve_value < report.recomputed_eligible_value:
            report.add(
                "ATTESTATION_VALUE_UNDERSTATED",
                f"seq {att.sequence}",
                f"signed {att.eligible_reserve_value}, lines support {report.recomputed_eligible_value}",
            )

    # --- supply vs reserves, and token ledger vs register of record (CTL-34, CTL-42)
    if total_supply is not None:
        report.total_supply = total_supply
        if total_supply > report.recomputed_eligible_value:
            report.add(
                "RESERVE_SHORTFALL",
                "token",
                f"supply {total_supply} exceeds recomputed reserves {report.recomputed_eligible_value}",
            )
        if register_total is not None and register_total != total_supply:
            report.add(
                "SUPPLY_REGISTER_BREAK",
                "token",
                f"on-chain supply {total_supply} vs register {register_total}",
            )
    for holder, onchain, registered in holder_breaks or []:
        report.add("HOLDER_REGISTER_BREAK", holder, f"on-chain {onchain} vs register {registered}")

    return report


def report_markdown(report: ReconReport) -> str:
    lines = [
        f"Statement `{report.statement_id}` as of {format_ts(report.as_of)}",
        "",
        f"- Recomputed eligible reserves: {report.recomputed_eligible_value}",
        f"- Attested value: {report.attested_value if report.attested_value is not None else 'n/a'}",
        f"- Token supply: {report.total_supply if report.total_supply is not None else 'n/a'}",
        f"- Coverage: {report.coverage_bps / 100:.2f}%"
        if report.coverage_bps is not None
        else "- Coverage: n/a",
        f"- Result: {'CLEAN' if report.clean else 'EXCEPTIONS'}",
        "",
    ]
    if report.exceptions:
        lines += ["| Severity | Code | Ref | Detail |", "|---|---|---|---|"]
        lines += [f"| {e.severity} | {e.code} | {e.ref} | {e.detail} |" for e in report.exceptions]
    else:
        lines.append("No exceptions.")
    return "\n".join(lines) + "\n"
