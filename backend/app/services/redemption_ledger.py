"""Off-chain redemption ledger rebuilt from RedemptionQueue events (Module 07, CTL-16, TM-026 and TM-029).

Operations and audit read the queue's events and rebuild every request's history: who asked, who approved at
which NAV, who was paid how much and when. The ledger also re-checks the on-chain state machine from the
outside, so a break (a second payout, a payout without approval, a payout that differs from the approved
amount) is reported even if the contract were faulty or replaced. It never changes anything on-chain.
"""

from __future__ import annotations

from dataclasses import dataclass, field

ALLOWED = {
    "Requested": {None},
    "Approved": {"Pending"},
    "Rejected": {"Pending"},
    "Cancelled": {"Pending"},
    "Claimed": {"Claimable"},
}
NEXT = {
    "Requested": "Pending",
    "Approved": "Claimable",
    "Rejected": "Rejected",
    "Cancelled": "Cancelled",
    "Claimed": "Claimed",
}


@dataclass(frozen=True)
class QueueEvent:
    kind: str  # Requested, Approved, Rejected, Cancelled, Claimed
    request_id: int
    block: int
    tx_hash: str
    actor: str = ""
    shares: int = 0
    assets: int = 0
    price18: int = 0
    nav_as_of: int = 0


@dataclass
class RequestHistory:
    request_id: int
    status: str | None = None
    owner: str = ""
    receiver: str = ""
    shares: int = 0
    approved_assets: int = 0
    paid_assets: int = 0
    events: list[QueueEvent] = field(default_factory=list)


@dataclass(frozen=True)
class LedgerBreak:
    request_id: int
    code: str
    detail: str


@dataclass
class RedemptionLedger:
    requests: dict[int, RequestHistory] = field(default_factory=dict)
    breaks: list[LedgerBreak] = field(default_factory=list)

    def apply(self, e: QueueEvent) -> None:
        h = self.requests.setdefault(e.request_id, RequestHistory(e.request_id))
        h.events.append(e)
        if h.status not in ALLOWED.get(e.kind, set()):
            code = (
                "DOUBLE_SETTLEMENT" if e.kind == "Claimed" and h.status == "Claimed" else "INVALID_TRANSITION"
            )
            self.breaks.append(LedgerBreak(e.request_id, code, f"{e.kind} while {h.status} (tx {e.tx_hash})"))
            if e.kind == "Claimed":
                h.paid_assets += e.assets
            return
        if e.kind == "Requested":
            h.owner, h.receiver, h.shares = e.actor, e.actor, e.shares
        elif e.kind == "Approved":
            h.approved_assets = e.assets
        elif e.kind == "Claimed":
            h.paid_assets += e.assets
            if e.assets != h.approved_assets:
                self.breaks.append(
                    LedgerBreak(
                        e.request_id, "AMOUNT_MISMATCH", f"paid {e.assets}, approved {h.approved_assets}"
                    )
                )
        h.status = NEXT[e.kind]

    def totals(self) -> dict[str, int]:
        pending = sum(h.shares for h in self.requests.values() if h.status == "Pending")
        reserved = sum(h.approved_assets for h in self.requests.values() if h.status == "Claimable")
        paid = sum(h.paid_assets for h in self.requests.values())
        return {"pending_shares": pending, "reserved_assets": reserved, "paid_assets": paid}

    def check_against_chain(self, pending_shares: int, reserved_assets: int) -> list[LedgerBreak]:
        """Compare the rebuilt totals with ``pendingShares()`` and ``reservedAssets()`` on-chain."""
        t = self.totals()
        out = []
        if t["pending_shares"] != pending_shares:
            out.append(
                LedgerBreak(0, "PENDING_MISMATCH", f"ledger {t['pending_shares']} != chain {pending_shares}")
            )
        if t["reserved_assets"] != reserved_assets:
            out.append(
                LedgerBreak(
                    0, "RESERVED_MISMATCH", f"ledger {t['reserved_assets']} != chain {reserved_assets}"
                )
            )
        return out

    def trail(self, request_id: int) -> list[str]:
        h = self.requests[request_id]
        lines = []
        for e in h.events:
            what = {
                "Requested": f"requested {e.shares} token units by {e.actor}",
                "Approved": (
                    f"approved {e.assets} cash units at NAV {e.price18} (as of {e.nav_as_of}) by {e.actor}"
                ),
                "Claimed": f"paid {e.assets} cash units to {e.actor}",
                "Cancelled": f"cancelled by {e.actor}",
                "Rejected": f"rejected by {e.actor}",
            }[e.kind]
            lines.append(f"request {request_id} block {e.block}: {what} (tx {e.tx_hash})")
        return lines
