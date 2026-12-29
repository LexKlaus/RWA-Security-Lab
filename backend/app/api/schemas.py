"""Request and response models (Module 09, CTL-23). Requests refuse unknown fields; responses list each field.

Response models are explicit so that a new database column can never leak by accident (API3:2023).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

InvestorId = Annotated[str, StringConstraints(pattern=r"^INV-[0-9]{4,10}$")]
OrgId = Annotated[str, StringConstraints(pattern=r"^ORG-[A-Z0-9-]{1,40}$")]
AssetCode = Annotated[str, StringConstraints(pattern=r"^SIM-[A-Z0-9-]{1,30}$")]
CaseId = Annotated[str, StringConstraints(pattern=r"^KYC-[0-9a-f]{16}$")]
RequestId = Annotated[str, StringConstraints(pattern=r"^RED-[0-9a-f]{16}$")]
ChangeId = Annotated[str, StringConstraints(pattern=r"^CHG-[0-9a-f]{16}$")]
Address = Annotated[str, StringConstraints(pattern=r"^0x[0-9a-fA-F]{40}$")]
# Printable text without control characters, so nothing can forge log lines or terminal output.
Reason = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=5, max_length=200, pattern=r"^[^\x00-\x1f\x7f]+$"),
]
PersonName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=2, max_length=100, pattern=r"^[^\x00-\x1f\x7f<>]+$"),
]
# Integers travel as decimal strings: JavaScript numbers lose precision above 2^53.
Units = Annotated[str, StringConstraints(pattern=r"^[1-9][0-9]{0,29}$")]


class In(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class LoginIn(In):
    username: Annotated[str, StringConstraints(pattern=r"^[a-z0-9.]{3,40}$")]
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class MfaIn(In):
    code: Annotated[str, StringConstraints(pattern=r"^[0-9]{6}$")]


class WalletChallengeIn(In):
    wallet: Address


class WalletBindIn(In):
    nonce: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
    signature: Annotated[str, StringConstraints(pattern=r"^0x[0-9a-fA-F]{130}$")]


class KycSubmitIn(In):
    document_type: Literal["passport", "national_id"]
    document_number: Annotated[str, StringConstraints(pattern=r"^[A-Z0-9-]{5,30}$")]


class RedemptionIn(In):
    units: Units


class DecisionIn(In):
    decision: Literal["approve", "reject"]


class RevealIn(In):
    reason: Reason


class AssetChangeIn(In):
    eligible: bool
    haircut_bps: Annotated[int, Field(ge=0, le=9999)]
    reason: Reason


class InvestorIn(In):
    investor_id: InvestorId
    org_id: OrgId
    legal_name: PersonName
    date_of_birth: Annotated[date, Field(strict=False)]
    country_code: Annotated[int, Field(ge=1, le=999)]
    investor_type: Literal["professional", "retail"]


class KycEventIn(In):
    event_id: Annotated[str, StringConstraints(pattern=r"^evt_[0-9a-zA-Z]{8,64}$")]
    case_id: CaseId
    result: Literal["passed", "failed"]


# ---------------------------------------------------------------- responses


class SessionOut(BaseModel):
    username: str
    role: str
    org_id: str
    org_name: str
    investor_id: str | None
    mfa_active: bool
    csrf_token: str


class InvestorOut(BaseModel):
    """``legal_name`` is masked unless the reader is the investor or the investor's own firm."""

    investor_id: str
    org_id: str
    legal_name: str | None
    country_code: int
    investor_type: str


class HoldingOut(BaseModel):
    investor_id: str
    units: str
    pending_redemption_units: str
    available_units: str
    wallets: list[str]


class WalletChallengeOut(BaseModel):
    nonce: str
    message: str


class KycCaseOut(BaseModel):
    case_id: str
    investor_id: str
    document_type: str
    document_number_masked: str
    status: str
    submitted_at: datetime


class KycRevealOut(BaseModel):
    case_id: str
    legal_name: str
    date_of_birth: str
    document_number: str


class RedemptionOut(BaseModel):
    request_id: str
    investor_id: str
    units: str
    status: str
    requested_at: datetime


class AssetOut(BaseModel):
    code: str
    name: str
    maturity: datetime
    coupon_bps: int
    eligible: bool
    haircut_bps: int


class AssetChangeOut(BaseModel):
    change_id: str
    asset_code: str
    eligible: bool
    haircut_bps: int
    reason: str
    status: str
    proposed_by: str
    proposed_at: datetime


class CustodyPositionOut(BaseModel):
    position_code: str
    asset_code: str
    account_code: str
    quantity: str


class AuditOut(BaseModel):
    id: int
    at: datetime
    actor: str
    actor_role: str
    action: str
    target: str
    outcome: str
    request_id: str


class AuditCheckOut(BaseModel):
    intact: bool
    entries: int
    first_broken_id: int | None


class StatusOut(BaseModel):
    status: str
