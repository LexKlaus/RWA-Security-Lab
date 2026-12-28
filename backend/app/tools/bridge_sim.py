"""In-memory source chain for the bridge attester tests and the cross-language fixture (no node needed).

``MemoryChain`` behaves like one RPC source: blocks with hashes, ``MessageSent`` logs, a head that can be
advanced, and a ``reorg`` that replaces blocks from a height (their logs disappear unless re-added). Two
instances that are fed the same blocks agree; feeding them different data simulates a lying or lagging RPC
source (TM-042).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from eth_abi import encode
from eth_utils import keccak

from app.crypto.bridge import MESSAGE_SENT_TOPIC, BridgeMessage


def _h(*parts: object) -> str:
    return "0x" + keccak(text=":".join(map(str, parts))).hex()


def message_sent_log(m: BridgeMessage, block: int, block_hash: str, log_id: bytes | None = None) -> dict:
    return {
        "address": m.src_endpoint,
        "topics": [
            MESSAGE_SENT_TOPIC,
            "0x" + (log_id or m.message_id()).hex(),
            "0x" + m.nonce.to_bytes(32, "big").hex(),
            "0x" + bytes(12).hex() + m.sender[2:].lower(),
        ],
        "data": "0x"
        + encode(
            ["address", "uint256", "uint256", "address"],
            [m.recipient, m.amount, m.dst_chain_id, m.dst_endpoint],
        ).hex(),
        "blockNumber": hex(block),
        "blockHash": block_hash,
        "transactionHash": _h("tx", block, m.nonce),
        "logIndex": "0x0",
    }


@dataclass
class MemoryChain:
    chain_id: int
    name: str = "memory"
    fork: int = 0  # changes block hashes after a reorg
    blocks: dict[int, str] = field(default_factory=dict)
    _logs: dict[int, list[dict]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.blocks[0] = _h(self.chain_id, "genesis")

    def head(self) -> int:
        return max(self.blocks)

    def mine(self, n: int = 1) -> None:
        for _ in range(n):
            b = self.head() + 1
            self.blocks[b] = _h(self.chain_id, self.fork, b)

    def emit(self, m: BridgeMessage, log_id: bytes | None = None) -> dict:
        self.mine()
        b = self.head()
        log = message_sent_log(m, b, self.blocks[b], log_id)
        self._logs.setdefault(b, []).append(log)
        return log

    def reorg(self, from_block: int) -> None:
        """Drop blocks >= from_block and mine the same number of replacement blocks without the old logs."""
        depth = self.head() - from_block + 1
        for b in [b for b in self.blocks if b >= from_block]:
            del self.blocks[b]
            self._logs.pop(b, None)
        self.fork += 1
        self.mine(depth)

    def block_hash(self, number: int) -> str | None:
        return self.blocks.get(number)

    def logs(self, address: str, topic0: str, from_block: int, to_block: int) -> list[dict]:
        out = []
        for b in range(from_block, to_block + 1):
            for lg in self._logs.get(b, []):
                if lg["address"].lower() == address.lower() and lg["topics"][0] == topic0:
                    out.append(lg)
        return out
