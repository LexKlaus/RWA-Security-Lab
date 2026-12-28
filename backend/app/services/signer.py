"""Simulated HSM signer with a policy engine and transaction content verification (Module 04).

Controls: CTL-05 (what you see is what you sign), CTL-36 (key isolation and signer policy), supporting CTL-03.

Each approver of the M-of-N quorum signs through one of these. The approver is shown an ``Intent`` (for
example "RWAToken.mint to=0xA11CE... amount=100000000"); the signer receives the intent AND the raw operation,
decodes the calldata itself, and signs only if

1. the chain, quorum contract, target contract and function are on its allow-list (policy),
2. the decoded calldata is exactly the intent the approver saw, including any call nested in a timelock
   ``schedule`` (content verification: defeats blind signing, TM-014),
3. amount limits and a daily issuance limit hold, and the deadline is in the future and not too far out,
4. it has not already signed a DIFFERENT operation under the same requester nonce.

It computes the EIP-712 digest itself and never signs a caller-supplied hash or arbitrary message: there is no
``sign_hash``/``sign_message`` API to misuse as a signing oracle (TM-017).

SIMULATION, NOT AN HSM. In a real HSM the key is generated inside the device and cannot leave it; the policy
runs inside the device too. In this Python simulation the key lives in a closure: it is never stored as an
attribute, never returned, never logged, never in ``repr`` and cannot be pickled or copied - but anyone with
code execution in the same process could still dig it out. The lab keys are derived from PUBLIC labels and
have no value (AS-04).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field

from eth_abi import decode
from eth_account import Account
from eth_utils import keccak, to_checksum_address

from app.crypto.approval import MAX_VALIDITY, Operation, QuorumDomain

LAB_APPROVER_KEY_LABEL = "rwa-lab:simulated-approver-key:{n}"


def lab_approver_key(n: int) -> bytes:
    """Deterministic, PUBLIC lab key. Matches ``uint256(keccak256("rwa-lab:simulated-approver-key:<n>"))``."""
    return keccak(text=LAB_APPROVER_KEY_LABEL.format(n=n))


def lab_approver_address(n: int) -> str:
    return Account.from_key(lab_approver_key(n)).address


# ---------------------------------------------------------------------------------------------- ABI catalogue


@dataclass(frozen=True)
class FunctionSpec:
    contract: str
    name: str
    arg_types: tuple[str, ...]
    arg_names: tuple[str, ...]

    @property
    def key(self) -> str:
        return f"{self.contract}.{self.name}"

    @property
    def signature(self) -> str:
        return f"{self.name}({','.join(self.arg_types)})"

    @property
    def selector(self) -> bytes:
        return keccak(text=self.signature)[:4]


def _spec(contract: str, name: str, *args: tuple[str, str]) -> FunctionSpec:
    return FunctionSpec(contract, name, tuple(t for t, _ in args), tuple(n for _, n in args))


CATALOGUE: tuple[FunctionSpec, ...] = (
    _spec("RWAToken", "mint", ("address", "to"), ("uint256", "amount")),
    _spec("RWAToken", "unpause"),
    _spec("RWAToken", "executeRecovery", ("uint256", "id")),
    _spec("RWAToken", "grantRole", ("bytes32", "role"), ("address", "account")),
    _spec("RWAToken", "revokeRole", ("bytes32", "role"), ("address", "account")),
    _spec("ReserveVerification", "setCustodianSigner", ("address", "newSigner")),
    _spec("ReserveVerification", "setFreshnessWindow", ("uint64", "newWindow")),
    _spec(
        "TimelockController",
        "schedule",
        ("address", "target"),
        ("uint256", "value"),
        ("bytes", "data"),
        ("bytes32", "predecessor"),
        ("bytes32", "salt"),
        ("uint256", "delay"),
    ),
    _spec("TimelockController", "cancel", ("bytes32", "id")),
    _spec("ApprovalQuorum", "addApprover", ("address", "account")),
    _spec("ApprovalQuorum", "removeApprover", ("address", "account")),
    _spec("ApprovalQuorum", "setThreshold", ("uint256", "newThreshold")),
    _spec(
        "ProgrammeConfig",
        "setTerms",
        ("uint16", "couponBps"),
        ("uint64", "maturity"),
        ("bytes32", "termsHash"),
    ),
    _spec("ProgrammeConfig", "upgradeToAndCall", ("address", "newImplementation"), ("bytes", "data")),
    # Phase 4 (Modules 06-08): governed changes the signers can decode and therefore verify.
    _spec("NavOracle", "resetCircuitBreaker", ("uint256", "confirmedPrice18"), ("uint64", "asOf")),
    _spec(
        "NavOracle",
        "setConfig",
        ("uint256", "minPrice18"),
        ("uint256", "maxPrice18"),
        ("uint16", "maxDeviationBps"),
        ("uint64", "maxStaleness"),
    ),
    _spec("RedemptionQueue", "setDailyCap", ("uint256", "newCap")),
    _spec("BridgeEndpoint", "setAttester", ("address", "attester"), ("bool", "active")),
    _spec("BridgeEndpoint", "setThreshold", ("uint256", "newThreshold")),
    _spec("BridgeEndpoint", "setMaxPerMessage", ("uint256", "newMax")),
    _spec("BridgeEndpoint", "unpause"),
)
_BY_SELECTOR: dict[tuple[str, bytes], FunctionSpec] = {(s.contract, s.selector): s for s in CATALOGUE}
SPECS: dict[str, FunctionSpec] = {s.key: s for s in CATALOGUE}


def _norm(abi_type: str, value: object) -> object:
    if abi_type == "address":
        return to_checksum_address(value)  # type: ignore[arg-type]
    if abi_type.startswith("bytes"):
        if isinstance(value, str):
            return "0x" + bytes.fromhex(value.removeprefix("0x")).hex()
        return "0x" + bytes(value).hex()  # type: ignore[arg-type]
    return value


# ---------------------------------------------------------------------------------------------- intents


@dataclass(frozen=True)
class Intent:
    """What the approver sees and agrees to. ``inner`` is the call a timelock ``schedule`` would make."""

    contract: str
    function: str
    args: tuple[tuple[str, object], ...] = ()
    inner: Intent | None = None

    @classmethod
    def of(cls, contract: str, function: str, inner: Intent | None = None, **args: object) -> Intent:
        spec = SPECS[f"{contract}.{function}"]
        ordered = tuple((n, _norm(t, args[n])) for t, n in zip(spec.arg_types, spec.arg_names, strict=True))
        return cls(contract, function, ordered, inner)

    def describe(self) -> str:
        shown = " ".join(f"{k}={v}" for k, v in self.args if not (self.inner and k == "data"))
        text = f"{self.contract}.{self.function} {shown}".strip()
        return f"{text} -> [{self.inner.describe()}]" if self.inner else text


def encode_call(contract: str, function: str, **args: object) -> bytes:
    """Calldata for a catalogue function (used by requesters and tests)."""
    from eth_abi import encode

    spec = SPECS[f"{contract}.{function}"]
    values = []
    for t, n in zip(spec.arg_types, spec.arg_names, strict=True):
        v = args[n]
        if t.startswith("bytes") and isinstance(v, str):
            v = bytes.fromhex(v.removeprefix("0x"))
        values.append(v)
    return spec.selector + encode(list(spec.arg_types), values)


# ---------------------------------------------------------------------------------------------- policy


class SignerRefused(Exception):  # noqa: N818 - domain wording: the signer refuses
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class SignerPolicy:
    chain_ids: frozenset[int]
    quorum: str
    contracts: dict[str, str]  # address -> contract name
    allowed: frozenset[str]  # functions the quorum may call directly, e.g. "RWAToken.mint"
    schedulable: frozenset[str]  # functions that may be scheduled on the timelock
    max_mint_per_operation: int
    max_mint_per_day: int
    min_timelock_delay: int
    max_validity: int = MAX_VALIDITY

    def contract_at(self, address: str) -> str | None:
        wanted = address.lower()
        for a, name in self.contracts.items():
            if a.lower() == wanted:
                return name
        return None


@dataclass(frozen=True)
class SigningRequest:
    request_id: str
    domain: QuorumDomain
    operation: Operation
    intent: Intent


@dataclass(frozen=True)
class AuditEntry:
    at: int
    request_id: str
    decision: str  # SIGNED | REFUSED
    code: str
    digest: str
    summary: str


def _decode(
    policy: SignerPolicy, target: str, data: bytes, permitted: frozenset[str], depth: int = 0
) -> Intent:
    contract = policy.contract_at(target)
    if contract is None:
        raise SignerRefused("TARGET_NOT_ALLOWED", f"{target} is not a known lab contract")
    if len(data) < 4:
        raise SignerRefused("UNDECODABLE", "calldata shorter than a selector")
    spec = _BY_SELECTOR.get((contract, data[:4]))
    if spec is None or spec.key not in permitted:
        raise SignerRefused("FUNCTION_NOT_ALLOWED", f"selector 0x{data[:4].hex()} on {contract}")
    try:
        values = decode(list(spec.arg_types), data[4:], strict=True)
    except Exception as exc:  # noqa: BLE001 - any decoding failure is a refusal
        raise SignerRefused("UNDECODABLE", type(exc).__name__) from None
    args = tuple((n, _norm(t, v)) for t, n, v in zip(spec.arg_types, spec.arg_names, values, strict=True))
    inner = None
    if spec.key == "TimelockController.schedule":
        if depth > 0:
            raise SignerRefused("FUNCTION_NOT_ALLOWED", "nested schedule")
        named = dict(args)
        if named["value"] != 0:
            raise SignerRefused("VALUE_NOT_ZERO", "scheduled calls carry no ether")
        if named["delay"] < policy.min_timelock_delay:
            raise SignerRefused("DELAY_TOO_SHORT", f"{named['delay']} < {policy.min_timelock_delay}")
        inner_data = bytes.fromhex(str(named["data"]).removeprefix("0x"))
        inner = _decode(policy, str(named["target"]), inner_data, policy.schedulable, depth + 1)
    return Intent(contract, spec.name, args, inner)


def _diff(seen: Intent, decoded: Intent) -> str:
    if (seen.contract, seen.function) != (decoded.contract, decoded.function):
        return (
            f"function: shown {seen.contract}.{seen.function}, calldata {decoded.contract}.{decoded.function}"
        )
    for (k, shown), (_, actual) in zip(seen.args, decoded.args, strict=False):
        if shown != actual and not (decoded.inner and k == "data"):
            return f"{k}: shown {shown!r}, calldata {actual!r}"
    if (seen.inner is None) != (decoded.inner is None):
        return "nested call shown/hidden mismatch"
    if seen.inner and decoded.inner:
        return "nested " + _diff(seen.inner, decoded.inner)
    return "argument list differs"


# ---------------------------------------------------------------------------------------------- the signer


def _make_signing_function(private_key: bytes) -> Callable[[bytes], bytes]:
    """The key exists only inside this closure; the returned function signs a digest from the signer."""
    account = Account.from_key(private_key)

    def sign_digest(digest: bytes) -> bytes:
        return bytes(account.unsafe_sign_hash(digest).signature)

    return sign_digest


class SimulatedHsmSigner:
    """One approver's signing device. See the module docstring for what is and is not simulated."""

    __slots__ = ("label", "address", "policy", "_sign", "_clock", "_audit", "_issued", "_signed")

    def __init__(
        self, label: str, private_key: bytes, policy: SignerPolicy, clock: Callable[[], float] = time.time
    ):
        self.label = label
        self.address = Account.from_key(private_key).address
        self.policy = policy
        self._sign = _make_signing_function(private_key)
        self._clock = clock
        self._audit: list[AuditEntry] = []
        self._issued: dict[int, int] = {}  # UTC day -> amount approved for minting
        self._signed: dict[tuple[str, int], str] = {}  # (requester, nonce) -> digest hex

    # -- key isolation: no way to get the key out through the object's API ---
    def __repr__(self) -> str:
        return f"SimulatedHsmSigner(label={self.label!r}, address={self.address}, key=<isolated>)"

    __str__ = __repr__

    def __reduce__(self):  # pickle / copy
        raise TypeError("signer keys cannot be serialised or copied")

    def __copy__(self):
        raise TypeError("signer keys cannot be serialised or copied")

    def __deepcopy__(self, memo):
        raise TypeError("signer keys cannot be serialised or copied")

    @property
    def audit_log(self) -> tuple[AuditEntry, ...]:
        return tuple(self._audit)

    # -- the only signing entry point ---
    def approve(self, req: SigningRequest) -> bytes:
        now = int(self._clock())
        op = req.operation
        digest = "0x" + op.digest(req.domain).hex()  # QuorumDomain itself refuses non-lab chain ids
        try:
            self._check_domain(req.domain)
            decoded = _decode(self.policy, op.target, op.data, self.policy.allowed)
            if decoded != req.intent:
                raise SignerRefused("CONTENT_MISMATCH", _diff(req.intent, decoded))
            if not now < op.deadline <= now + self.policy.max_validity:
                raise SignerRefused("DEADLINE_INVALID", f"deadline {op.deadline}, now {now}")
            previous = self._signed.get((op.requester.lower(), op.nonce))
            if previous is not None and previous != digest:
                raise SignerRefused("NONCE_ALREADY_SIGNED", f"nonce {op.nonce} was signed for other content")
            minted = self._mint_amount(decoded)
            day = now // 86400
            if minted > self.policy.max_mint_per_operation:
                raise SignerRefused("LIMIT_EXCEEDED", f"{minted} > {self.policy.max_mint_per_operation}")
            if previous is None and self._issued.get(day, 0) + minted > self.policy.max_mint_per_day:
                raise SignerRefused(
                    "DAILY_LIMIT_EXCEEDED", f"daily issuance limit {self.policy.max_mint_per_day}"
                )
        except SignerRefused as refused:
            self._audit.append(
                AuditEntry(now, req.request_id, "REFUSED", refused.code, digest, refused.detail)
            )
            raise
        signature = self._sign(op.digest(req.domain))
        if previous is None:
            self._issued[day] = self._issued.get(day, 0) + minted
            self._signed[(op.requester.lower(), op.nonce)] = digest
        self._audit.append(AuditEntry(now, req.request_id, "SIGNED", "OK", digest, decoded.describe()))
        return signature

    def _check_domain(self, domain: QuorumDomain) -> None:
        if domain.chain_id not in self.policy.chain_ids:
            raise SignerRefused("CHAIN_NOT_ALLOWED", str(domain.chain_id))
        if domain.verifying_contract.lower() != self.policy.quorum.lower():
            raise SignerRefused("WRONG_QUORUM", domain.verifying_contract)

    @staticmethod
    def _mint_amount(intent: Intent) -> int:
        if (intent.contract, intent.function) == ("RWAToken", "mint"):
            return int(dict(intent.args)["amount"])
        return 0


@dataclass
class SignerFleet:
    """Convenience holder for the lab's three simulated approver devices."""

    signers: list[SimulatedHsmSigner] = field(default_factory=list)

    @classmethod
    def lab(cls, policy: SignerPolicy, clock: Callable[[], float] = time.time) -> SignerFleet:
        return cls(
            [SimulatedHsmSigner(f"approver-{n}", lab_approver_key(n), policy, clock) for n in (1, 2, 3)]
        )
