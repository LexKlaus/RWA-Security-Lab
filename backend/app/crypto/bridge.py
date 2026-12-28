"""EIP-712 bridge messages attested by the simulated bridge attesters (Module 08, CTL-19).

The type, field order and domain must match ``contracts/src/bridge/BridgeEndpoint.sol``. The cross-language
test BRG-X-01..02 checks that a message id, digest and attestations produced here are accepted on-chain.

What an attester's signature covers: both chain ids, both endpoint addresses, the per-endpoint nonce, sender,
recipient and amount. The domain adds the DESTINATION chain id and endpoint, so an attestation for one
endpoint cannot be replayed on another. The message id (the EIP-712 struct hash) is identical on both chains,
which is what lets the off-chain reconciliation match a ``MessageSent`` on one chain with a
``MessageProcessed`` on the other.

The attester keys are PUBLIC lab keys derived from labels. They protect nothing and must never hold real
value.
"""

from __future__ import annotations

from dataclasses import dataclass

from eth_abi import encode
from eth_account import Account
from eth_utils import keccak, to_checksum_address

DOMAIN_NAME = "RWA Lab Bridge Endpoint"
DOMAIN_VERSION = "1"
LAB_CHAIN_IDS = frozenset({31337, 31338})
LAB_ATTESTER_KEY_LABEL = "rwa-lab:simulated-bridge-attester-key:{n}"

DOMAIN_TYPEHASH = keccak(
    text="EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)"
)
MESSAGE_TYPEHASH = keccak(
    text="BridgeMessage(uint256 srcChainId,address srcEndpoint,uint256 dstChainId,address dstEndpoint,"
    "uint64 nonce,address sender,address recipient,uint256 amount)"
)
MESSAGE_SENT_TOPIC = (
    "0x" + keccak(text="MessageSent(bytes32,uint64,address,address,uint256,uint256,address)").hex()
)
MESSAGE_PROCESSED_TOPIC = (
    "0x" + keccak(text="MessageProcessed(bytes32,uint64,address,uint256,address[])").hex()
)


def lab_attester_key(n: int) -> bytes:
    """Deterministic, PUBLIC lab key: ``uint256(keccak256("rwa-lab:simulated-bridge-attester-key:<n>"))``."""
    return keccak(text=LAB_ATTESTER_KEY_LABEL.format(n=n))


def lab_attester_address(n: int) -> str:
    return Account.from_key(lab_attester_key(n)).address


@dataclass(frozen=True)
class BridgeDomain:
    """EIP-712 domain of the DESTINATION endpoint."""

    chain_id: int
    endpoint: str

    def __post_init__(self) -> None:
        if self.chain_id not in LAB_CHAIN_IDS:
            raise ValueError(f"bridge attestations are only produced for lab chains {sorted(LAB_CHAIN_IDS)}")

    def separator(self) -> bytes:
        return keccak(
            encode(
                ["bytes32", "bytes32", "bytes32", "uint256", "address"],
                [
                    DOMAIN_TYPEHASH,
                    keccak(text=DOMAIN_NAME),
                    keccak(text=DOMAIN_VERSION),
                    self.chain_id,
                    to_checksum_address(self.endpoint),
                ],
            )
        )


@dataclass(frozen=True)
class BridgeMessage:
    src_chain_id: int
    src_endpoint: str
    dst_chain_id: int
    dst_endpoint: str
    nonce: int
    sender: str
    recipient: str
    amount: int

    def __post_init__(self) -> None:
        if self.src_chain_id not in LAB_CHAIN_IDS or self.dst_chain_id not in LAB_CHAIN_IDS:
            raise ValueError("bridge messages are only valid between the lab chains")
        if self.src_chain_id == self.dst_chain_id:
            raise ValueError("source and destination chain must differ")
        if not 0 < self.nonce < 2**64:
            raise ValueError("nonce must fit uint64 and start at 1")
        if self.amount <= 0:
            raise ValueError("amount must be positive")

    def message_id(self) -> bytes:
        """EIP-712 struct hash; the same value on both chains (``BridgeEndpoint.messageId``)."""
        return keccak(
            encode(
                [
                    "bytes32",
                    "uint256",
                    "address",
                    "uint256",
                    "address",
                    "uint64",
                    "address",
                    "address",
                    "uint256",
                ],
                [
                    MESSAGE_TYPEHASH,
                    self.src_chain_id,
                    to_checksum_address(self.src_endpoint),
                    self.dst_chain_id,
                    to_checksum_address(self.dst_endpoint),
                    self.nonce,
                    to_checksum_address(self.sender),
                    to_checksum_address(self.recipient),
                    self.amount,
                ],
            )
        )

    def destination_domain(self) -> BridgeDomain:
        return BridgeDomain(self.dst_chain_id, self.dst_endpoint)

    def digest(self) -> bytes:
        return keccak(b"\x19\x01" + self.destination_domain().separator() + self.message_id())

    def as_tuple(self) -> tuple:
        """ABI tuple for the ``Message`` argument of ``receiveMessage``."""
        return (
            self.src_chain_id,
            to_checksum_address(self.src_endpoint),
            self.dst_chain_id,
            to_checksum_address(self.dst_endpoint),
            self.nonce,
            to_checksum_address(self.sender),
            to_checksum_address(self.recipient),
            self.amount,
        )


MESSAGE_ABI = "(uint256,address,uint256,address,uint64,address,address,uint256)"


def attest(message: BridgeMessage, private_key: bytes) -> bytes:
    """65-byte r||s||v signature over the destination-domain digest."""
    signed = Account._sign_hash(message.digest(), private_key)
    return signed.r.to_bytes(32, "big") + signed.s.to_bytes(32, "big") + bytes([signed.v])


def recover(message: BridgeMessage, signature: bytes) -> str:
    return Account._recover_hash(message.digest(), signature=signature)


def order_attestations(signed: dict[str, bytes]) -> list[bytes]:
    """Attestations sorted by attester address, ascending (BridgeEndpoint rejects any other order)."""
    return [signed[a] for a in sorted(signed, key=lambda a: int(a, 16))]
