"""Off-chain register of record and event-driven synchronisation (Module 02, CTL-42 / CTL-34).

Programme terms (fictional) name the issuer's off-chain register as the register of record: it decides who
owns the simulated bond units. The token is a representation. This module applies the token's ``Transfer``
events to the register so the two can be reconciled, and reports every break instead of guessing.

Rules:
* Each event is identified by (block number, log index) and applied at most once (replayed logs are
  ignored).
* Events must arrive in chain order; an older, unseen event means a gap and is refused.
* A wallet that maps to no investor is a break, not a silent skip.
* Re-orgs are out of scope for the local lab (Anvil has instant finality); Module 08 covers finality.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

ZERO_ADDRESS = "0x" + "00" * 20


@dataclass(frozen=True)
class TransferEvent:
    block_number: int
    log_index: int
    from_wallet: str
    to_wallet: str
    value: int

    @property
    def key(self) -> tuple[int, int]:
        return (self.block_number, self.log_index)


class OutOfOrderEvent(ValueError):
    pass


@dataclass
class SyncIssue:
    code: str
    detail: str


@dataclass
class Register:
    """Investor holdings in token base units, keyed by investor id (not wallet)."""

    wallet_to_investor: dict[str, str]
    holdings: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    last_applied: tuple[int, int] = (-1, -1)
    applied: set[tuple[int, int]] = field(default_factory=set)
    issues: list[SyncIssue] = field(default_factory=list)

    def _investor(self, wallet: str) -> str | None:
        return self.wallet_to_investor.get(wallet.lower())

    def apply(self, ev: TransferEvent) -> bool:
        """Apply one event. Returns False if it was already applied."""
        if ev.key in self.applied:
            return False
        if ev.key < self.last_applied:
            raise OutOfOrderEvent(f"event {ev.key} is older than last applied {self.last_applied}")
        mint = ev.from_wallet.lower() == ZERO_ADDRESS
        burn = ev.to_wallet.lower() == ZERO_ADDRESS
        src = None if mint else self._investor(ev.from_wallet)
        dst = None if burn else self._investor(ev.to_wallet)
        if not mint and src is None:
            self.issues.append(SyncIssue("UNMAPPED_WALLET", f"sender {ev.from_wallet} at {ev.key}"))
        if not burn and dst is None:
            self.issues.append(SyncIssue("UNMAPPED_WALLET", f"receiver {ev.to_wallet} at {ev.key}"))
        if src is not None:
            if self.holdings[src] < ev.value:
                self.issues.append(SyncIssue("NEGATIVE_HOLDING", f"{src} would go below zero at {ev.key}"))
            self.holdings[src] -= ev.value
        if dst is not None:
            self.holdings[dst] += ev.value
        self.applied.add(ev.key)
        self.last_applied = ev.key
        return True

    def apply_all(self, events: list[TransferEvent]) -> int:
        return sum(self.apply(e) for e in sorted(events, key=lambda e: e.key))

    @property
    def total(self) -> int:
        return sum(self.holdings.values())


def holder_breaks(register: Register, onchain_balances: dict[str, int]) -> list[tuple[str, int, int]]:
    """Compare on-chain balances, summed per investor, with the register.

    Returns a list of (investor, on-chain units, register units) for every difference.
    """
    per_investor: dict[str, int] = defaultdict(int)
    for wallet, bal in onchain_balances.items():
        inv = register.wallet_to_investor.get(wallet.lower(), f"UNMAPPED:{wallet.lower()}")
        per_investor[inv] += bal
    breaks = []
    for inv in sorted(set(per_investor) | {k for k, v in register.holdings.items() if v}):
        chain, reg = per_investor.get(inv, 0), register.holdings.get(inv, 0)
        if chain != reg:
            breaks.append((inv, chain, reg))
    return breaks
