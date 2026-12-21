"""Module 04 - simulated HSM signer: policy (CTL-36), content verification (CTL-05), key isolation.

Test IDs SGN-PY-xx. Every refusal test starts from a request that would otherwise be signed.
"""

from __future__ import annotations

import copy
import logging
import pickle

import pytest
from app.crypto.approval import Operation, QuorumDomain, recover
from app.services.signer import (
    Intent,
    SignerRefused,
    SigningRequest,
    SimulatedHsmSigner,
    encode_call,
    lab_approver_key,
)
from conftest import ALICE, ISSUER, MALLORY, NOW, QUORUM, RESERVES, TIMELOCK, TOKEN

AMOUNT = 100 * 10**6


def mint_request(amount: int = AMOUNT, to: str = ALICE, nonce: int = 1, deadline: int = NOW + 3600, **kw):
    op = Operation(TOKEN, encode_call("RWAToken", "mint", to=to, amount=amount), ISSUER, nonce, deadline)
    intent = kw.pop("intent", Intent.of("RWAToken", "mint", to=to, amount=amount))
    return SigningRequest(
        kw.pop("request_id", f"REQ-{nonce}"), kw.pop("domain", QuorumDomain(31337, QUORUM)), op, intent
    )


def schedule_request(inner_contract: str, inner_fn: str, inner_target: str, delay: int = 2 * 86400, **inner_args):
    inner_data = encode_call(inner_contract, inner_fn, **inner_args)
    salt = "0x" + "11" * 32
    data = encode_call(
        "TimelockController",
        "schedule",
        target=inner_target,
        value=0,
        data=inner_data,
        predecessor="0x" + "00" * 32,
        salt=salt,
        delay=delay,
    )
    intent = Intent.of(
        "TimelockController",
        "schedule",
        inner=Intent.of(inner_contract, inner_fn, **inner_args),
        target=inner_target,
        value=0,
        data=inner_data,
        predecessor="0x" + "00" * 32,
        salt=salt,
        delay=delay,
    )
    return SigningRequest(
        "REQ-S", QuorumDomain(31337, QUORUM), Operation(TIMELOCK, data, ISSUER, 9, NOW + 3600), intent
    )


def test_SGN_PY_01_signs_matching_request_and_signature_recovers(fleet):
    signer = fleet.signers[0]
    req = mint_request()
    sig = signer.approve(req)
    assert recover(req.operation, req.domain, sig) == signer.address
    assert signer.audit_log[-1].decision == "SIGNED"
    assert "RWAToken.mint" in signer.audit_log[-1].summary


def test_SGN_PY_02_blind_signing_refused_when_calldata_differs_from_intent(fleet):
    """TM-014: the screen says 100 to Alice, the calldata mints 1,000,000 to Mallory."""
    shown = Intent.of("RWAToken", "mint", to=ALICE, amount=AMOUNT)
    req = mint_request(amount=1_000_000 * 10**6, to=MALLORY, intent=shown)
    with pytest.raises(SignerRefused) as e:
        fleet.signers[0].approve(req)
    assert e.value.code == "CONTENT_MISMATCH"
    assert "to: shown" in e.value.detail
    assert fleet.signers[0].audit_log[-1].decision == "REFUSED"


def test_SGN_PY_03_amount_only_tampering_refused(fleet):
    req = mint_request(amount=AMOUNT + 1, intent=Intent.of("RWAToken", "mint", to=ALICE, amount=AMOUNT))
    with pytest.raises(SignerRefused, match="CONTENT_MISMATCH: amount"):
        fleet.signers[0].approve(req)


def test_SGN_PY_04_nested_timelock_call_is_decoded_and_verified(fleet):
    """The approver sees 'schedule unpause'; the scheduled inner call is really a signer rotation."""
    ok = schedule_request("RWAToken", "unpause", TOKEN)
    fleet.signers[0].approve(ok)
    evil = schedule_request("ReserveVerification", "setCustodianSigner", RESERVES, newSigner=MALLORY)
    shown_unpause = Intent(
        evil.intent.contract, evil.intent.function, evil.intent.args, Intent.of("RWAToken", "unpause")
    )
    with pytest.raises(SignerRefused) as e:
        fleet.signers[1].approve(SigningRequest("REQ-E", evil.domain, evil.operation, shown_unpause))
    assert e.value.code == "CONTENT_MISMATCH"


def test_SGN_PY_05_non_allowlisted_target_refused(fleet):
    req = mint_request()
    op = Operation(MALLORY, req.operation.data, ISSUER, 1, NOW + 3600)
    with pytest.raises(SignerRefused, match="TARGET_NOT_ALLOWED"):
        fleet.signers[0].approve(SigningRequest("R", req.domain, op, req.intent))


def test_SGN_PY_06_non_allowlisted_function_refused(fleet):
    """grantRole on the token directly is not something the quorum may call (only via the timelock)."""
    data = encode_call("RWAToken", "grantRole", role="0x" + "00" * 32, account=MALLORY)
    intent = Intent.of("RWAToken", "grantRole", role="0x" + "00" * 32, account=MALLORY)
    req = SigningRequest("R", QuorumDomain(31337, QUORUM), Operation(TOKEN, data, ISSUER, 1, NOW + 60), intent)
    with pytest.raises(SignerRefused, match="FUNCTION_NOT_ALLOWED"):
        fleet.signers[0].approve(req)


def test_SGN_PY_07_non_schedulable_inner_call_refused(fleet):
    req = schedule_request("RWAToken", "grantRole", TOKEN, role="0x" + "00" * 32, account=MALLORY)
    with pytest.raises(SignerRefused, match="FUNCTION_NOT_ALLOWED"):
        fleet.signers[0].approve(req)


def test_SGN_PY_08_schedule_with_short_delay_refused(fleet):
    req = schedule_request("RWAToken", "unpause", TOKEN, delay=60)
    with pytest.raises(SignerRefused, match="DELAY_TOO_SHORT"):
        fleet.signers[0].approve(req)


def test_SGN_PY_09_per_operation_and_daily_limits(fleet, clock):
    signer = fleet.signers[0]
    with pytest.raises(SignerRefused, match="LIMIT_EXCEEDED"):
        signer.approve(mint_request(amount=1_000_000 * 10**6 + 1))
    signer.approve(mint_request(amount=1_000_000 * 10**6, nonce=1))
    with pytest.raises(SignerRefused, match="DAILY_LIMIT_EXCEEDED"):
        signer.approve(mint_request(amount=600_000 * 10**6, nonce=2))
    clock.t += 86400  # next UTC day
    signer.approve(mint_request(amount=600_000 * 10**6, nonce=2, deadline=clock.t + 3600))


def test_SGN_PY_10_deadline_rules(fleet):
    with pytest.raises(SignerRefused, match="DEADLINE_INVALID"):
        fleet.signers[0].approve(mint_request(deadline=NOW))
    with pytest.raises(SignerRefused, match="DEADLINE_INVALID"):
        fleet.signers[0].approve(mint_request(deadline=NOW + 7 * 86400 + 1))


def test_SGN_PY_11_wrong_chain_or_quorum_refused(fleet):
    with pytest.raises(SignerRefused, match="CHAIN_NOT_ALLOWED"):
        fleet.signers[0].approve(mint_request(domain=QuorumDomain(31338, QUORUM)))
    with pytest.raises(SignerRefused, match="WRONG_QUORUM"):
        fleet.signers[0].approve(mint_request(domain=QuorumDomain(31337, TOKEN)))
    with pytest.raises(ValueError):
        QuorumDomain(1, QUORUM)  # mainnet chain id cannot even be expressed


def test_SGN_PY_12_no_equivocation_under_one_nonce(fleet):
    signer = fleet.signers[0]
    first = signer.approve(mint_request(nonce=5))
    assert signer.approve(mint_request(nonce=5)) == first  # same content: idempotent
    with pytest.raises(SignerRefused, match="NONCE_ALREADY_SIGNED"):
        signer.approve(mint_request(nonce=5, amount=AMOUNT * 2))


def test_SGN_PY_13_no_generic_signing_api(fleet):
    """TM-017: there is no method that signs a caller-supplied hash or message."""
    public = {n for n in dir(fleet.signers[0]) if not n.startswith("_")}
    assert public == {"address", "approve", "audit_log", "label", "policy"}


def test_SGN_PY_14_key_never_exposed(fleet, caplog):
    signer = fleet.signers[0]
    key = lab_approver_key(1)
    needles = (key, key.hex(), "0x" + key.hex(), str(int.from_bytes(key, "big")))
    for slot in type(signer).__slots__:
        value = getattr(signer, slot)
        if isinstance(value, bytes | bytearray):
            assert key not in value, slot
        elif isinstance(value, str):
            assert all(n not in value for n in needles if isinstance(n, str)), slot
    assert all(n not in repr(signer) for n in needles if isinstance(n, str))
    with pytest.raises(TypeError):
        pickle.dumps(signer)
    with pytest.raises(TypeError):
        copy.deepcopy(signer)
    with pytest.raises(AttributeError):
        signer.private_key  # noqa: B018
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(SignerRefused) as e:
            signer.approve(
                mint_request(amount=AMOUNT + 1, intent=Intent.of("RWAToken", "mint", to=ALICE, amount=AMOUNT))
            )
    text = caplog.text + str(e.value) + repr(signer.audit_log)
    assert key.hex() not in text


def test_SGN_PY_15_undecodable_calldata_refused(fleet):
    bad = Operation(TOKEN, encode_call("RWAToken", "mint", to=ALICE, amount=1)[:20], ISSUER, 1, NOW + 60)
    with pytest.raises(SignerRefused, match="UNDECODABLE"):
        fleet.signers[0].approve(
            SigningRequest("R", QuorumDomain(31337, QUORUM), bad, Intent.of("RWAToken", "mint", to=ALICE, amount=1))
        )


def test_SGN_PY_16_signer_constructed_from_key_reports_only_address(policy, clock):
    s = SimulatedHsmSigner("x", lab_approver_key(2), policy, clock)
    assert s.address.startswith("0x") and len(s.address) == 42
    assert "key=<isolated>" in str(s)
