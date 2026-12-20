"""Merkle tree for custodian holdings, compatible with OpenZeppelin ``MerkleProof`` (Module 02, CTL-12).

Encoding (must match ``ReserveVerification.leafHash`` in Solidity):

    leaf = keccak256(keccak256(abi.encode(bytes32 positionId, bytes32 assetId, bytes32 accountId,
                                          uint256 quantity, uint256 marketValue)))

Leaves are hashed twice, as in OpenZeppelin's StandardMerkleTree, so an inner node (64 bytes before hashing)
can never be presented as a leaf (second-preimage attack). Inner nodes hash the two children in sorted
order, which is what ``MerkleProof.verify`` expects, so a proof needs no left/right flags.

Duplicate leaves are refused: two identical records would give the same leaf, and a tree that silently held
one copy would let a double-counted position (TM-005) pass unnoticed.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from eth_abi import encode
from eth_utils import keccak

HOLDING_ABI_TYPES = ("bytes32", "bytes32", "bytes32", "uint256", "uint256")


def code_id(code: str) -> bytes:
    """32-byte id of a fictional code such as ``SIM-GB-2031`` (keccak256 of its UTF-8 bytes)."""
    if not code:
        raise ValueError("code must not be empty")
    return keccak(text=code)


@dataclass(frozen=True)
class Holding:
    """One custodian position as committed to in the tree. Codes are fictional lab identifiers."""

    position_code: str
    asset_code: str
    account_code: str
    quantity: int
    market_value: int

    def abi_values(self) -> tuple[bytes, bytes, bytes, int, int]:
        if self.quantity < 0 or self.market_value < 0:
            raise ValueError("quantity and market value must be non-negative")
        return (
            code_id(self.position_code),
            code_id(self.asset_code),
            code_id(self.account_code),
            self.quantity,
            self.market_value,
        )

    def leaf(self) -> bytes:
        return keccak(keccak(encode(list(HOLDING_ABI_TYPES), list(self.abi_values()))))


def hash_pair(a: bytes, b: bytes) -> bytes:
    return keccak(a + b) if a < b else keccak(b + a)


class DuplicateLeafError(ValueError):
    """Two records produce the same leaf (an exact duplicate)."""


class MerkleTree:
    """Layered tree over sorted leaf hashes. An odd node at the end of a layer is carried up unchanged."""

    def __init__(self, leaves: Sequence[bytes]):
        if not leaves:
            raise ValueError("a Merkle tree needs at least one leaf")
        if any(len(x) != 32 for x in leaves):
            raise ValueError("leaves must be 32-byte hashes")
        ordered = sorted(leaves)
        for prev, cur in zip(ordered, ordered[1:], strict=False):
            if prev == cur:
                raise DuplicateLeafError("0x" + cur.hex())
        self.layers: list[list[bytes]] = [ordered]
        while len(self.layers[-1]) > 1:
            layer = self.layers[-1]
            nxt = [hash_pair(layer[i], layer[i + 1]) for i in range(0, len(layer) - 1, 2)]
            if len(layer) % 2:
                nxt.append(layer[-1])
            self.layers.append(nxt)

    @classmethod
    def from_holdings(cls, holdings: Sequence[Holding]) -> MerkleTree:
        return cls([h.leaf() for h in holdings])

    @property
    def root(self) -> bytes:
        return self.layers[-1][0]

    def proof(self, leaf: bytes) -> list[bytes]:
        try:
            index = self.layers[0].index(leaf)
        except ValueError:
            raise KeyError("leaf not in tree") from None
        proof: list[bytes] = []
        for layer in self.layers[:-1]:
            sibling = index ^ 1
            if sibling < len(layer):
                proof.append(layer[sibling])
            index //= 2
        return proof


def verify(proof: Sequence[bytes], root: bytes, leaf: bytes) -> bool:
    """Same algorithm as OpenZeppelin ``MerkleProof.verify``."""
    computed = leaf
    for node in proof:
        computed = hash_pair(computed, node)
    return computed == root
