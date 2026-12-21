"""Module 04 - off-chain M-of-N approval workflow (CTL-03). Test IDs APR-PY-xx."""

from __future__ import annotations

import pytest
from conftest import ALICE, ISSUER, MALLORY, NOW, TOKEN

from app.crypto.approval import Operation, recover
from app.services.approvals import ApprovalError, ApprovalWorkflow, State
from app.services.signer import Intent, SignerRefused, SimulatedHsmSigner, encode_call


def mint_op(nonce: int = 1, amount: int = 100 * 10**6, deadline: int = NOW + 3600) -> Operation:
    return Operation(TOKEN, encode_call("RWAToken", "mint", to=ALICE, amount=amount), ISSUER, nonce, deadline)


INTENT = Intent.of("RWAToken", "mint", to=ALICE, amount=100 * 10**6)


@pytest.fixture
def wf(domain, approver_addresses, clock):
    return ApprovalWorkflow(domain, set(approver_addresses), {ISSUER}, threshold=2, clock=clock)


def test_APR_PY_01_two_of_three_produces_sorted_bundle(wf, fleet, domain):
    wf.submit("R1", ISSUER, INTENT, mint_op())
    wf.approve("R1", fleet.signers[2])
    assert wf.get("R1").state is State.PENDING
    wf.approve("R1", fleet.signers[0])
    assert wf.get("R1").state is State.APPROVED
    bundle = wf.bundle("R1")
    signers = [recover(mint_op(), domain, s) for s in bundle]
    assert signers == sorted(signers, key=lambda a: int(a, 16))
    assert set(signers) == {fleet.signers[0].address, fleet.signers[2].address}


def test_APR_PY_02_below_threshold_refused(wf, fleet):
    wf.submit("R1", ISSUER, INTENT, mint_op())
    wf.approve("R1", fleet.signers[0])
    with pytest.raises(ApprovalError, match="BELOW_THRESHOLD"):
        wf.bundle("R1")


def test_APR_PY_03_duplicate_approval_counted_once(wf, fleet):
    wf.submit("R1", ISSUER, INTENT, mint_op())
    wf.approve("R1", fleet.signers[0])
    wf.approve("R1", fleet.signers[0])
    assert len(wf.get("R1").approvals) == 1
    with pytest.raises(ApprovalError, match="BELOW_THRESHOLD"):
        wf.bundle("R1")


def test_APR_PY_04_requester_cannot_self_approve(domain, approver_addresses, fleet, policy, clock):
    from app.services.signer import lab_approver_key

    with pytest.raises(ApprovalError, match="ROLE_CONFLICT"):
        ApprovalWorkflow(domain, set(approver_addresses), {approver_addresses[0]}, 2, clock)
    # A requester holding a signing device is refused at approval time too.
    requester_device = SimulatedHsmSigner("issuer-device", lab_approver_key(99), policy, clock)
    wf = ApprovalWorkflow(domain, set(approver_addresses), {requester_device.address}, 2, clock)
    op = Operation(TOKEN, mint_op().data, requester_device.address, 1, NOW + 3600)
    wf.submit("R1", requester_device.address, INTENT, op)
    with pytest.raises(ApprovalError, match="SELF_APPROVAL"):
        wf.approve("R1", requester_device)


def test_APR_PY_05_outsider_cannot_approve(wf, policy, clock):
    from app.services.signer import lab_approver_key

    outsider = SimulatedHsmSigner("outsider", lab_approver_key(42), policy, clock)
    wf.submit("R1", ISSUER, INTENT, mint_op())
    with pytest.raises(ApprovalError, match="NOT_APPROVER"):
        wf.approve("R1", outsider)


def test_APR_PY_06_only_registered_requester_submits_for_itself(wf):
    with pytest.raises(ApprovalError, match="NOT_REQUESTER"):
        wf.submit("R1", MALLORY, INTENT, mint_op())
    with pytest.raises(ApprovalError, match="REQUESTER_MISMATCH"):
        wf.submit("R2", ISSUER, INTENT, Operation(TOKEN, mint_op().data, MALLORY, 1, NOW + 3600))


def test_APR_PY_07_expired_bundle_refused(wf, fleet, clock):
    wf.submit("R1", ISSUER, INTENT, mint_op(deadline=NOW + 60))
    wf.approve("R1", fleet.signers[0])
    wf.approve("R1", fleet.signers[1])
    clock.t = NOW + 61
    with pytest.raises(ApprovalError, match="EXPIRED"):
        wf.bundle("R1")


def test_APR_PY_08_tampered_request_gets_no_signatures(wf, fleet):
    """A compromised requester backend shows one thing and submits another: every device refuses."""
    evil = Operation(TOKEN, encode_call("RWAToken", "mint", to=MALLORY, amount=10**15), ISSUER, 1, NOW + 3600)
    wf.submit("R1", ISSUER, INTENT, evil)
    for s in fleet.signers:
        with pytest.raises(SignerRefused, match="CONTENT_MISMATCH"):
            wf.approve("R1", s)
    assert wf.get("R1").approvals == {}


def test_APR_PY_09_closed_requests(wf, fleet):
    wf.submit("R1", ISSUER, INTENT, mint_op())
    wf.approve("R1", fleet.signers[0])
    wf.approve("R1", fleet.signers[1])
    wf.mark_executed("R1", "0xabc")
    with pytest.raises(ApprovalError, match="REQUEST_CLOSED"):
        wf.approve("R1", fleet.signers[2])
    wf.submit("R2", ISSUER, INTENT, mint_op(nonce=2))
    with pytest.raises(ApprovalError, match="NOT_REQUESTER"):
        wf.cancel("R2", MALLORY)
    wf.cancel("R2", ISSUER)
    assert wf.get("R2").state is State.CANCELLED
    assert any("cancelNonce" in h for h in wf.get("R2").history)
