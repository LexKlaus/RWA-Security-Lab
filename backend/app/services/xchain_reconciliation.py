"""Cross-chain supply reconciliation (Module 08, CTL-20).

The lock-and-mint design keeps one equation true at every block::

    locked on chain A  ==  supply on chain B  +  in flight A->B  +  in flight B->A

"In flight" is a message whose ``MessageSent`` exists on its source chain and whose ``MessageProcessed`` does
not (yet) exist on its destination chain. The two events carry the same message id (EIP-712 struct hash), so
they can be matched without trusting the relayer.

The reconciliation reports, and never "fixes", these breaks:

* ``SUPPLY_MISMATCH``: the equation does not hold (critical: tokens created or lost).
* ``PROCESSED_WITHOUT_SEND``: a destination processed an id no source sent (critical: forged message).
* ``DUPLICATE_PROCESSING``: an id processed more than once (critical: replay).
* ``AMOUNT_MISMATCH``: processed amount differs from sent amount (critical).
* ``STALE_IN_FLIGHT``: a message has been in flight longer than the allowed age (incomplete settlement,
  TM-033): operations must decide between delivering it and escalating; it is never silently dropped.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class SentRecord:
    message_id: str
    direction: str  # "A->B" or "B->A"
    amount: int
    sent_at: int


@dataclass(frozen=True)
class ProcessedRecord:
    message_id: str
    direction: str
    amount: int


@dataclass(frozen=True)
class Break:
    code: str
    severity: str
    detail: str


@dataclass(frozen=True)
class XChainReport:
    locked_a: int
    supply_b: int
    in_flight_a_to_b: int
    in_flight_b_to_a: int
    breaks: tuple[Break, ...]

    @property
    def ok(self) -> bool:
        return not any(b.severity == "critical" for b in self.breaks)


def reconcile(
    locked_a: int,
    supply_b: int,
    sent: list[SentRecord],
    processed: list[ProcessedRecord],
    now: int,
    max_in_flight_age: int,
) -> XChainReport:
    breaks: list[Break] = []
    sent_by_id = {s.message_id: s for s in sent}
    counts = Counter(p.message_id for p in processed)
    for mid, n in counts.items():
        if n > 1:
            breaks.append(Break("DUPLICATE_PROCESSING", "critical", f"{mid} processed {n} times"))
    for p in processed:
        s = sent_by_id.get(p.message_id)
        if s is None:
            breaks.append(Break("PROCESSED_WITHOUT_SEND", "critical", f"{p.message_id} ({p.direction})"))
        elif s.amount != p.amount or s.direction != p.direction:
            breaks.append(
                Break("AMOUNT_MISMATCH", "critical", f"{p.message_id}: sent {s.amount}, got {p.amount}")
            )
    done = set(counts)
    in_flight = [s for s in sent if s.message_id not in done]
    a_to_b = sum(s.amount for s in in_flight if s.direction == "A->B")
    b_to_a = sum(s.amount for s in in_flight if s.direction == "B->A")
    for s in in_flight:
        if now - s.sent_at > max_in_flight_age:
            breaks.append(
                Break("STALE_IN_FLIGHT", "warning", f"{s.message_id} ({s.direction}) for {now - s.sent_at} s")
            )
    if locked_a != supply_b + a_to_b + b_to_a:
        breaks.append(
            Break(
                "SUPPLY_MISMATCH",
                "critical",
                f"locked {locked_a} != supply B {supply_b} + in flight {a_to_b} + {b_to_a}",
            )
        )
    return XChainReport(locked_a, supply_b, a_to_b, b_to_a, tuple(breaks))
