"""EIP-712 operations approved by the M-of-N quorum (Module 04, CTL-03 and CTL-04).

The type, field order and domain must match ``contracts/src/governance/ApprovalQuorum.sol``. The cross-language
test SIG-X-01..03 checks that a digest and signatures produced here are accepted on-chain.

What an approver's signature covers: the target contract, keccak256 of the exact calldata, the requester, a
per-requester nonce and a deadline; the domain adds the chain id and the quorum contract's address.
"""

from __future__ import annotations

from dataclasses import dataclass

from eth_abi import encode
from eth_account import Account
from eth_utils import keccak, to_checksum_address

DOMAIN_NAME = "RWA Lab Approval Quorum"
DOMAIN_VERSION = "1"
LAB_CHAIN_IDS = frozenset({31337, 31338})
MAX_VALIDITY = 7 * 24 * 3600  # ApprovalQuorum.MAX_VALIDITY

DOMAIN_TYPEHASH = keccak(
    text="EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)"
)
OPERATION_TYPEHASH = keccak(
    text="Operation(address target,bytes32 dataHash,address requester,uint256 nonce,uint64 deadline)"
)


@dataclass(frozen=True)
class QuorumDomain:
    chain_id: int
    verifying_contract: str

    def __post_init__(self) -> None:
        if self.chain_id not in LAB_CHAIN_IDS:
            raise ValueError(f"approvals are only produced for lab chains {sorted(LAB_CHAIN_IDS)}")

    def separator(self) -> bytes:
        return keccak(
            encode(
                ["bytes32", "bytes32", "bytes32", "uint256", "address"],
                [
                    DOMAIN_TYPEHASH,
                    keccak(text=DOMAIN_NAME),
                    keccak(text=DOMAIN_VERSION),
                    self.chain_id,
                    to_checksum_address(self.verifying_contract),
                ],
            )
        )


@dataclass(frozen=True)
class Operation:
    """One call the quorum may make: ``target.call(data)``, requested by ``requester``."""

    target: str
    data: bytes
    requester: str
    nonce: int
    deadline: int

    def data_hash(self) -> bytes:
        return keccak(self.data)

    def struct_hash(self) -> bytes:
        return keccak(
            encode(
                ["bytes32", "address", "bytes32", "address", "uint256", "uint64"],
                [
                    OPERATION_TYPEHASH,
                    to_checksum_address(self.target),
                    self.data_hash(),
                    to_checksum_address(self.requester),
                    self.nonce,
                    self.deadline,
                ],
            )
        )

    def digest(self, domain: QuorumDomain) -> bytes:
        return keccak(b"\x19\x01" + domain.separator() + self.struct_hash())


def recover(op: Operation, domain: QuorumDomain, signature: bytes) -> str:
    return Account._recover_hash(op.digest(domain), signature=signature)


def order_signatures(signed: dict[str, bytes]) -> list[bytes]:
    """Signatures sorted by signer address, ascending (ApprovalQuorum rejects any other order)."""
    return [signed[a] for a in sorted(signed, key=lambda a: int(a, 16))]
