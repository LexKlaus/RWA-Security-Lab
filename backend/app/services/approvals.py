"""Off-chain M-of-N approval workflow (Module 04, CTL-03).

A requester (the Issuer) submits an operation together with the human-readable intent. Approvers sign it
through their simulated HSM signers (``app.services.signer``), each of which decodes and checks the calldata
itself. When the threshold is reached, the workflow hands back signatures in the order
``ApprovalQuorum.execute`` expects.

Rules enforced here mirror the on-chain contract so that a bad bundle is caught before anyone pays for a
failed transaction - the contract remains the authority:

* only registered requesters may submit, and only for themselves (``operation.requester``);
* requesters and approvers are disjoint, so no one approves their own request;
* an approver's second approval of the same request is not counted again;
* a bundle below threshold, or past its deadline, is refused.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum

from app.crypto.approval import Operation, QuorumDomain, order_signatures, recover
from app.services.signer import Intent, SigningRequest, SimulatedHsmSigner


class State(Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"  # threshold reached, not yet executed
    EXECUTED = "EXECUTED"
    CANCELLED = "CANCELLED"


class ApprovalError(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


@dataclass
class Request:
    request_id: str
    requester: str
    intent: Intent
    operation: Operation
    approvals: dict[str, bytes] = field(default_factory=dict)
    state: State = State.PENDING
    history: list[str] = field(default_factory=list)


class ApprovalWorkflow:
    def __init__(
        self,
        domain: QuorumDomain,
        approvers: set[str],
        requesters: set[str],
        threshold: int,
        clock: Callable[[], float] = time.time,
    ):
        approvers_l = {a.lower() for a in approvers}
        requesters_l = {r.lower() for r in requesters}
        if approvers_l & requesters_l:
            raise ApprovalError("ROLE_CONFLICT", "an account cannot be both requester and approver")
        if threshold < 2 or threshold > len(approvers_l):
            raise ApprovalError("INVALID_THRESHOLD", f"{threshold} of {len(approvers_l)}")
        self.domain = domain
        self.approvers = approvers_l
        self.requesters = requesters_l
        self.threshold = threshold
        self._clock = clock
        self._requests: dict[str, Request] = {}

    def submit(self, request_id: str, requester: str, intent: Intent, operation: Operation) -> Request:
        if request_id in self._requests:
            raise ApprovalError("DUPLICATE_REQUEST_ID", request_id)
        if requester.lower() not in self.requesters:
            raise ApprovalError("NOT_REQUESTER", requester)
        if operation.requester.lower() != requester.lower():
            raise ApprovalError("REQUESTER_MISMATCH", "operation names a different requester")
        req = Request(request_id, requester, intent, operation)
        req.history.append(f"submitted by {requester}: {intent.describe()}")
        self._requests[request_id] = req
        return req

    def get(self, request_id: str) -> Request:
        try:
            return self._requests[request_id]
        except KeyError:
            raise ApprovalError("UNKNOWN_REQUEST", request_id) from None

    def approve(self, request_id: str, signer: SimulatedHsmSigner) -> Request:
        req = self.get(request_id)
        who = signer.address.lower()
        if req.state not in (State.PENDING, State.APPROVED):
            raise ApprovalError("REQUEST_CLOSED", req.state.value)
        if who == req.requester.lower():
            raise ApprovalError("SELF_APPROVAL", signer.address)
        if who not in self.approvers:
            raise ApprovalError("NOT_APPROVER", signer.address)
        if signer.address in req.approvals:
            req.history.append(f"duplicate approval by {signer.address} ignored")
            return req  # counted once
        sig = signer.approve(SigningRequest(request_id, self.domain, req.operation, req.intent))
        if recover(req.operation, self.domain, sig).lower() != who:  # defence in depth
            raise ApprovalError("BAD_SIGNATURE", signer.address)
        req.approvals[signer.address] = sig
        req.history.append(f"approved by {signer.address}")
        if len(req.approvals) >= self.threshold:
            req.state = State.APPROVED
        return req

    def bundle(self, request_id: str) -> list[bytes]:
        """Signatures ready for ``ApprovalQuorum.execute``, sorted by signer address."""
        req = self.get(request_id)
        if req.state is not State.APPROVED or len(req.approvals) < self.threshold:
            raise ApprovalError("BELOW_THRESHOLD", f"{len(req.approvals)} of {self.threshold}")
        if int(self._clock()) > req.operation.deadline:
            raise ApprovalError("EXPIRED", str(req.operation.deadline))
        return order_signatures(req.approvals)

    def mark_executed(self, request_id: str, tx_hash: str) -> None:
        req = self.get(request_id)
        if req.state is not State.APPROVED:
            raise ApprovalError("NOT_APPROVED", req.state.value)
        req.state = State.EXECUTED
        req.history.append(f"executed in {tx_hash}")

    def cancel(self, request_id: str, by: str) -> None:
        req = self.get(request_id)
        if by.lower() != req.requester.lower():
            raise ApprovalError("NOT_REQUESTER", by)
        if req.state is State.EXECUTED:
            raise ApprovalError("REQUEST_CLOSED", req.state.value)
        req.state = State.CANCELLED
        req.history.append(
            f"cancelled by {by} (also call ApprovalQuorum.cancelNonce if approvals left the system)"
        )
