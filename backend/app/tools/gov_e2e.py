"""Phase 3 end-to-end run against the LOCAL Anvil node (tests E2E-P3-01..10).

Started by ``infrastructure/scripts/phase3-e2e.sh`` after ``DeployGoverned.s.sol`` has deployed the governed
system. Transactions are sent from Anvil's unlocked development accounts (``eth_sendTransaction``); approvals
are signed by the simulated HSM signers with the PUBLIC lab approver keys; the reserve attestation by the
public lab custodian key.

Account mapping (Anvil ``eth_accounts``): 0 deployer, 1 issuer, 2 issuer2, 3 burner, 4 pauser, 5 compliance
officer, 6 registrar, 7 KYC provider, 8 and 9 fictional investors.

Every check prints PASS or FAIL with what was observed; the exit code is the number of failures. The run ends
with the security-event trail (AC-09): who asked, who approved, what changed, in which transaction.
"""

from __future__ import annotations

import argparse
import os
import sys

from eth_abi import decode
from eth_utils import keccak, to_checksum_address

from app.config import Settings
from app.crypto.approval import Operation, QuorumDomain
from app.crypto.attestation import Domain
from app.services.approvals import ApprovalWorkflow
from app.services.custodian import attest, lab_custodian_address, statement_from_book
from app.services.role_audit import audit, load_matrix, role_id
from app.services.signer import (
    Intent,
    SignerFleet,
    SignerPolicy,
    SignerRefused,
    encode_call,
    lab_approver_address,
)
from app.tools.por_e2e import Chain, Rpc, call, selector

MIN_DELAY = 2 * 86400
EVENTS = {
    "OperationExecuted(bytes32,address,address,uint256,bytes4,address[])": "quorum: operation executed",
    "Issued(address,uint256,address)": "token: issued",
    "Paused(address)": "token: paused",
    "Unpaused(address)": "token: unpaused",
    "CallScheduled(bytes32,uint256,address,uint256,bytes,bytes32,uint256)": "timelock: call scheduled",
    "CallExecuted(bytes32,uint256,address,uint256,bytes)": "timelock: call executed",
    "AttestationAccepted(uint64,bytes32,uint256,uint64,uint32,address)": "reserves: attestation accepted",
    "IdentityRegistered(address,bytes32,uint16)": "identity: registered",
    "RoleGranted(bytes32,address,address)": "access control: role granted",
    "RoleRevoked(bytes32,address,address)": "access control: role revoked",
}
TOPICS = {"0x" + keccak(text=sig).hex(): label for sig, label in EVENTS.items()}


def err(sig: str) -> str:
    return selector(sig).hex()


def main() -> int:  # noqa: PLR0915 - a linear, readable test script
    env = os.environ.get
    ap = argparse.ArgumentParser()
    for name in (
        "QUORUM",
        "TIMELOCK",
        "ASSET_REGISTRY",
        "RESERVE_VERIFICATION",
        "IDENTITY_REGISTRY",
        "COMPLIANCE",
        "RWA_CONTRACT",
        "PROGRAMME_CONFIG",
        "DEPLOYER",
    ):
        ap.add_argument(f"--{name.lower().replace('_', '-')}", default=env(f"LAB_{name}"))
    a = ap.parse_args()
    settings = Settings()  # CTL-33: refuses a non-local RPC URL or non-lab chain id
    rpc = Rpc(settings.rpc_url)
    chain_id = int(rpc.call("eth_chainId", []), 16)
    if chain_id != settings.expected_chain_id:
        raise SystemExit(f"unexpected chain id {chain_id}")
    c = Chain(rpc)
    accts = [to_checksum_address(x) for x in rpc.call("eth_accounts", [])]
    deployer, issuer, issuer2, burner, pauser, officer, registrar, kyc, alice, bob = accts[:10]
    quorum, timelock, registry, rv, ids, compliance, token, config = (
        to_checksum_address(x)
        for x in (
            a.quorum,
            a.timelock,
            a.asset_registry,
            a.reserve_verification,
            a.identity_registry,
            a.compliance,
            a.rwa_contract,
            a.programme_config,
        )
    )
    start_block = int(rpc.call("eth_blockNumber", []), 16)
    results: list[tuple[str, bool, str]] = []

    def check(tid: str, ok: bool, detail: str) -> None:
        results.append((tid, ok, detail))
        print(f"{'PASS' if ok else 'FAIL'}  {tid}  {detail}")

    # 1. Role audit: the live deployment holds exactly the roles in role-matrix.yaml (CTL-01, CTL-02).
    matrix = load_matrix()
    accounts = {
        "timelock": timelock,
        "quorum": quorum,
        "approvers": [lab_approver_address(n) for n in (1, 2, 3)],
        "issuer": issuer,
        "issuer2": issuer2,
        "burner": burner,
        "pauser": pauser,
        "compliance_officer": officer,
        "registrar": registrar,
        "kyc_provider": kyc,
        "custodian_signer": lab_custodian_address(),
        "deployer": deployer,
        "RWAToken": token,
        "Compliance": compliance,
        "IdentityRegistry": ids,
        "AssetRegistry": registry,
        "ReserveVerification": rv,
        "ProgrammeConfig": config,
        "TimelockController": timelock,
    }

    def has_role(contract: str, role: str, who: str) -> bool:
        data = call("hasRole(bytes32,address)", ["bytes32", "address"], [role_id(role), who])
        return c.view(str(accounts[contract]), data, ["bool"])[0]

    findings = audit(matrix, accounts, has_role, extra_candidates=accts)
    for f in findings:
        print(f"      finding: {f}")
    check(
        "E2E-P3-01",
        findings == [],
        f"role audit vs role-matrix.yaml: {len(findings)} finding(s); deployer holds no role",
    )

    # 2. Reserves and investors (operational roles act directly, no governance needed).
    pkg = attest(statement_from_book(c.timestamp() - 60), Domain(chain_id, rv), sequence=1)
    at = pkg.attestation
    c.send(
        issuer2,
        rv,
        call(
            "submitAttestation((uint64,uint64,uint32,bytes32,uint256),bytes)",
            ["(uint64,uint64,uint32,bytes32,uint256)", "bytes"],
            [
                (at.sequence, at.as_of, at.record_count, at.merkle_root, at.eligible_reserve_value),
                pkg.signature,
            ],
        ),
    )
    for n, w in enumerate((alice, bob)):
        ref = keccak(text=f"e2e-p3:identity:{n}")
        c.send(
            registrar,
            ids,
            call("registerIdentity(address,bytes32,uint16)", ["address", "bytes32", "uint16"], [w, ref, 901]),
        )
        for topic in (1, 2):
            c.send(
                kyc,
                ids,
                call(
                    "issueClaim(bytes32,uint8,bytes32,uint64)",
                    ["bytes32", "uint8", "bytes32", "uint64"],
                    [ref, topic, keccak(ref + bytes([topic])), c.timestamp() + 180 * 86400],
                ),
            )
    verified = [c.view(ids, call("isVerified(address)", ["address"], [w]), ["bool"])[0] for w in (alice, bob)]
    check(
        "E2E-P3-02",
        all(verified),
        f"reserves attested ({at.eligible_reserve_value} units); 2 investors verified",
    )

    # Off-chain approval service: three simulated HSM signers with the production-style policy.
    domain = QuorumDomain(chain_id, quorum)
    policy = SignerPolicy(
        chain_ids=frozenset({chain_id}),
        quorum=quorum,
        contracts={token: "RWAToken", timelock: "TimelockController", rv: "ReserveVerification"},
        allowed=frozenset({"RWAToken.mint", "TimelockController.schedule", "TimelockController.cancel"}),
        schedulable=frozenset(
            {
                "RWAToken.unpause",
                "RWAToken.executeRecovery",
                "ReserveVerification.setCustodianSigner",
                "ReserveVerification.setFreshnessWindow",
            }
        ),
        max_mint_per_operation=500_000 * 10**6,
        max_mint_per_day=1_000_000 * 10**6,
        min_timelock_delay=MIN_DELAY,
    )
    fleet = SignerFleet.lab(policy, clock=c.timestamp)
    wf = ApprovalWorkflow(domain, {s.address for s in fleet.signers}, {issuer, issuer2}, 2, clock=c.timestamp)
    nonce = iter(range(1, 1000))

    # 3. Blind-signing attempt: the request shows 100 to alice, the calldata mints 400,000 to bob.
    shown = Intent.of("RWAToken", "mint", to=alice, amount=100 * 10**6)
    evil = Operation(
        token,
        encode_call("RWAToken", "mint", to=bob, amount=400_000 * 10**6),
        issuer,
        next(nonce),
        c.timestamp() + 3600,
    )
    wf.submit("E2E-EVIL", issuer, shown, evil)
    refusals = []
    for s in fleet.signers:
        try:
            wf.approve("E2E-EVIL", s)
        except SignerRefused as e:
            refusals.append(e.code)
    check(
        "E2E-P3-03",
        refusals == ["CONTENT_MISMATCH"] * 3,
        f"all 3 signers refused the tampered request: {refusals}",
    )

    # 4. Honest 2-of-3 issuance, executed by the requester.
    amount = 250_000 * 10**6
    op = Operation(
        token,
        encode_call("RWAToken", "mint", to=alice, amount=amount),
        issuer,
        next(nonce),
        c.timestamp() + 3600,
    )
    wf.submit("E2E-MINT", issuer, Intent.of("RWAToken", "mint", to=alice, amount=amount), op)
    wf.approve("E2E-MINT", fleet.signers[0])
    wf.approve("E2E-MINT", fleet.signers[2])
    bundle = wf.bundle("E2E-MINT")
    execute = call(
        "execute(address,bytes,uint256,uint64,bytes[])",
        ["address", "bytes", "uint256", "uint64", "bytes[]"],
        [token, op.data, op.nonce, op.deadline, bundle],
    )
    e = c.try_send(issuer, quorum, execute)
    bal = c.view(token, call("balanceOf(address)", ["address"], [alice]), ["uint256"])[0]
    check("E2E-P3-04", e is None and bal == amount, f"2-of-3 approved mint executed; balance {bal}")

    # 5. Replay of the same approvals.
    e = c.try_send(issuer, quorum, execute)
    check(
        "E2E-P3-05",
        e is not None and err("ApprovalQuorum__NonceUsed(address,uint256)") in e,
        "replay refused (NonceUsed)",
    )

    # 6. One approval is not a quorum.
    op1 = Operation(
        token,
        encode_call("RWAToken", "mint", to=bob, amount=10**6),
        issuer,
        next(nonce),
        c.timestamp() + 3600,
    )
    wf.submit("E2E-ONE", issuer, Intent.of("RWAToken", "mint", to=bob, amount=10**6), op1)
    wf.approve("E2E-ONE", fleet.signers[1])
    one = wf.get("E2E-ONE").approvals
    e = c.try_send(
        issuer,
        quorum,
        call(
            "execute(address,bytes,uint256,uint64,bytes[])",
            ["address", "bytes", "uint256", "uint64", "bytes[]"],
            [token, op1.data, op1.nonce, op1.deadline, list(one.values())],
        ),
    )
    check(
        "E2E-P3-06",
        e is not None and err("ApprovalQuorum__BelowThreshold(uint256,uint256)") in e,
        "single approval refused on-chain (BelowThreshold)",
    )

    # 7. Emergency pause: immediate; the pauser cannot unpause.
    c.send(pauser, token, selector("pause()"))
    e_transfer = c.try_send(
        alice, token, call("transfer(address,uint256)", ["address", "uint256"], [bob, 10**6])
    )
    e_unpause = c.try_send(pauser, token, selector("unpause()"))
    check(
        "E2E-P3-07",
        e_transfer is not None
        and err("EnforcedPause()") in e_transfer
        and e_unpause is not None
        and err("AccessControlUnauthorizedAccount(address,bytes32)") in e_unpause,
        "pause immediate; transfers blocked; pauser cannot unpause",
    )

    # 8. Unpause through governance: quorum schedules (signers decode the nested call), delay, anyone
    # executes.
    salt = keccak(text="e2e-p3:unpause")
    inner = selector("unpause()")
    sched_data = encode_call(
        "TimelockController",
        "schedule",
        target=token,
        value=0,
        data=inner,
        predecessor=bytes(32),
        salt=salt,
        delay=MIN_DELAY,
    )
    sched_intent = Intent.of(
        "TimelockController",
        "schedule",
        inner=Intent.of("RWAToken", "unpause"),
        target=token,
        value=0,
        data=inner,
        predecessor=bytes(32),
        salt=salt,
        delay=MIN_DELAY,
    )
    sop = Operation(timelock, sched_data, issuer, next(nonce), c.timestamp() + 3600)
    wf.submit("E2E-UNPAUSE", issuer, sched_intent, sop)
    wf.approve("E2E-UNPAUSE", fleet.signers[1])
    wf.approve("E2E-UNPAUSE", fleet.signers[2])
    c.send(
        issuer,
        quorum,
        call(
            "execute(address,bytes,uint256,uint64,bytes[])",
            ["address", "bytes", "uint256", "uint64", "bytes[]"],
            [timelock, sched_data, sop.nonce, sop.deadline, wf.bundle("E2E-UNPAUSE")],
        ),
    )
    tl_exec = call(
        "execute(address,uint256,bytes,bytes32,bytes32)",
        ["address", "uint256", "bytes", "bytes32", "bytes32"],
        [token, 0, inner, bytes(32), salt],
    )
    early = c.try_send(bob, timelock, tl_exec)
    rpc.call("evm_increaseTime", [MIN_DELAY])
    rpc.call("evm_mine", [])
    late = c.try_send(bob, timelock, tl_exec)
    paused = c.view(token, selector("paused()"), ["bool"])[0]
    check(
        "E2E-P3-08",
        early is not None
        and err("TimelockUnexpectedOperationState(bytes32,bytes32)") in early
        and late is None
        and not paused,
        "unpause scheduled by quorum; refused before the 2-day delay; "
        "executed after it by an unprivileged account",
    )

    # 9. The former deployer cannot act as administrator anywhere.
    e = c.try_send(
        deployer,
        token,
        call("grantRole(bytes32,address)", ["bytes32", "address"], [keccak(text="MINTER_ROLE"), deployer]),
    )
    check(
        "E2E-P3-09",
        e is not None and err("AccessControlUnauthorizedAccount(address,bytes32)") in e,
        "deployer cannot grant itself MINTER_ROLE",
    )

    # 10. Security-event trail (AC-09): every privileged action above is on-chain with its actor.
    logs = rpc.call(
        "eth_getLogs",
        [{"fromBlock": hex(start_block), "toBlock": "latest", "address": [quorum, token, timelock, rv, ids]}],
    )
    trail = []
    for log in logs:
        label = TOPICS.get(log["topics"][0])
        if not label:
            continue
        tx = rpc.call("eth_getTransactionByHash", [log["transactionHash"]])
        block = rpc.call("eth_getBlockByNumber", [log["blockNumber"], False])
        detail = ""
        if label.startswith("quorum"):
            _, sel, approvers = decode(["uint256", "bytes4", "address[]"], bytes.fromhex(log["data"][2:]))
            detail = f"selector=0x{sel.hex()} approvers={[to_checksum_address(x)[:10] for x in approvers]}"
        trail.append(
            (
                int(block["timestamp"], 16),
                label,
                to_checksum_address(tx["from"]),
                log["transactionHash"],
                detail,
            )
        )
    print("\n      Security-event trail (time, event, transaction sender, tx, detail):")
    for t, label, sender, txh, detail in trail:
        print(f"      {t}  {label:32s} from {sender[:10]}  tx {txh[:12]}  {detail}")
    names = {x[1] for x in trail}
    needed = {
        "quorum: operation executed",
        "token: issued",
        "token: paused",
        "timelock: call scheduled",
        "timelock: call executed",
        "token: unpaused",
    }
    check("E2E-P3-10", needed <= names, f"{len(trail)} security events; all privileged actions attributable")

    failed = sum(1 for _, ok, _ in results if not ok)
    print(f"\n{len(results) - failed} passed, {failed} failed")
    return failed


if __name__ == "__main__":
    sys.exit(main())
