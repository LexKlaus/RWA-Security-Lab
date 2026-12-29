"""Investor portal endpoints: object-level authorisation on every record (CTL-22, API1:2023).

The SQL has no tenant filter of its own to forget: row-level security hides rows of other investors and firms,
and each handler treats "not visible" as "does not exist".
"""

from __future__ import annotations

import secrets
from datetime import timedelta
from typing import Annotated

import psycopg
from eth_account import Account
from eth_account.messages import encode_defunct
from fastapi import APIRouter, Depends, Path, Query, Request

from app.api.core import Access, ApiError, Platform, Principal, audit, get_platform, not_found
from app.api.schemas import (
    CaseId,
    HoldingOut,
    InvestorId,
    InvestorOut,
    KycCaseOut,
    KycSubmitIn,
    RedemptionIn,
    RedemptionOut,
    RequestId,
    StatusOut,
    WalletBindIn,
    WalletChallengeIn,
    WalletChallengeOut,
)
from app.crypto.fieldenc import aad

router = APIRouter(tags=["investor"])
Plat = Annotated[Platform, Depends(get_platform)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=100_000)]
InvestorIdPath = Annotated[InvestorId, Path()]

READERS = ("investor", "firm_admin", "compliance_officer", "issuer_operator")
Reader = Annotated[Principal, Depends(Access(*READERS))]
Investor = Annotated[Principal, Depends(Access("investor"))]
InvestorMfa = Annotated[Principal, Depends(Access("investor", mfa=True))]

CHALLENGE_TTL = timedelta(minutes=5)


def mask(value: str, visible: int = 1) -> str:
    """Keep the first character(s) of each word. The number of stars is fixed, which hides the length."""
    return " ".join(part[:visible] + "***" for part in value.split())


def mask_number(value: str) -> str:
    return "******" + value[-2:]


def investor_out(platform: Platform, reader: Principal, row: tuple) -> InvestorOut:
    investor_id, org_id, name_enc, country, kind = row
    if reader.role == "issuer_operator":
        name = None  # not needed for operations, so not sent and not even decrypted
    else:
        name = platform.cipher.decrypt_text(name_enc, aad("investors", "legal_name", investor_id))
        if reader.role == "compliance_officer":
            name = mask(name)  # the full name needs the audited reveal endpoint
    return InvestorOut(
        investor_id=investor_id, org_id=org_id, legal_name=name, country_code=country, investor_type=kind
    )


INVESTOR_COLUMNS = "investor_id, org_id, legal_name_enc, country_code, investor_type"


def visible_investor(conn: psycopg.Connection, investor_id: str, action: str) -> tuple:
    row = conn.execute(
        f"SELECT {INVESTOR_COLUMNS} FROM investors WHERE investor_id = %s",  # noqa: S608 - fixed column list
        (investor_id,),
    ).fetchone()
    if row is None:
        raise not_found(action, investor_id)
    return row


@router.get("/investors")
def list_investors(user: Reader, platform: Plat, limit: Limit = 50, offset: Offset = 0) -> list[InvestorOut]:
    with platform.tx(user) as conn:
        rows = conn.execute(
            f"SELECT {INVESTOR_COLUMNS} FROM investors ORDER BY investor_id LIMIT %s OFFSET %s",  # noqa: S608
            (limit, offset),
        ).fetchall()
    return [investor_out(platform, user, r) for r in rows]


@router.get("/investors/{investor_id}")
def get_investor(investor_id: InvestorIdPath, user: Reader, platform: Plat) -> InvestorOut:
    with platform.tx(user) as conn:
        return investor_out(platform, user, visible_investor(conn, investor_id, "investor.read"))


def _holding(conn: psycopg.Connection, investor_id: str) -> tuple[int, int]:
    held = conn.execute(
        "SELECT units FROM register_holdings WHERE investor_id = %s", (investor_id,)
    ).fetchone()
    # Approved requests still count: the units leave the register only when the redemption settles on-chain.
    reserved = conn.execute(
        "SELECT coalesce(sum(units), 0) FROM redemption_requests"
        " WHERE investor_id = %s AND status IN ('pending', 'approved')",
        (investor_id,),
    ).fetchone()[0]
    return int(held[0]) if held else 0, int(reserved)


@router.get("/investors/{investor_id}/holding")
def get_holding(investor_id: InvestorIdPath, user: Reader, platform: Plat) -> HoldingOut:
    with platform.tx(user) as conn:
        visible_investor(conn, investor_id, "holding.read")
        held, reserved = _holding(conn, investor_id)
        wallets = conn.execute(
            "SELECT wallet FROM investor_wallets WHERE investor_id = %s ORDER BY wallet", (investor_id,)
        ).fetchall()
    return HoldingOut(
        investor_id=investor_id,
        units=str(held),
        pending_redemption_units=str(reserved),
        available_units=str(max(0, held - reserved)),
        wallets=[w[0] for w in wallets],
    )


# ---------------------------------------------------------------- wallets: proof of control before binding


def wallet_message(investor_id: str, wallet: str, nonce: str) -> str:
    return (
        "RWA Security Lab (SIMULATION, no legal effect)\n"
        f"Link wallet {wallet} to investor {investor_id}.\n"
        f"Chain: 31337\nNonce: {nonce}"
    )


@router.post("/wallets/challenge")
def wallet_challenge(body: WalletChallengeIn, user: InvestorMfa, platform: Plat) -> WalletChallengeOut:
    platform.limit("wallet", str(user.user_id), 10, 60)
    nonce, wallet = secrets.token_hex(16), body.wallet.lower()
    with platform.tx(user) as conn:
        conn.execute(
            "INSERT INTO wallet_challenges (nonce, investor_id, wallet, expires_at) VALUES (%s,%s,%s,%s)",
            (nonce, user.investor_id, wallet, platform.now() + CHALLENGE_TTL),
        )
    return WalletChallengeOut(nonce=nonce, message=wallet_message(user.investor_id, wallet, nonce))


@router.post("/wallets", status_code=201)
def bind_wallet(body: WalletBindIn, request: Request, user: InvestorMfa, platform: Plat) -> StatusOut:
    with platform.tx(user) as conn:
        # Marking the challenge as used and reading it is one statement, so parallel requests cannot share it.
        row = conn.execute(
            "UPDATE wallet_challenges SET used_at = %s"
            " WHERE nonce = %s AND used_at IS NULL AND expires_at > %s RETURNING wallet",
            (platform.now(), body.nonce, platform.now()),
        ).fetchone()
        if row is None:
            raise ApiError(
                400, "bad_challenge", "Unknown, used or expired challenge.", audit=("wallet.bind", "nonce")
            )
        wallet = row[0]
        try:
            message = encode_defunct(text=wallet_message(user.investor_id, wallet, body.nonce))
            signer = Account.recover_message(message, signature=body.signature).lower()
        except Exception:  # noqa: BLE001 - any malformed signature is simply a wrong signature
            signer = ""
        if signer != wallet:
            raise ApiError(
                400, "bad_signature", "The signature is not from this wallet.", audit=("wallet.bind", wallet)
            )
        try:
            conn.execute(
                "INSERT INTO investor_wallets (wallet, investor_id, bound_at) VALUES (%s,%s,%s)",
                (wallet, user.investor_id, platform.now()),
            )
        except psycopg.errors.UniqueViolation:
            raise ApiError(
                409, "wallet_in_use", "This wallet cannot be linked.", audit=("wallet.bind", wallet)
            ) from None
        audit(conn, platform, user, request, "wallet.bind", wallet)
    return StatusOut(status="linked")


# ---------------------------------------------------------------- KYC submission

KYC_COLUMNS = "case_id, investor_id, document_type, document_number_enc, status, submitted_at"


def kyc_out(platform: Platform, row: tuple) -> KycCaseOut:
    number = platform.cipher.decrypt_text(row[3], aad("kyc_cases", "document_number", row[0]))
    return KycCaseOut(
        case_id=row[0],
        investor_id=row[1],
        document_type=row[2],
        document_number_masked=mask_number(number),
        status=row[4],
        submitted_at=row[5],
    )


@router.post("/kyc-cases", status_code=201)
def submit_kyc(body: KycSubmitIn, request: Request, user: InvestorMfa, platform: Plat) -> KycCaseOut:
    case_id = "KYC-" + secrets.token_hex(8)
    number = platform.cipher.encrypt(body.document_number, aad("kyc_cases", "document_number", case_id))
    row = (case_id, user.investor_id, body.document_type, number, "submitted", platform.now())
    with platform.tx(user) as conn:
        try:
            conn.execute(f"INSERT INTO kyc_cases ({KYC_COLUMNS}) VALUES (%s,%s,%s,%s,%s,%s)", row)  # noqa: S608
        except psycopg.errors.UniqueViolation:
            raise ApiError(409, "case_open", "A KYC case is already open.") from None
        audit(conn, platform, user, request, "kyc.submit", case_id)
    return kyc_out(platform, row)


KycReader = Annotated[Principal, Depends(Access("investor", "compliance_officer"))]


@router.get("/kyc-cases")
def list_kyc(user: KycReader, platform: Plat, limit: Limit = 50, offset: Offset = 0) -> list[KycCaseOut]:
    with platform.tx(user) as conn:
        rows = conn.execute(
            f"SELECT {KYC_COLUMNS} FROM kyc_cases ORDER BY submitted_at DESC, case_id LIMIT %s OFFSET %s",  # noqa: S608
            (limit, offset),
        ).fetchall()
    return [kyc_out(platform, r) for r in rows]


@router.get("/kyc-cases/{case_id}")
def get_kyc(case_id: Annotated[CaseId, Path()], user: KycReader, platform: Plat) -> KycCaseOut:
    with platform.tx(user) as conn:
        row = conn.execute(
            f"SELECT {KYC_COLUMNS} FROM kyc_cases WHERE case_id = %s",  # noqa: S608
            (case_id,),
        ).fetchone()
        if row is None:
            raise not_found("kyc.read", case_id)
    return kyc_out(platform, row)


# ---------------------------------------------------------------- redemption requests

RED_COLUMNS = "request_id, investor_id, units, status, requested_at"
RedemptionReader = Annotated[
    Principal, Depends(Access("investor", "firm_admin", "issuer_operator", "compliance_officer", "auditor"))
]


def redemption_out(row: tuple) -> RedemptionOut:
    return RedemptionOut(
        request_id=row[0], investor_id=row[1], units=str(int(row[2])), status=row[3], requested_at=row[4]
    )


@router.post("/redemptions", status_code=201)
def request_redemption(
    body: RedemptionIn, request: Request, user: InvestorMfa, platform: Plat
) -> RedemptionOut:
    platform.limit("redemption", str(user.user_id), 10, 60)
    units, request_id = int(body.units), "RED-" + secrets.token_hex(8)
    with platform.tx(user) as conn:
        # One request at a time per investor, so two parallel requests cannot both pass the balance check.
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"redemption:{user.investor_id}",))
        held, reserved = _holding(conn, user.investor_id)
        if units > held - reserved:
            raise ApiError(409, "insufficient_units", "Not enough available units.")
        row = (request_id, user.investor_id, units, "pending", platform.now())
        conn.execute(
            f"INSERT INTO redemption_requests ({RED_COLUMNS}, requested_by) VALUES (%s,%s,%s,%s,%s,%s)",  # noqa: S608
            (*row, user.user_id),
        )
        audit(conn, platform, user, request, "redemption.request", request_id, units=str(units))
    return redemption_out(row)


@router.get("/redemptions")
def list_redemptions(
    user: RedemptionReader, platform: Plat, limit: Limit = 50, offset: Offset = 0
) -> list[RedemptionOut]:
    with platform.tx(user) as conn:
        rows = conn.execute(
            f"SELECT {RED_COLUMNS} FROM redemption_requests"  # noqa: S608
            " ORDER BY requested_at DESC, request_id LIMIT %s OFFSET %s",
            (limit, offset),
        ).fetchall()
    return [redemption_out(r) for r in rows]


@router.get("/redemptions/{request_id}")
def get_redemption(
    request_id: Annotated[RequestId, Path()], user: RedemptionReader, platform: Plat
) -> RedemptionOut:
    with platform.tx(user) as conn:
        row = conn.execute(
            f"SELECT {RED_COLUMNS} FROM redemption_requests WHERE request_id = %s",  # noqa: S608
            (request_id,),
        ).fetchone()
        if row is None:
            raise not_found("redemption.read", request_id)
    return redemption_out(row)


@router.post("/redemptions/{request_id}/cancel")
def cancel_redemption(
    request_id: Annotated[RequestId, Path()], request: Request, user: InvestorMfa, platform: Plat
) -> RedemptionOut:
    with platform.tx(user) as conn:
        row = conn.execute(
            "UPDATE redemption_requests SET status = 'cancelled', decided_by = %s, decided_at = %s"  # noqa: S608
            f" WHERE request_id = %s AND status = 'pending' RETURNING {RED_COLUMNS}",
            (user.user_id, platform.now(), request_id),
        ).fetchone()
        if row is None:
            raise not_found("redemption.cancel", request_id)
        audit(conn, platform, user, request, "redemption.cancel", request_id)
    return redemption_out(row)
