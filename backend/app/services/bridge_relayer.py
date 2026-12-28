"""Simulated bridge attesters and relayer (Module 08, CTL-19 and CTL-38).

Flow for one transfer:

1. The source endpoint emits ``MessageSent``.
2. Each attester reads it from TWO independent RPC sources, waits for the confirmation depth, re-derives the
   message id and signs.
3. The relayer (untrusted) collects M signatures, sorts them and submits ``receiveMessage`` on the destination
   endpoint.

An attester signs only when ALL of these hold (otherwise it refuses with a code and signs nothing):

* ``FINALITY``: the event's block is at least ``confirmations`` blocks deep on both sources (TM-032).
* ``RPC_MISMATCH``: both sources report the same block hash at the event's height and the same log (TM-042).
* ``REORGED``: the block hash recorded when the event was first seen still matches; a reorg drops the event.
* ``ID_MISMATCH``: the id in the log topic equals the id recomputed from the decoded fields.
* ``ROUTE``: the message goes from the configured source endpoint to the configured destination endpoint.
* ``LIMIT``: the amount is within the attester's per-message limit (defence in depth: the contract has its
  own).
* ``ALREADY_SIGNED``: each message id is signed once; a second request is refused and logged.

The relayer holds no key. Anyone may relay; a forged or replayed message fails on-chain (BridgeEndpoint).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from eth_abi import decode, encode
from eth_account import Account
from eth_utils import keccak, to_checksum_address

from app.crypto.bridge import (
    MESSAGE_ABI,
    MESSAGE_SENT_TOPIC,
    BridgeMessage,
    attest,
    lab_attester_key,
    order_attestations,
)

RECEIVE_SELECTOR = keccak(text=f"receiveMessage({MESSAGE_ABI},bytes[])")[:4]


class ChainReader(Protocol):
    """Read-only view of one RPC source for one chain."""

    chain_id: int
    name: str

    def head(self) -> int: ...

    def block_hash(self, number: int) -> str | None: ...

    def logs(self, address: str, topic0: str, from_block: int, to_block: int) -> list[dict]: ...


@dataclass(frozen=True)
class ObservedMessage:
    message: BridgeMessage
    log_id: bytes  # id from topic 1, as emitted
    block_number: int
    block_hash: str
    tx_hash: str
    log_index: int


def decode_message_sent(log: dict, src_chain_id: int) -> ObservedMessage:
    topics = log["topics"]
    if topics[0].lower() != MESSAGE_SENT_TOPIC:
        raise ValueError("not a MessageSent log")
    recipient, amount, dst_chain_id, dst_endpoint = decode(
        ["address", "uint256", "uint256", "address"], bytes.fromhex(log["data"][2:])
    )
    msg = BridgeMessage(
        src_chain_id=src_chain_id,
        src_endpoint=to_checksum_address(log["address"]),
        dst_chain_id=dst_chain_id,
        dst_endpoint=to_checksum_address(dst_endpoint),
        nonce=int(topics[2], 16),
        sender=to_checksum_address("0x" + topics[3][-40:]),
        recipient=to_checksum_address(recipient),
        amount=amount,
    )
    return ObservedMessage(
        message=msg,
        log_id=bytes.fromhex(topics[1][2:]),
        block_number=int(log["blockNumber"], 16),
        block_hash=log["blockHash"].lower(),
        tx_hash=log["transactionHash"],
        log_index=int(log["logIndex"], 16),
    )


class AttesterRefused(Exception):  # noqa: N818 - domain wording: the attester refuses
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class AttesterPolicy:
    src_chain_id: int
    src_endpoint: str
    dst_chain_id: int
    dst_endpoint: str
    confirmations: int
    max_per_message: int

    def __post_init__(self) -> None:
        if self.confirmations < 1:
            raise ValueError("confirmation depth must be at least 1 block")


@dataclass
class AuditEntry:
    message_id: str
    outcome: str  # "signed" or a refusal code
    detail: str


@dataclass
class SimulatedBridgeAttester:
    """One attester with its own PUBLIC lab key and its own view of the source chain (two RPC sources)."""

    n: int
    policy: AttesterPolicy
    primary: ChainReader
    secondary: ChainReader
    _signed: set[bytes] = field(default_factory=set)
    audit_log: list[AuditEntry] = field(default_factory=list)

    @property
    def address(self) -> str:
        return Account.from_key(lab_attester_key(self.n)).address

    def _refuse(self, obs: ObservedMessage, code: str, detail: str) -> AttesterRefused:
        self.audit_log.append(AuditEntry("0x" + obs.log_id.hex(), code, detail))
        return AttesterRefused(code, detail)

    def sign(self, obs: ObservedMessage) -> bytes:
        p, m = self.policy, obs.message
        for reader in (self.primary, self.secondary):
            if reader.chain_id != p.src_chain_id:
                raise self._refuse(obs, "RPC_MISMATCH", f"{reader.name} serves chain {reader.chain_id}")
        if (m.src_chain_id, m.src_endpoint.lower(), m.dst_chain_id, m.dst_endpoint.lower()) != (
            p.src_chain_id,
            p.src_endpoint.lower(),
            p.dst_chain_id,
            p.dst_endpoint.lower(),
        ):
            raise self._refuse(obs, "ROUTE", "message is not on the configured route")
        if m.message_id() != obs.log_id:
            raise self._refuse(obs, "ID_MISMATCH", "log id differs from the id recomputed from its fields")
        if m.amount > p.max_per_message:
            raise self._refuse(obs, "LIMIT", f"amount {m.amount} > {p.max_per_message}")
        if obs.log_id in self._signed:
            raise self._refuse(obs, "ALREADY_SIGNED", "message id was attested before")
        heads = [r.head() for r in (self.primary, self.secondary)]
        depth = min(heads) - obs.block_number + 1
        if depth < p.confirmations:
            raise self._refuse(obs, "FINALITY", f"{depth} of {p.confirmations} confirmations")
        hashes = [r.block_hash(obs.block_number) for r in (self.primary, self.secondary)]
        if hashes[0] != hashes[1]:
            raise self._refuse(obs, "RPC_MISMATCH", f"block {obs.block_number}: sources disagree")
        if (hashes[0] or "").lower() != obs.block_hash:
            raise self._refuse(
                obs, "REORGED", f"block {obs.block_number} was replaced after the event was seen"
            )
        seen = []
        for r in (self.primary, self.secondary):
            logs = r.logs(p.src_endpoint, MESSAGE_SENT_TOPIC, obs.block_number, obs.block_number)
            seen.append(
                any(
                    lg["topics"][1].lower() == "0x" + obs.log_id.hex()
                    and lg["blockHash"].lower() == obs.block_hash
                    for lg in logs
                )
            )
        if not all(seen):
            raise self._refuse(obs, "RPC_MISMATCH", f"log present on sources: {seen}")
        sig = attest(m, lab_attester_key(self.n))
        self._signed.add(obs.log_id)
        self.audit_log.append(AuditEntry("0x" + obs.log_id.hex(), "signed", f"depth {depth}"))
        return sig


@dataclass(frozen=True)
class Delivery:
    message: BridgeMessage
    attestations: list[bytes]
    attesters: list[str]
    refusals: dict[str, str]

    def calldata(self) -> bytes:
        return RECEIVE_SELECTOR + encode(
            [MESSAGE_ABI, "bytes[]"], [self.message.as_tuple(), self.attestations]
        )


@dataclass
class Relayer:
    """Untrusted courier: scans the source, collects attestations, builds receiveMessage calldata."""

    source: ChainReader
    src_endpoint: str
    attesters: Sequence[SimulatedBridgeAttester]
    threshold: int
    log: Callable[[str], None] = lambda _msg: None
    next_block: int = 0

    def scan(self) -> list[ObservedMessage]:
        head = self.source.head()
        if head < self.next_block:
            return []
        logs = self.source.logs(self.src_endpoint, MESSAGE_SENT_TOPIC, self.next_block, head)
        self.next_block = head + 1
        return [decode_message_sent(lg, self.source.chain_id) for lg in logs]

    def collect(self, obs: ObservedMessage) -> Delivery | None:
        signed: dict[str, bytes] = {}
        refusals: dict[str, str] = {}
        for a in self.attesters:
            try:
                signed[a.address] = a.sign(obs)
            except AttesterRefused as e:
                refusals[a.address] = e.code
        if len(signed) < self.threshold:
            self.log(
                f"message {obs.log_id.hex()[:12]}: {len(signed)}/{self.threshold} attestations {refusals}"
            )
            return None
        ordered = sorted(signed, key=lambda a: int(a, 16))
        return Delivery(obs.message, order_attestations(signed), ordered, refusals)


# ------------------------------------------------------------------------------------- JSON-RPC adapter


class RpcReader:
    """ChainReader over a local JSON-RPC endpoint (``app.tools.por_e2e.Rpc`` compatible)."""

    def __init__(self, rpc, name: str):
        self.rpc = rpc
        self.name = name
        self.chain_id = int(rpc.call("eth_chainId", []), 16)

    def head(self) -> int:
        return int(self.rpc.call("eth_blockNumber", []), 16)

    def block_hash(self, number: int) -> str | None:
        b = self.rpc.call("eth_getBlockByNumber", [hex(number), False])
        return b["hash"] if b else None

    def logs(self, address: str, topic0: str, from_block: int, to_block: int) -> list[dict]:
        return self.rpc.call(
            "eth_getLogs",
            [
                {
                    "address": address,
                    "topics": [topic0],
                    "fromBlock": hex(from_block),
                    "toBlock": hex(to_block),
                }
            ],
        )
