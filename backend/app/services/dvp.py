"""Cross-chain delivery-versus-payment coordinator (Module 08, CTL-39).

The on-chain part is two ``HashTimeLockEscrow`` locks with the same hashlock: the seller's bond lock on chain
A (timeout ``T_A``) and the buyer's cash lock on chain B (timeout ``T_B``). The contracts make each leg
all-or-refund; they cannot make the two legs atomic. What is left is a timing rule, enforced here before
anyone acts:

* ``check_counter_lock``: the buyer's cash lock must match the agreed trade (token, amount, recipient, same
  hashlock) and must expire at least ``margin`` seconds before the bond lock. Without the margin the seller
  can claim the cash at the last moment and the buyer has no time left to use the revealed secret on chain A
  (demonstrated in DVP-SC-07).
* ``may_reveal``: the seller reveals the secret (by claiming the cash) only while there is still
  ``reveal_window`` seconds before ``T_B``, so the claim cannot land after the cash lock expired.
* ``buyer_deadline``: after the secret is visible on chain B, the buyer must claim on chain A before ``T_A``;
  the coordinator reports how much time is left and flags the trade when it is below ``margin``.

The coordinator signs nothing and holds no funds. It is a policy check that a front office or a settlement
agent would run; a party that ignores it only harms itself.
"""

from __future__ import annotations

from dataclasses import dataclass

MIN_MARGIN = 3600  # one hour, the escrow's MIN_TIMELOCK


@dataclass(frozen=True)
class LockView:
    chain_id: int
    escrow: str
    sender: str
    recipient: str
    token: str
    amount: int
    hashlock: bytes
    timeout: int
    state: str = "Locked"  # None, Locked, Claimed, Refunded


@dataclass(frozen=True)
class Trade:
    seller: str
    buyer: str
    bond_token: str
    bond_amount: int
    cash_token: str
    cash_amount: int
    hashlock: bytes


class DvpRefused(Exception):  # noqa: N818
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


@dataclass(frozen=True)
class DvpPolicy:
    margin: int = 6 * 3600
    reveal_window: int = 1800

    def __post_init__(self) -> None:
        if self.margin < MIN_MARGIN:
            raise ValueError(f"margin must be at least {MIN_MARGIN} s")
        if not 0 < self.reveal_window < self.margin:
            raise ValueError("reveal window must be positive and smaller than the margin")


def _same(a: str, b: str) -> bool:
    return a.lower() == b.lower()


def check_bond_lock(trade: Trade, bond: LockView, now: int, policy: DvpPolicy) -> None:
    """Buyer-side check of the seller's lock before the buyer locks any cash."""
    if bond.state != "Locked":
        raise DvpRefused("LEG_NOT_LOCKED", f"bond lock is {bond.state}")
    if not (_same(bond.sender, trade.seller) and _same(bond.recipient, trade.buyer)):
        raise DvpRefused("WRONG_PARTIES", "bond lock parties differ from the trade")
    if not _same(bond.token, trade.bond_token) or bond.amount != trade.bond_amount:
        raise DvpRefused("WRONG_ASSET", "bond lock token or amount differs from the trade")
    if bond.hashlock != trade.hashlock:
        raise DvpRefused("WRONG_HASHLOCK", "bond lock uses another hashlock")
    if bond.timeout - now < 2 * policy.margin:
        raise DvpRefused(
            "TOO_LATE", f"bond lock expires in {bond.timeout - now} s; need {2 * policy.margin} s"
        )


def check_counter_lock(trade: Trade, bond: LockView, cash: LockView, now: int, policy: DvpPolicy) -> None:
    """Seller-side check of the buyer's cash lock before the seller reveals anything."""
    if bond.chain_id == cash.chain_id:
        raise DvpRefused("SAME_CHAIN", "both legs are on one chain; use a single-chain swap")
    if cash.state != "Locked":
        raise DvpRefused("LEG_NOT_LOCKED", f"cash lock is {cash.state}")
    if not (_same(cash.sender, trade.buyer) and _same(cash.recipient, trade.seller)):
        raise DvpRefused("WRONG_PARTIES", "cash lock parties differ from the trade")
    if not _same(cash.token, trade.cash_token) or cash.amount != trade.cash_amount:
        raise DvpRefused("WRONG_ASSET", "cash lock token or amount differs from the trade")
    if cash.hashlock != trade.hashlock or bond.hashlock != trade.hashlock:
        raise DvpRefused("WRONG_HASHLOCK", "legs do not share the trade's hashlock")
    if cash.timeout + policy.margin > bond.timeout:
        raise DvpRefused(
            "MARGIN_TOO_SMALL",
            f"cash lock expires {bond.timeout - cash.timeout} s before the bond lock; need {policy.margin} s",
        )
    if cash.timeout - now <= policy.reveal_window:
        raise DvpRefused("TOO_LATE", "not enough time left to claim the cash safely")


def may_reveal(cash: LockView, now: int, policy: DvpPolicy) -> bool:
    return cash.state == "Locked" and cash.timeout - now > policy.reveal_window


def buyer_deadline(bond: LockView, now: int, policy: DvpPolicy) -> tuple[int, bool]:
    """Seconds the buyer has left to claim the bond with the revealed secret, and whether that is too
    little."""
    left = bond.timeout - now
    return left, left < policy.margin


def settlement_status(bond: LockView, cash: LockView, now: int) -> str:
    """Classify the pair of legs. ``ONE_LEG_FINAL`` is the outcome CTL-39 exists to prevent."""
    states = (bond.state, cash.state)
    if states == ("Claimed", "Claimed"):
        return "SETTLED"
    if states == ("Refunded", "Refunded"):
        return "UNWOUND"
    if "Claimed" in states and "Refunded" in states:
        return "ONE_LEG_FINAL"
    if states == ("Locked", "Claimed"):
        return "BUYER_MUST_CLAIM" if now < bond.timeout else "ONE_LEG_FINAL_PENDING_REFUND"
    if states == ("Claimed", "Locked"):
        return "SELLER_MUST_CLAIM" if now < cash.timeout else "ONE_LEG_FINAL_PENDING_REFUND"
    if "Refunded" in states or now >= min(bond.timeout, cash.timeout):
        return "REFUND_DUE"
    return "IN_PROGRESS"
