"""Signed, timestamped reserve attestations (Module 02, CTL-12).

The custodian signs an EIP-712 typed message. The type, field order and domain must match
``contracts/src/reserves/ReserveVerification.sol``; a cross-language test (POR-X-01..04) checks that the
digest and signature produced here are accepted on-chain.

``check_attestation`` repeats the on-chain acceptance rules off-chain, so the reconciliation service can
refuse an attestation before anyone relays it, and so the rules are documented in one readable place.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from eth_abi import encode
from eth_account import Account
from eth_utils import keccak, to_checksum_address

DOMAIN_NAME = "RWA Lab Reserve Verification"
DOMAIN_VERSION = "1"
LAB_CHAIN_IDS = frozenset({31337, 31338})

DOMAIN_TYPEHASH = keccak(
    text="EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)"
)
ATTESTATION_TYPEHASH = keccak(
    text="ReserveAttestation(bytes32 custodianId,uint64 sequence,uint64 asOf,uint32 recordCount,"
    "bytes32 merkleRoot,uint256 eligibleReserveValue)"
)


@dataclass(frozen=True)
class Domain:
    chain_id: int
    verifying_contract: str

    def __post_init__(self) -> None:
        if self.chain_id not in LAB_CHAIN_IDS:
            raise ValueError(f"attestations are only produced for lab chains {sorted(LAB_CHAIN_IDS)}")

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
class Attestation:
    custodian_id: bytes
    sequence: int
    as_of: int
    record_count: int
    merkle_root: bytes
    eligible_reserve_value: int

    def struct_hash(self) -> bytes:
        return keccak(
            encode(
                ["bytes32", "bytes32", "uint64", "uint64", "uint32", "bytes32", "uint256"],
                [
                    ATTESTATION_TYPEHASH,
                    self.custodian_id,
                    self.sequence,
                    self.as_of,
                    self.record_count,
                    self.merkle_root,
                    self.eligible_reserve_value,
                ],
            )
        )

    def digest(self, domain: Domain) -> bytes:
        return keccak(b"\x19\x01" + domain.separator() + self.struct_hash())

    def to_json(self) -> dict[str, object]:
        d = asdict(self)
        d["custodian_id"] = "0x" + self.custodian_id.hex()
        d["merkle_root"] = "0x" + self.merkle_root.hex()
        return d


def sign(att: Attestation, domain: Domain, private_key: bytes) -> bytes:
    """65-byte r||s||v signature (v = 27/28), low-s, as OpenZeppelin ECDSA expects."""
    signed = Account.unsafe_sign_hash(att.digest(domain), private_key)
    return bytes(signed.signature)


def recover(att: Attestation, domain: Domain, signature: bytes) -> str:
    return Account._recover_hash(att.digest(domain), signature=signature)


@dataclass(frozen=True)
class Acceptance:
    accepted: bool
    problems: tuple[str, ...]


def check_attestation(
    att: Attestation,
    signature: bytes,
    domain: Domain,
    *,
    expected_signer: str,
    now: int,
    freshness_window: int,
    last_sequence: int = 0,
    last_as_of: int = 0,
) -> Acceptance:
    """Off-chain mirror of ``ReserveVerification.submitAttestation``; returns every problem found."""
    problems: list[str] = []
    try:
        signer = recover(att, domain, signature)
    except Exception:  # noqa: BLE001 - any malformed signature is simply "bad signature"
        signer = ""
    if signer.lower() != expected_signer.lower():
        problems.append("BAD_SIGNATURE")
    if att.sequence != last_sequence + 1:
        problems.append("UNEXPECTED_SEQUENCE")
    if att.as_of <= last_as_of:
        problems.append("NOT_NEWER")
    if att.as_of > now:
        problems.append("FUTURE_DATED")
    elif now - att.as_of > freshness_window:
        problems.append("STALE")
    if att.record_count == 0 or att.merkle_root == bytes(32):
        problems.append("EMPTY")
    return Acceptance(accepted=not problems, problems=tuple(problems))
