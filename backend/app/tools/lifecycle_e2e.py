"""Phase 4 end-to-end run on TWO local Anvil nodes (tests E2E-P4-01..12; acceptance AC-05, AC-06, AC-07).

Started by ``infrastructure/scripts/phase4-e2e.sh`` after ``DeployGoverned.s.sol`` (chain A) and
``DeployLifecycle.s.sol`` (chain B, chain A, finish B) have deployed the system. Transactions come from
Anvil's unlocked development accounts and from impersonated label accounts for the Phase 4 operators;
approvals are signed by the simulated HSM signers, bridge attestations by the simulated attesters (PUBLIC
lab keys).

Account mapping (``eth_accounts``, same on both nodes): 0 deployer, 1 issuer, 2 issuer2, 3 burner, 4 pauser,
5 compliance officer, 6 registrar, 7 KYC provider, 8 alice, 9 bob. Phase 4 operators are label addresses
(``PHASE4_LABELS``), impersonated with ``anvil_impersonateAccount``.

Every check prints PASS or FAIL with what was observed; the exit code is the number of failures. Advances both
clocks (``evm_increaseTime``) and uses ``evm_snapshot``/``evm_revert`` on chain A to simulate a reorg.
"""

from __future__ import annotations

import argparse
import os
import sys
from urllib.parse import urlparse

from eth_abi import decode
from eth_utils import keccak, to_checksum_address

from app.crypto.approval import Operation, QuorumDomain
from app.crypto.attestation import Domain
from app.crypto.bridge import (
    MESSAGE_PROCESSED_TOPIC,
    MESSAGE_SENT_TOPIC,
    BridgeMessage,
    attest,
    lab_attester_address,
)
from app.services.approvals import ApprovalWorkflow
from app.services.bridge_relayer import (
    AttesterPolicy,
    AttesterRefused,
    Delivery,
    Relayer,
    RpcReader,
    SimulatedBridgeAttester,
)
from app.services.custodian import attest as custodian_attest
from app.services.custodian import lab_custodian_address, statement_from_book
from app.services.dvp import (
    DvpPolicy,
    DvpRefused,
    LockView,
    Trade,
    check_bond_lock,
    check_counter_lock,
    settlement_status,
)
from app.services.nav_publisher import FundBook, Holding, OnChainRound, OraclePolicy, prepare
from app.services.redemption_ledger import QueueEvent, RedemptionLedger
from app.services.role_audit import audit, load_matrix, role_id
from app.services.signer import Intent, SignerFleet, SignerPolicy, encode_call, lab_approver_address
from app.services.xchain_reconciliation import ProcessedRecord, SentRecord, reconcile
from app.tools.por_e2e import Chain, Rpc, RpcError, call, selector

MIN_DELAY = 2 * 86400
CONFIRMATIONS = 3
PHASE4_LABELS = {
    "ORACLE_OPERATOR": "rwa-lab:e2e-p4:oracle-operator",
    "SETTLER": "rwa-lab:e2e-p4:settler",
    "CASH_AGENT": "rwa-lab:e2e-p4:cash-agent",
    "CHAIN_B_COMPLIANCE": "rwa-lab:e2e-p4:chain-b-compliance",
}
ADDRESS_ARGS = (
    "QUORUM",
    "TIMELOCK",
    "RESERVE_VERIFICATION",
    "IDENTITY_REGISTRY",
    "RWA_CONTRACT",
    "COMPLIANCE",
    "ASSET_REGISTRY",
    "PROGRAMME_CONFIG",
    "DEPLOYER",
    "ORACLE",
    "CASH",
    "QUEUE",
    "VAULT",
    "ENDPOINT_A",
    "HTLC_A",
    "B_TIMELOCK",
    "B_QUORUM",
    "B_BRIDGED_RWA",
    "ENDPOINT_B",
    "B_CASH",
    "HTLC_B",
)
EVENTS = {
    "NavAccepted(uint64,uint256,uint64,address)": "oracle: NAV accepted",
    "CircuitBreakerTripped(uint64,uint256,uint256,uint256,address)": "oracle: circuit breaker tripped",
    "CircuitBreakerReset(uint256,uint64,address)": "oracle: breaker reset (governance)",
    "RedeemRequested(uint256,address,address,uint256)": "redemption: requested",
    "RedeemApproved(uint256,uint256,uint256,uint64,address)": "redemption: approved",
    "RedeemClaimed(uint256,address,uint256)": "redemption: claimed",
    "MessageSent(bytes32,uint64,address,address,uint256,uint256,address)": "bridge: message sent",
    "MessageProcessed(bytes32,uint64,address,uint256,address[])": "bridge: message processed",
    "Locked(bytes32,address,address,address,uint256,bytes32,uint64)": "dvp: leg locked",
    "Claimed(bytes32,bytes32)": "dvp: leg claimed",
    "CallExecuted(bytes32,uint256,address,uint256,bytes)": "timelock: call executed",
}
TOPICS = {"0x" + keccak(text=sig).hex(): label for sig, label in EVENTS.items()}
TOPIC = {sig.split("(")[0]: "0x" + keccak(text=sig).hex() for sig in EVENTS}


def label_address(label: str) -> str:
    return to_checksum_address(keccak(text=label)[12:])


def print_accounts() -> None:
    """Shell exports for the deploy scripts (eval'd by phase4-e2e.sh)."""
    for name, label in PHASE4_LABELS.items():
        print(f"export LAB_{name}={label_address(label)}")
    for n in (1, 2, 3):
        print(f"export LAB_APPROVER_{n}={lab_approver_address(n)}")
        print(f"export LAB_ATTESTER_{n}={lab_attester_address(n)}")
    print(f"export LAB_CUSTODIAN_SIGNER={lab_custodian_address()}")


def err(sig: str) -> str:
    return selector(sig).hex()


def _local(url: str) -> str:
    if urlparse(url).hostname not in {"127.0.0.1", "localhost", "anvil", "anvil-b"}:
        raise SystemExit(f"refusing non-local RPC URL {url!r} (CTL-33)")
    return url


def main() -> int:  # noqa: PLR0915 - a linear, readable test script
    env = os.environ.get
    ap = argparse.ArgumentParser()
    ap.add_argument("--print-accounts", action="store_true")
    for name in ADDRESS_ARGS:
        ap.add_argument(f"--{name.lower().replace('_', '-')}", default=env(f"LAB_{name}"))
    a = ap.parse_args()
    if a.print_accounts:
        print_accounts()
        return 0

    rpc_a = Rpc(_local(env("LAB_RPC_URL", "http://127.0.0.1:8545")))
    rpc_b = Rpc(_local(env("LAB_RPC_URL_B", "http://127.0.0.1:8546")))
    if int(rpc_a.call("eth_chainId", []), 16) != 31337 or int(rpc_b.call("eth_chainId", []), 16) != 31338:
        raise SystemExit("expected chain A = 31337 and chain B = 31338")
    A, B = Chain(rpc_a), Chain(rpc_b)
    ad = {n: to_checksum_address(getattr(a, n.lower())) for n in ADDRESS_ARGS}
    accts = [to_checksum_address(x) for x in rpc_a.call("eth_accounts", [])]
    deployer, issuer, issuer2, burner, pauser, officer, registrar, kyc, alice, bob = accts[:10]
    ops = {n: label_address(lbl) for n, lbl in PHASE4_LABELS.items()}
    for rpc in (rpc_a, rpc_b):
        for who in ops.values():
            rpc.call("anvil_impersonateAccount", [who])
            rpc.call("anvil_setBalance", [who, hex(10**20)])
    operator, settler, cash_agent, b_compliance = (
        ops["ORACLE_OPERATOR"],
        ops["SETTLER"],
        ops["CASH_AGENT"],
        ops["CHAIN_B_COMPLIANCE"],
    )
    token, queue, oracle, end_a, end_b = (
        ad["RWA_CONTRACT"],
        ad["QUEUE"],
        ad["ORACLE"],
        ad["ENDPOINT_A"],
        ad["ENDPOINT_B"],
    )
    start_a = int(rpc_a.call("eth_blockNumber", []), 16)
    start_b = int(rpc_b.call("eth_blockNumber", []), 16)
    results: list[tuple[str, bool, str]] = []

    def check(tid: str, ok: bool, detail: str) -> None:
        results.append((tid, ok, detail))
        print(f"{'PASS' if ok else 'FAIL'}  {tid}  {detail}")

    def bal(c: Chain, tok: str, who: str) -> int:
        return c.view(tok, call("balanceOf(address)", ["address"], [who]), ["uint256"])[0]

    def warp(seconds: int) -> None:
        for rpc in (rpc_a, rpc_b):
            rpc.call("evm_increaseTime", [seconds])
            rpc.call("evm_mine", [])

    # ---------- governance helpers (both chains)
    def fleet_for(chain_id: int, quorum: str, contracts: dict[str, str], clock) -> tuple:
        policy = SignerPolicy(
            chain_ids=frozenset({chain_id}),
            quorum=quorum,
            contracts=contracts,
            allowed=frozenset({"RWAToken.mint", "TimelockController.schedule", "TimelockController.cancel"}),
            schedulable=frozenset(
                {"RWAToken.grantRole", "NavOracle.resetCircuitBreaker", "RedemptionQueue.setDailyCap"}
            ),
            max_mint_per_operation=1_000_000 * 10**6,
            max_mint_per_day=2_000_000 * 10**6,
            min_timelock_delay=MIN_DELAY,
        )
        fleet = SignerFleet.lab(policy, clock=clock)
        wf = ApprovalWorkflow(
            QuorumDomain(chain_id, quorum),
            {s.address for s in fleet.signers},
            {issuer, issuer2},
            2,
            clock=clock,
        )
        return fleet, wf

    contracts_a = {
        token: "RWAToken",
        ad["TIMELOCK"]: "TimelockController",
        ad["RESERVE_VERIFICATION"]: "ReserveVerification",
        oracle: "NavOracle",
        queue: "RedemptionQueue",
    }
    fleet, wf = fleet_for(31337, ad["QUORUM"], contracts_a, A.timestamp)
    nonce = iter(range(1, 10_000))

    def quorum_exec(req_id: str, target: str, data: bytes, intent: Intent) -> None:
        op = Operation(target, data, issuer, next(nonce), A.timestamp() + 3600)
        wf.submit(req_id, issuer, intent, op)
        wf.approve(req_id, fleet.signers[0])
        wf.approve(req_id, fleet.signers[2])
        A.send(
            issuer,
            ad["QUORUM"],
            call(
                "execute(address,bytes,uint256,uint64,bytes[])",
                ["address", "bytes", "uint256", "uint64", "bytes[]"],
                [target, data, op.nonce, op.deadline, wf.bundle(req_id)],
            ),
        )

    def govern(req_id: str, contract: str, target: str, fn: str, **args) -> str | None:
        """Quorum schedules on the timelock, both clocks advance by the delay, an unprivileged account
        executes."""
        inner = encode_call(contract, fn, **args)
        salt = keccak(text=f"e2e-p4:{req_id}")
        sched_args = dict(
            target=target, value=0, data=inner, predecessor=bytes(32), salt=salt, delay=MIN_DELAY
        )
        intent = Intent.of(
            "TimelockController", "schedule", inner=Intent.of(contract, fn, **args), **sched_args
        )
        quorum_exec(
            req_id, ad["TIMELOCK"], encode_call("TimelockController", "schedule", **sched_args), intent
        )
        warp(MIN_DELAY)
        return A.try_send(
            bob,
            ad["TIMELOCK"],
            call(
                "execute(address,uint256,bytes,bytes32,bytes32)",
                ["address", "uint256", "bytes", "bytes32", "bytes32"],
                [target, 0, inner, bytes(32), salt],
            ),
        )

    def mint(req_id: str, to: str, amount: int) -> None:
        quorum_exec(
            req_id,
            token,
            encode_call("RWAToken", "mint", to=to, amount=amount),
            Intent.of("RWAToken", "mint", to=to, amount=amount),
        )

    # ---------- setup (governed and operational steps)
    # Governed: the redemption queue may burn what it escrows (BURNER_ROLE via quorum + 2-day timelock).
    burner_role = keccak(text="BURNER_ROLE")
    e_grant = govern("queue-burner", "RWAToken", token, "grantRole", role=burner_role, account=queue)
    # Reserves (fresh after the delay), investors and platform identities.
    seq = iter(range(1, 100))

    def attest_reserves() -> None:
        pkg = custodian_attest(
            statement_from_book(A.timestamp() - 60),
            Domain(31337, ad["RESERVE_VERIFICATION"]),
            sequence=next(seq),
        )
        at = pkg.attestation
        A.send(
            issuer2,
            ad["RESERVE_VERIFICATION"],
            call(
                "submitAttestation((uint64,uint64,uint32,bytes32,uint256),bytes)",
                ["(uint64,uint64,uint32,bytes32,uint256)", "bytes"],
                [
                    (at.sequence, at.as_of, at.record_count, at.merkle_root, at.eligible_reserve_value),
                    pkg.signature,
                ],
            ),
        )

    for n, w in enumerate((alice, bob, queue, end_a, ad["HTLC_A"])):
        ref = keccak(text=f"e2e-p4:identity:{n}")
        A.send(
            registrar,
            ad["IDENTITY_REGISTRY"],
            call("registerIdentity(address,bytes32,uint16)", ["address", "bytes32", "uint16"], [w, ref, 901]),
        )
        for topic in (1, 2):
            A.send(
                kyc,
                ad["IDENTITY_REGISTRY"],
                call(
                    "issueClaim(bytes32,uint8,bytes32,uint64)",
                    ["bytes32", "uint8", "bytes32", "uint64"],
                    [ref, topic, keccak(ref + bytes([topic])), A.timestamp() + 365 * 86400],
                ),
            )
    attest_reserves()
    mint("mint-alice", alice, 500_000 * 10**6)
    mint("mint-bob", bob, 200_000 * 10**6)
    A.send(
        cash_agent,
        ad["CASH"],
        call("mint(address,uint256)", ["address", "uint256"], [queue, 1_000_000 * 10**6]),
    )
    has_burner = A.view(
        token, call("hasRole(bytes32,address)", ["bytes32", "address"], [burner_role, queue]), ["bool"]
    )[0]
    print(f"      setup: queue BURNER_ROLE via governance={e_grant is None and has_burner}; 700,000 issued")

    # ---------- E2E-P4-01 role audit on both chains
    matrix = load_matrix()
    chain_of = {}
    accounts: dict[str, str | list[str]] = {
        "timelock": ad["TIMELOCK"],
        "quorum": ad["QUORUM"],
        "approvers": [lab_approver_address(n) for n in (1, 2, 3)],
        "issuer": issuer,
        "issuer2": issuer2,
        "burner": burner,
        "pauser": pauser,
        "compliance_officer": officer,
        "registrar": registrar,
        "kyc_provider": kyc,
        "custodian_signer": lab_custodian_address(),
        "oracle_operator": operator,
        "deployer": deployer,
        "settler": settler,
        "cash_agent": cash_agent,
        "attesters": [lab_attester_address(n) for n in (1, 2, 3)],
        "redemption_queue": queue,
        "endpoint_b": end_b,
        "b_timelock": ad["B_TIMELOCK"],
        "b_quorum": ad["B_QUORUM"],
        "chain_b_compliance": b_compliance,
    }
    for name, key in (
        ("RWAToken", "RWA_CONTRACT"),
        ("Compliance", "COMPLIANCE"),
        ("IdentityRegistry", "IDENTITY_REGISTRY"),
        ("AssetRegistry", "ASSET_REGISTRY"),
        ("ReserveVerification", "RESERVE_VERIFICATION"),
        ("ProgrammeConfig", "PROGRAMME_CONFIG"),
        ("TimelockController", "TIMELOCK"),
        ("NavOracle", "ORACLE"),
        ("LabCash", "CASH"),
        ("RedemptionQueue", "QUEUE"),
        ("BridgeEndpoint", "ENDPOINT_A"),
    ):
        accounts[name], chain_of[name] = ad[key], A
    for name, key in (
        ("ChainB.BridgeEndpoint", "ENDPOINT_B"),
        ("ChainB.BridgedRWAToken", "B_BRIDGED_RWA"),
        ("ChainB.LabCash", "B_CASH"),
        ("ChainB.TimelockController", "B_TIMELOCK"),
    ):
        accounts[name], chain_of[name] = ad[key], B

    def has_role(contract: str, role: str, who: str) -> bool:
        data = call("hasRole(bytes32,address)", ["bytes32", "address"], [role_id(role), who])
        return chain_of[contract].view(str(accounts[contract]), data, ["bool"])[0]

    findings = audit(matrix, accounts, has_role, extra_candidates=accts)
    for f in findings:
        print(f"      finding: {f}")
    check(
        "E2E-P4-01",
        findings == [] and has_burner,
        f"role audit of {len(chain_of)} contracts on both chains vs role-matrix.yaml: "
        f"{len(findings)} finding(s)",
    )

    # ---------- E2E-P4-02 NAV publication (CTL-14)
    policy = OraclePolicy(5 * 10**17, 15 * 10**17, 500, 86400)

    def on_chain_round() -> OnChainRound:
        rid, as_of, p18 = A.view(oracle, selector("latestRound()"), ["(uint64,uint64,uint256)"])[0]
        tripped = A.view(oracle, selector("breakerTripped()"), ["bool"])[0]
        return OnChainRound(rid, as_of, p18, tripped)

    def publish(d) -> str | None:
        return A.try_send(
            operator,
            oracle,
            call(
                "publish(uint64,uint256,uint8,uint64)",
                ["uint64", "uint256", "uint8", "uint64"],
                [d.round_id, d.price, d.decimals, d.as_of],
            ),
        )

    def book(as_of: int, price_2030: int = 98_500_000) -> FundBook:
        return FundBook(
            (
                Holding("LAB-FICT-BOND-2030", 400_000 * 10**6, price_2030, 2_000 * 10**6),
                Holding("LAB-FICT-BOND-2032", 300_000 * 10**6, 97_250_000, 1_000 * 10**6),
            ),
            cash=5_000 * 10**6,
            accrued_fees=500 * 10**6,
            token_supply=700_000 * 10**6,
            as_of=as_of,
        )

    now = A.timestamp()
    nav = book(now - 30).nav_per_token18()
    d1 = prepare(nav, 18, now - 30, nav, on_chain_round(), policy, now)
    e1 = publish(d1) if d1.action == "PUBLISH" else d1.code
    # The same NAV sent as an 8-decimal value labelled 6 decimals: held off-chain, refused on-chain if forced.
    held = prepare(nav // 10**10, 6, now - 20, nav, on_chain_round(), policy, now)
    forced = A.try_send(
        operator,
        oracle,
        call(
            "publish(uint64,uint256,uint8,uint64)",
            ["uint64", "uint256", "uint8", "uint64"],
            [2, nav // 10**10, 6, now - 20],
        ),
    )
    ok_price = A.view(oracle, selector("tryPrice()"), ["bool", "uint256", "uint64", "uint8"])
    check(
        "E2E-P4-02",
        e1 is None
        and ok_price[0]
        and ok_price[1] == nav
        and held.code == "OUT_OF_BOUNDS"
        and forced is not None
        and err("NavOracle__OutOfBounds(uint256,uint256,uint256)") in forced,
        f"NAV {nav / 1e18:.6f} published after 2-source check; "
        "decimal mistake held off-chain and refused on-chain",
    )

    # ---------- E2E-P4-03 redemption, exactly once (AC-06)
    def request(who: str, shares: int) -> int:
        A.send(who, token, call("approve(address,uint256)", ["address", "uint256"], [queue, shares]))
        A.send(who, queue, call("requestRedeem(uint256,address)", ["uint256", "address"], [shares, who]))
        return A.view(queue, selector("requestCount()"), ["uint256"])[0]

    cash_before = bal(A, ad["CASH"], alice)
    r1 = request(alice, 100_000 * 10**6)
    e_appr = A.try_send(settler, queue, call("approve(uint256)", ["uint256"], [r1]))
    e_claim = A.try_send(alice, queue, call("claim(uint256)", ["uint256"], [r1]))
    e_claim2 = A.try_send(alice, queue, call("claim(uint256)", ["uint256"], [r1]))
    paid = bal(A, ad["CASH"], alice) - cash_before
    expected = 100_000 * 10**6 * nav // 10**18
    check(
        "E2E-P4-03",
        e_appr is None and e_claim is None and paid == expected and e_claim2 is not None,
        f"request {r1}: approved at NAV, paid {paid / 1e6:,.6f} once; second claim refused",
    )

    # ---------- E2E-P4-04 safe state: stale NAV (AC-05)
    r2 = request(bob, 50_000 * 10**6)
    warp(86400 + 60)
    e_stale = A.try_send(settler, queue, call("approve(uint256)", ["uint256"], [r2]))
    status = A.view(
        queue,
        call("getRequest(uint256)", ["uint256"], [r2]),
        ["(address,address,uint256,uint256,uint256,uint64,uint64,uint8)"],
    )[0][7]
    stale_reason = A.view(oracle, selector("tryPrice()"), ["bool", "uint256", "uint64", "uint8"])[3]
    check(
        "E2E-P4-04",
        e_stale is not None
        and err("RedemptionQueue__NavUnavailable(uint8)") in e_stale
        and status == 1
        and stale_reason == 2,
        "NAV older than 1 day: approval refused (STALE), request stays Pending",
    )

    # ---------- E2E-P4-05 safe state: breaker (AC-05)
    now = A.timestamp()
    crash = book(now - 30, price_2030=60_000_000).nav_per_token18()  # a 'fat finger' in one price
    d_crash = prepare(crash, 18, now - 30, crash, on_chain_round(), policy, now)
    # A compromised publisher skips its own checks and sends it anyway: the contract trips its breaker.
    rid = on_chain_round().round_id + 1
    A.send(
        operator,
        oracle,
        call(
            "publish(uint64,uint256,uint8,uint64)",
            ["uint64", "uint256", "uint8", "uint64"],
            [rid, crash, 18, now - 30],
        ),
    )
    tripped = on_chain_round().breaker_tripped
    e_trip = A.try_send(settler, queue, call("approve(uint256)", ["uint256"], [r2]))
    check(
        "E2E-P4-05",
        d_crash.action == "ESCALATE"
        and tripped
        and e_trip is not None
        and err("RedemptionQueue__NavUnavailable(uint8)") in e_trip,
        f"NAV jump to {crash / 1e18:.4f}: publisher escalates; forced update trips breaker; approvals stop",
    )

    # ---------- E2E-P4-06 governed recovery (CTL-15)
    confirmed = book(A.timestamp()).nav_per_token18()
    e_reset = govern(
        "reset-breaker",
        "NavOracle",
        oracle,
        "resetCircuitBreaker",
        confirmedPrice18=confirmed,
        asOf=A.timestamp() + MIN_DELAY,
    )
    e_resume = A.try_send(settler, queue, call("approve(uint256)", ["uint256"], [r2]))
    check(
        "E2E-P4-06",
        e_reset is None and not on_chain_round().breaker_tripped and e_resume is None,
        "breaker reset only through quorum + 2-day timelock with a confirmed NAV; "
        "pending request then approved",
    )
    A.send(bob, queue, call("claim(uint256)", ["uint256"], [r2]))

    # ---------- E2E-P4-07 redemption ledger (TM-029)
    logs = rpc_a.call("eth_getLogs", [{"fromBlock": hex(start_a), "toBlock": "latest", "address": queue}])
    ledger = RedemptionLedger()
    kinds = {
        TOPIC["RedeemRequested"]: "Requested",
        TOPIC["RedeemApproved"]: "Approved",
        TOPIC["RedeemClaimed"]: "Claimed",
    }
    for lg in logs:
        kind = kinds.get(lg["topics"][0])
        if not kind:
            continue
        rid_ = int(lg["topics"][1], 16)
        data = bytes.fromhex(lg["data"][2:])
        blk, txh = int(lg["blockNumber"], 16), lg["transactionHash"]
        if kind == "Requested":
            ledger.apply(
                QueueEvent(
                    kind,
                    rid_,
                    blk,
                    txh,
                    actor=to_checksum_address("0x" + lg["topics"][2][-40:]),
                    shares=decode(["uint256"], data)[0],
                )
            )
        elif kind == "Approved":
            assets, p18, as_of = decode(["uint256", "uint256", "uint64"], data)
            ledger.apply(
                QueueEvent(
                    kind,
                    rid_,
                    blk,
                    txh,
                    actor=to_checksum_address("0x" + lg["topics"][2][-40:]),
                    assets=assets,
                    price18=p18,
                    nav_as_of=as_of,
                )
            )
        else:
            ledger.apply(
                QueueEvent(
                    kind,
                    rid_,
                    blk,
                    txh,
                    actor=to_checksum_address("0x" + lg["topics"][2][-40:]),
                    assets=decode(["uint256"], data)[0],
                )
            )
    pending = A.view(queue, selector("pendingShares()"), ["uint256"])[0]
    reserved = A.view(queue, selector("reservedAssets()"), ["uint256"])[0]
    breaks = ledger.breaks + ledger.check_against_chain(pending, reserved)
    for line in ledger.trail(r2):
        print(f"      {line}")
    check(
        "E2E-P4-07",
        breaks == []
        and len(ledger.requests) == 2
        and all(h.status == "Claimed" for h in ledger.requests.values()),
        f"ledger rebuilt from {len(logs)} queue events matches chain; no double settlement",
    )

    # ---------- bridge setup
    B.send(
        b_compliance,
        ad["B_BRIDGED_RWA"],
        call("setAllowed(address,bool)", ["address", "bool"], [alice, True]),
    )
    B.send(
        b_compliance, ad["B_BRIDGED_RWA"], call("setAllowed(address,bool)", ["address", "bool"], [bob, True])
    )
    reader_a1, reader_a2 = RpcReader(rpc_a, "chain-a-rpc-1"), RpcReader(Rpc(rpc_a.url), "chain-a-rpc-2")
    reader_b1, reader_b2 = RpcReader(rpc_b, "chain-b-rpc-1"), RpcReader(Rpc(rpc_b.url), "chain-b-rpc-2")
    pol_ab = AttesterPolicy(31337, end_a, 31338, end_b, CONFIRMATIONS, 1_000_000 * 10**6)
    pol_ba = AttesterPolicy(31338, end_b, 31337, end_a, CONFIRMATIONS, 1_000_000 * 10**6)
    att_ab = [SimulatedBridgeAttester(n, pol_ab, reader_a1, reader_a2) for n in (1, 2, 3)]
    att_ba = [SimulatedBridgeAttester(n, pol_ba, reader_b1, reader_b2) for n in (1, 2, 3)]
    relay_ab = Relayer(reader_a1, end_a, att_ab, threshold=2, log=lambda m: print(f"      relayer A->B: {m}"))
    relay_ba = Relayer(reader_b1, end_b, att_ba, threshold=2, log=lambda m: print(f"      relayer B->A: {m}"))
    relay_ab.next_block = int(rpc_a.call("eth_blockNumber", []), 16) + 1
    relay_ba.next_block = int(rpc_b.call("eth_blockNumber", []), 16) + 1

    def send_a(who: str, amount: int) -> None:
        A.send(who, token, call("approve(address,uint256)", ["address", "uint256"], [end_a, amount]))
        A.send(who, end_a, call("send(address,uint256)", ["address", "uint256"], [who, amount]))

    # ---------- E2E-P4-08 lock-and-mint with finality (CTL-38)
    send_a(alice, 50_000 * 10**6)
    (obs,) = relay_ab.scan()
    early = relay_ab.collect(obs)
    early_codes = sorted({x.audit_log[-1].outcome for x in att_ab})
    rpc_a.call("anvil_mine", [hex(CONFIRMATIONS)])
    att_ab_fresh = [SimulatedBridgeAttester(n, pol_ab, reader_a1, reader_a2) for n in (1, 2, 3)]
    relay_ab.attesters = att_ab_fresh
    delivery = relay_ab.collect(obs)
    e_deliver = B.try_send(bob, end_b, delivery.calldata()) if delivery else "no delivery"
    b_bal = bal(B, ad["B_BRIDGED_RWA"], alice)
    check(
        "E2E-P4-08",
        early is None and early_codes == ["FINALITY"] and e_deliver is None and b_bal == 50_000 * 10**6,
        f"attesters waited for {CONFIRMATIONS} confirmations on 2 RPC sources; 2-of-3 delivery minted "
        f"{b_bal / 1e6:,.0f} on chain B (relayed by an unprivileged account)",
    )

    # ---------- E2E-P4-09 replay and forgery (CTL-19)
    e_replay = B.try_send(bob, end_b, delivery.calldata())
    forged_msg = BridgeMessage(31337, end_a, 31338, end_b, 999, bob, bob, 900_000 * 10**6)
    forged = [attest(forged_msg, keccak(text=f"attacker-key-{i}")) for i in (1, 2)]
    e_forged = B.try_send(bob, end_b, Delivery(forged_msg, forged, [], {}).calldata())
    tampered = BridgeMessage(
        **{**obs.message.__dict__, "amount": obs.message.amount * 10, "nonce": obs.message.nonce}
    )
    e_tampered = B.try_send(bob, end_b, Delivery(tampered, delivery.attestations, [], {}).calldata())
    check(
        "E2E-P4-09",
        all(x is not None for x in (e_replay, e_forged, e_tampered))
        and err("BridgeEndpoint__AlreadyProcessed(bytes32)") in e_replay
        and bal(B, ad["B_BRIDGED_RWA"], bob) == 0,
        "replayed, forged (non-attester keys) and tampered (amount x10) deliveries all refused on chain B",
    )

    # ---------- E2E-P4-10 reorg and RPC disagreement (TM-032, TM-042)
    snap = rpc_a.call("evm_snapshot", [])
    send_a(bob, 10_000 * 10**6)
    (obs_r,) = relay_ab.scan()
    rpc_a.call("evm_revert", [snap])  # the block with the event disappears (simulated reorg)
    rpc_a.call("anvil_mine", [hex(CONFIRMATIONS + 1)])
    fresh = [SimulatedBridgeAttester(n, pol_ab, reader_a1, reader_a2) for n in (1, 2, 3)]
    reorg_codes = []
    for x in fresh:
        try:
            x.sign(obs_r)
        except AttesterRefused as ex:
            reorg_codes.append(ex.code)
    liar = SimulatedBridgeAttester(1, pol_ab, reader_a1, reader_b1)  # 'second source' is really another chain
    try:
        liar.sign(obs)
        liar_code = "signed"
    except AttesterRefused as ex:
        liar_code = ex.code
    relay_ab.next_block = int(rpc_a.call("eth_blockNumber", []), 16) + 1
    check(
        "E2E-P4-10",
        set(reorg_codes) <= {"REORGED", "RPC_MISMATCH"}
        and len(reorg_codes) == 3
        and liar_code == "RPC_MISMATCH",
        f"message dropped by reorg not attested ({sorted(set(reorg_codes))}); "
        "disagreeing RPC source blocks signing",
    )

    # ---------- E2E-P4-11 burn-and-release + reconciliation (AC-07)
    B.send(alice, end_b, call("send(address,uint256)", ["address", "uint256"], [alice, 20_000 * 10**6]))
    (obs_back,) = relay_ba.scan()
    rpc_b.call("anvil_mine", [hex(CONFIRMATIONS)])
    back = relay_ba.collect(obs_back)
    e_back = A.try_send(bob, end_a, back.calldata()) if back else "no delivery"

    def records(rpc, endpoint: str, start: int, direction: str):
        sent, processed = [], []
        for lg in rpc.call(
            "eth_getLogs", [{"fromBlock": hex(start), "toBlock": "latest", "address": endpoint}]
        ):
            t0 = lg["topics"][0]
            if t0 == MESSAGE_SENT_TOPIC:
                amount = decode(["address", "uint256", "uint256", "address"], bytes.fromhex(lg["data"][2:]))[
                    1
                ]
                ts = int(rpc.call("eth_getBlockByNumber", [lg["blockNumber"], False])["timestamp"], 16)
                sent.append(SentRecord(lg["topics"][1], direction, amount, ts))
            elif t0 == MESSAGE_PROCESSED_TOPIC:
                amount = decode(["uint256", "address[]"], bytes.fromhex(lg["data"][2:]))[0]
                processed.append(
                    ProcessedRecord(lg["topics"][1], "B->A" if direction == "A->B" else "A->B", amount)
                )
        return sent, processed

    s_a, p_a = records(rpc_a, end_a, start_a, "A->B")
    s_b, p_b = records(rpc_b, end_b, start_b, "B->A")
    locked = A.view(end_a, selector("totalLocked()"), ["uint256"])[0]
    supply_b = B.view(ad["B_BRIDGED_RWA"], selector("totalSupply()"), ["uint256"])[0]
    rep = reconcile(locked, supply_b, s_a + s_b, p_a + p_b, A.timestamp(), 3600)
    for br in rep.breaks:
        print(f"      reconciliation: {br}")
    check(
        "E2E-P4-11",
        e_back is None and rep.ok and locked == 30_000 * 10**6 and supply_b == 30_000 * 10**6,
        f"burned 20,000 on B, released on A; locked {locked / 1e6:,.0f} == supply B {supply_b / 1e6:,.0f} "
        f"+ in flight {(rep.in_flight_a_to_b + rep.in_flight_b_to_a) / 1e6:,.0f}",
    )

    # ---------- E2E-P4-12 cross-chain DvP (CTL-39)
    secret = keccak(text="rwa-lab:e2e-p4:dvp-secret")
    hashlock = keccak(secret)
    bond_amt, cash_amt = 1_000 * 10**6, 990 * 10**6
    B.send(cash_agent, ad["B_CASH"], call("mint(address,uint256)", ["address", "uint256"], [bob, cash_amt]))
    trade = Trade(alice, bob, token, bond_amt, ad["B_CASH"], cash_amt, hashlock)
    dvp = DvpPolicy(margin=6 * 3600, reveal_window=1800)
    t_a = A.timestamp() + 48 * 3600
    A.send(alice, token, call("approve(address,uint256)", ["address", "uint256"], [ad["HTLC_A"], bond_amt]))
    lock_sig = "lock(address,uint256,address,bytes32,uint64)"
    lock_types = ["address", "uint256", "address", "bytes32", "uint64"]
    ra = A.send(alice, ad["HTLC_A"], call(lock_sig, lock_types, [token, bond_amt, bob, hashlock, t_a]))
    id_a = next(lg for lg in ra["logs"] if lg["topics"][0] == TOPIC["Locked"])["topics"][1]
    bond_view = LockView(31337, ad["HTLC_A"], alice, bob, token, bond_amt, hashlock, t_a)
    check_bond_lock(trade, bond_view, A.timestamp(), dvp)
    # A cash lock with too little margin is refused by the seller's coordinator before anything is revealed.
    try:
        check_counter_lock(
            trade,
            bond_view,
            LockView(31338, ad["HTLC_B"], bob, alice, ad["B_CASH"], cash_amt, hashlock, t_a - 3600),
            A.timestamp(),
            dvp,
        )
        bad_margin = "accepted"
    except DvpRefused as ex:
        bad_margin = ex.code
    t_b = t_a - 24 * 3600
    B.send(
        bob, ad["B_CASH"], call("approve(address,uint256)", ["address", "uint256"], [ad["HTLC_B"], cash_amt])
    )
    rb = B.send(bob, ad["HTLC_B"], call(lock_sig, lock_types, [ad["B_CASH"], cash_amt, alice, hashlock, t_b]))
    id_b = next(lg for lg in rb["logs"] if lg["topics"][0] == TOPIC["Locked"])["topics"][1]
    cash_view = LockView(31338, ad["HTLC_B"], bob, alice, ad["B_CASH"], cash_amt, hashlock, t_b)
    check_counter_lock(trade, bond_view, cash_view, B.timestamp(), dvp)
    rc = B.send(
        alice,
        ad["HTLC_B"],
        call("claim(bytes32,bytes32)", ["bytes32", "bytes32"], [bytes.fromhex(id_b[2:]), secret]),
    )
    claimed_log = next(lg for lg in rc["logs"] if lg["topics"][0] == TOPIC["Claimed"])
    revealed = bytes.fromhex(claimed_log["data"][2:66])  # the buyer reads the secret from chain B's event
    bob_before = bal(A, token, bob)
    A.send(
        bob,
        ad["HTLC_A"],
        call("claim(bytes32,bytes32)", ["bytes32", "bytes32"], [bytes.fromhex(id_a[2:]), revealed]),
    )
    status = settlement_status(
        LockView(**{**bond_view.__dict__, "state": "Claimed"}),
        LockView(**{**cash_view.__dict__, "state": "Claimed"}),
        A.timestamp(),
    )
    check(
        "E2E-P4-12",
        bad_margin == "MARGIN_TOO_SMALL"
        and bal(A, token, bob) - bob_before == bond_amt
        and bal(B, ad["B_CASH"], alice) == cash_amt
        and status == "SETTLED",
        "DvP: unsafe timeout plan refused; bond on A and cash on B exchanged with one secret; "
        "both legs final",
    )

    # ---------- security-event trail
    trail = []
    for label_chain, rpc, start in (("A", rpc_a, start_a), ("B", rpc_b, start_b)):
        for lg in rpc.call("eth_getLogs", [{"fromBlock": hex(start), "toBlock": "latest"}]):
            label = TOPICS.get(lg["topics"][0])
            if label:
                tx = rpc.call("eth_getTransactionByHash", [lg["transactionHash"]])
                trail.append(
                    (label_chain, int(lg["blockNumber"], 16), label, to_checksum_address(tx["from"]))
                )
    print("\n      Phase 4 security-event trail (chain, block, event, transaction sender):")
    for ch, blk, label, sender in trail:
        print(f"      {ch} {blk:5d}  {label:36s} from {sender[:10]}")

    failed = sum(1 for _, ok, _ in results if not ok)
    print(f"\n{len(results) - failed} passed, {failed} failed")
    return failed


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RpcError as e:
        print(f"RPC error: {e.error}", file=sys.stderr)
        sys.exit(99)
