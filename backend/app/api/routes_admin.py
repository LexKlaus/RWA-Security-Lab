"""Staff endpoints: issuer, compliance, custodian and auditor functions (CTL-22, API5:2023).

Each changing endpoint needs a recent one-time code. Decisions that affect assets need a second person.
"""

from __future__ import annotations

import secrets
from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, Path, Request

from app.api.core import Access, ApiError, Principal, audit, not_found
from app.api.routes_investor import (
    KYC_COLUMNS,
    RED_COLUMNS,
    Limit,
    Offset,
    Plat,
    investor_out,
    kyc_out,
    redemption_out,
    visible_investor,
)
from app.api.schemas import (
    AssetChangeIn,
    AssetChangeOut,
    AssetCode,
    AssetOut,
    AuditCheckOut,
    AuditOut,
    CaseId,
    ChangeId,
    CustodyPositionOut,
    DecisionIn,
    InvestorIn,
    InvestorOut,
    KycCaseOut,
    KycRevealOut,
    RedemptionOut,
    RequestId,
    RevealIn,
)
from app.crypto.fieldenc import aad
from app.db.migrate import insert_investor

router = APIRouter(prefix="/admin", tags=["admin"])
IssuerMfa = Annotated[Principal, Depends(Access("issuer_operator", mfa=True))]
ComplianceMfa = Annotated[Principal, Depends(Access("compliance_officer", mfa=True))]
AssetReader = Annotated[Principal, Depends(Access("issuer_operator", "custodian_operator", "auditor"))]
ChangeReader = Annotated[Principal, Depends(Access("issuer_operator", "auditor"))]
CustodyReader = Annotated[Principal, Depends(Access("issuer_operator", "custodian_operator", "auditor"))]
Auditor = Annotated[Principal, Depends(Access("auditor"))]


# ---------------------------------------------------------------- investors and KYC (compliance)


@router.post("/investors", status_code=201)
def register_investor(body: InvestorIn, request: Request, user: ComplianceMfa, platform: Plat) -> InvestorOut:
    with platform.tx(user) as conn:
        firm = conn.execute(
            "SELECT 1 FROM organisations WHERE org_id = %s AND kind = 'investor_firm'", (body.org_id,)
        ).fetchone()
        if firm is None:
            raise ApiError(422, "unknown_org", "Unknown investor firm.")
        if conn.execute("SELECT 1 FROM investors WHERE investor_id = %s", (body.investor_id,)).fetchone():
            raise ApiError(409, "exists", "This investor id is already registered.")
        data = body.model_dump()
        data["date_of_birth"] = body.date_of_birth.isoformat()
        insert_investor(conn, platform.cipher, **data)
        audit(conn, platform, user, request, "investor.register", body.investor_id, org_id=body.org_id)
        return investor_out(platform, user, visible_investor(conn, body.investor_id, "investor.register"))


@router.post("/kyc-cases/{case_id}/decision")
def decide_kyc(
    case_id: Annotated[CaseId, Path()],
    body: DecisionIn,
    request: Request,
    user: ComplianceMfa,
    platform: Plat,
) -> KycCaseOut:
    """Approval needs a provider result first; a provider result alone never approves anyone (TM-012)."""
    with platform.tx(user) as conn:
        row = conn.execute(
            f"SELECT {KYC_COLUMNS} FROM kyc_cases WHERE case_id = %s FOR UPDATE",  # noqa: S608
            (case_id,),
        ).fetchone()
        if row is None:
            raise not_found("kyc.decide", case_id)
        allowed = {
            "approve": {"provider_passed"},
            "reject": {"submitted", "provider_passed", "provider_failed"},
        }
        if row[4] not in allowed[body.decision]:
            raise ApiError(409, "wrong_state", f"Not possible while the case is {row[4]}.")
        status = "approved" if body.decision == "approve" else "rejected"
        conn.execute(
            "UPDATE kyc_cases SET status = %s, decided_at = %s, decided_by = %s WHERE case_id = %s",
            (status, platform.now(), user.user_id, case_id),
        )
        audit(conn, platform, user, request, f"kyc.{body.decision}", case_id)
    return kyc_out(platform, (*row[:4], status, row[5]))


@router.post("/kyc-cases/{case_id}/reveal")
def reveal_kyc(
    case_id: Annotated[CaseId, Path()], body: RevealIn, request: Request, user: ComplianceMfa, platform: Plat
) -> KycRevealOut:
    """Unmasked personal data: a separate, rate-limited action with a stated reason, always audited."""
    platform.limit("reveal", str(user.user_id), 10, 3600)
    with platform.tx(user) as conn:
        row = conn.execute(
            "SELECT k.investor_id, k.document_number_enc, i.legal_name_enc, i.date_of_birth_enc"
            " FROM kyc_cases k JOIN investors i USING (investor_id) WHERE k.case_id = %s",
            (case_id,),
        ).fetchone()
        if row is None:
            raise not_found("kyc.reveal", case_id)
        audit(conn, platform, user, request, "kyc.reveal", case_id, reason=body.reason)
        dec = platform.cipher.decrypt_text
        return KycRevealOut(
            case_id=case_id,
            document_number=dec(row[1], aad("kyc_cases", "document_number", case_id)),
            legal_name=dec(row[2], aad("investors", "legal_name", row[0])),
            date_of_birth=dec(row[3], aad("investors", "date_of_birth", row[0])),
        )


# ---------------------------------------------------------------- redemptions (issuer)


@router.post("/redemptions/{request_id}/decision")
def decide_redemption(
    request_id: Annotated[RequestId, Path()],
    body: DecisionIn,
    request: Request,
    user: IssuerMfa,
    platform: Plat,
) -> RedemptionOut:
    """Records the off-chain decision. Settlement still needs the on-chain quorum (Modules 04 and 07)."""
    status = "approved" if body.decision == "approve" else "rejected"
    with platform.tx(user) as conn:
        row = conn.execute(
            "UPDATE redemption_requests SET status = %s, decided_by = %s, decided_at = %s"  # noqa: S608
            f" WHERE request_id = %s AND status = 'pending' RETURNING {RED_COLUMNS}",
            (status, user.user_id, platform.now(), request_id),
        ).fetchone()
        if row is None:
            raise not_found("redemption.decide", request_id)
        audit(conn, platform, user, request, f"redemption.{body.decision}", request_id)
    return redemption_out(row)


# ---------------------------------------------------------------- asset register: maker-checker (issuer)


@router.get("/assets")
def list_assets(user: AssetReader, platform: Plat, limit: Limit = 50, offset: Offset = 0) -> list[AssetOut]:
    with platform.tx(user) as conn:
        rows = conn.execute(
            "SELECT code, name, maturity, coupon_bps, eligible, haircut_bps FROM assets"
            " ORDER BY code LIMIT %s OFFSET %s",
            (limit, offset),
        ).fetchall()
    return [
        AssetOut(code=r[0], name=r[1], maturity=r[2], coupon_bps=r[3], eligible=r[4], haircut_bps=r[5])
        for r in rows
    ]


CHANGE_SELECT = (
    "SELECT c.change_id, c.asset_code, c.eligible, c.haircut_bps, c.reason, c.status,"
    " u.username, c.proposed_at"
    " FROM asset_changes c JOIN users u ON u.user_id = c.proposed_by"
)


def change_out(r: tuple) -> AssetChangeOut:
    return AssetChangeOut(
        change_id=r[0],
        asset_code=r[1],
        eligible=r[2],
        haircut_bps=r[3],
        reason=r[4],
        status=r[5],
        proposed_by=r[6],
        proposed_at=r[7],
    )


@router.get("/asset-changes")
def list_changes(
    user: ChangeReader, platform: Plat, limit: Limit = 50, offset: Offset = 0
) -> list[AssetChangeOut]:
    with platform.tx(user) as conn:
        rows = conn.execute(
            CHANGE_SELECT + " ORDER BY c.proposed_at DESC, c.change_id LIMIT %s OFFSET %s", (limit, offset)
        ).fetchall()
    return [change_out(r) for r in rows]


@router.post("/assets/{code}/changes", status_code=201)
def propose_change(
    code: Annotated[AssetCode, Path()], body: AssetChangeIn, request: Request, user: IssuerMfa, platform: Plat
) -> AssetChangeOut:
    change_id, now = "CHG-" + secrets.token_hex(8), platform.now()
    with platform.tx(user) as conn:
        if conn.execute("SELECT 1 FROM assets WHERE code = %s", (code,)).fetchone() is None:
            raise not_found("asset.propose", code)
        conn.execute(
            "INSERT INTO asset_changes (change_id, asset_code, eligible, haircut_bps, reason, status,"
            " proposed_by, proposed_at) VALUES (%s,%s,%s,%s,%s,'proposed',%s,%s)",
            (change_id, code, body.eligible, body.haircut_bps, body.reason, user.user_id, now),
        )
        audit(conn, platform, user, request, "asset.propose", change_id, asset=code)
        return change_out(conn.execute(CHANGE_SELECT + " WHERE c.change_id = %s", (change_id,)).fetchone())


@router.post("/asset-changes/{change_id}/decision")
def decide_change(
    change_id: Annotated[ChangeId, Path()],
    body: DecisionIn,
    request: Request,
    user: IssuerMfa,
    platform: Plat,
) -> AssetChangeOut:
    status = "approved" if body.decision == "approve" else "rejected"
    with platform.tx(user) as conn:
        found = conn.execute(
            "SELECT proposed_by, status FROM asset_changes WHERE change_id = %s", (change_id,)
        ).fetchone()
        if found is None:
            raise not_found("asset.decide", change_id)
        if found[0] == user.user_id:
            raise ApiError(
                403, "self_approval", "A second person must decide.", audit=("asset.self_approval", change_id)
            )
        row = conn.execute(
            "UPDATE asset_changes SET status = %s, decided_by = %s, decided_at = %s"
            " WHERE change_id = %s AND status = 'proposed' RETURNING asset_code, eligible, haircut_bps",
            (status, user.user_id, platform.now(), change_id),
        ).fetchone()
        if row is None:
            raise ApiError(409, "wrong_state", "This change was already decided.")
        if status == "approved":
            conn.execute(
                "UPDATE assets SET eligible = %s, haircut_bps = %s WHERE code = %s", (row[1], row[2], row[0])
            )
        audit(conn, platform, user, request, f"asset.{body.decision}", change_id, asset=row[0])
        return change_out(conn.execute(CHANGE_SELECT + " WHERE c.change_id = %s", (change_id,)).fetchone())


# ---------------------------------------------------------------- custody book and audit log


@router.get("/custody-positions")
def list_positions(
    user: CustodyReader, platform: Plat, limit: Limit = 50, offset: Offset = 0
) -> list[CustodyPositionOut]:
    with platform.tx(user) as conn:
        rows = conn.execute(
            "SELECT position_code, asset_code, account_code, quantity FROM custody_book"
            " ORDER BY position_code LIMIT %s OFFSET %s",
            (limit, offset),
        ).fetchall()
    return [
        CustodyPositionOut(position_code=r[0], asset_code=r[1], account_code=r[2], quantity=str(int(r[3])))
        for r in rows
    ]


@router.get("/audit")
def list_audit(user: Auditor, platform: Plat, limit: Limit = 50, offset: Offset = 0) -> list[AuditOut]:
    with platform.tx(user) as conn:
        rows = conn.execute(
            "SELECT id, at, actor, actor_role, action, target, outcome, request_id FROM audit_log"
            " ORDER BY id DESC LIMIT %s OFFSET %s",
            (limit, offset),
        ).fetchall()
    names = ("id", "at", "actor", "actor_role", "action", "target", "outcome", "request_id")
    return [AuditOut(**dict(zip(names, r, strict=True))) for r in rows]


@router.get("/audit/verify")
def verify_audit(user: Auditor, platform: Plat) -> AuditCheckOut:
    platform.limit("audit-verify", str(user.user_id), 6, 60)
    with platform.tx(user) as conn:
        return audit_check(conn)


def audit_check(conn: psycopg.Connection) -> AuditCheckOut:
    count = conn.execute("SELECT count(*) FROM audit_log").fetchone()[0]
    broken = conn.execute("SELECT id FROM audit_first_break()").fetchone()
    return AuditCheckOut(intact=broken is None, entries=count, first_broken_id=broken[0] if broken else None)
