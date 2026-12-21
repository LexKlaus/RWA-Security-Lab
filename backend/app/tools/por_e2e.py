"""Phase 2 end-to-end run against the LOCAL Anvil node (tests E2E-P2-01..10).

Started by ``infrastructure/scripts/phase2-e2e.sh`` after ``DeployPhase2.s.sol`` has deployed the contracts.
Uses Anvil's unlocked development accounts (``eth_sendTransaction``), so no private key is handled here
except the public lab custodian key that signs the reserve attestation.

Every check prints PASS or FAIL with what was observed; the exit code is the number of failures.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from dataclasses import dataclass

import httpx
from eth_abi import decode, encode
from eth_utils import keccak, to_checksum_address

from app.config import Settings
from app.crypto.attestation import Domain
from app.crypto.merkle import code_id
from app.services.custodian import attest, statement_from_book
from app.services.identity import InvestorRecord, kyc_claims, new_salt, registration
from app.services.reconciliation import reconcile
from app.services.reference import assets, custody_book, investors_data
from app.services.register_sync import Register, TransferEvent, holder_breaks

TRANSFER_TOPIC = "0x" + keccak(text="Transfer(address,address,uint256)").hex()


def selector(sig: str) -> bytes:
    return keccak(text=sig)[:4]


class Rpc:
    def __init__(self, url: str):
        self.url = url
        self.client = httpx.Client(timeout=10.0)
        self.n = 0

    def call(self, method: str, params: list) -> object:
        self.n += 1
        body = self.client.post(
            self.url, json={"jsonrpc": "2.0", "id": self.n, "method": method, "params": params}
        )
        body.raise_for_status()
        data = body.json()
        if "error" in data:
            raise RpcError(data["error"])
        return data["result"]


@dataclass
class RpcError(Exception):
    error: dict

    @property
    def revert_data(self) -> str:
        d = self.error.get("data")
        return d if isinstance(d, str) else (d or {}).get("data", "") if isinstance(d, dict) else ""


class Chain:
    def __init__(self, rpc: Rpc):
        self.rpc = rpc

    def send(self, sender: str, to: str, data: bytes) -> dict:
        tx = {"from": sender, "to": to, "data": "0x" + data.hex()}
        h = self.rpc.call("eth_sendTransaction", [tx])
        # Anvil's automine can answer eth_sendTransaction before the block is sealed, so the receipt may be
        # null for a moment; wait for it (bounded) instead of assuming it exists.
        receipt = self.rpc.call("eth_getTransactionReceipt", [h])
        deadline = time.monotonic() + 10
        while receipt is None and time.monotonic() < deadline:
            time.sleep(0.05)
            receipt = self.rpc.call("eth_getTransactionReceipt", [h])
        if receipt is None:
            raise RuntimeError(f"transaction not mined within 10 s: {h}")
        if receipt["status"] != "0x1":
            raise RuntimeError(f"transaction reverted: {h}")
        return receipt

    def try_send(self, sender: str, to: str, data: bytes) -> str | None:
        """Simulate first (eth_call) to read the revert data; send only if the call would succeed.

        Returns None when the transaction was mined successfully, otherwise the revert data (hex).
        """
        tx = {"from": sender, "to": to, "data": "0x" + data.hex()}
        try:
            self.rpc.call("eth_call", [tx, "latest"])
        except RpcError as e:
            return e.revert_data or str(e.error)
        self.send(sender, to, data)
        return None

    def view(self, to: str, data: bytes, types: list[str]) -> tuple:
        out = self.rpc.call("eth_call", [{"to": to, "data": "0x" + data.hex()}, "latest"])
        return decode(types, bytes.fromhex(out[2:]))

    def timestamp(self) -> int:
        return int(self.rpc.call("eth_getBlockByNumber", ["latest", False])["timestamp"], 16)


def call(sig: str, types: list[str], args: list) -> bytes:
    return selector(sig) + encode(types, args)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--registry", default=os.environ.get("LAB_ASSET_REGISTRY"))
    ap.add_argument("--rv", default=os.environ.get("LAB_RESERVE_VERIFICATION"))
    ap.add_argument("--ids", default=os.environ.get("LAB_IDENTITY_REGISTRY"))
    ap.add_argument("--token", default=os.environ.get("LAB_RWA_CONTRACT"))
    args = ap.parse_args()
    settings = Settings()  # CTL-33: refuses a non-local RPC URL or non-lab chain id
    rpc = Rpc(settings.rpc_url)
    chain_id = int(rpc.call("eth_chainId", []), 16)
    if chain_id != settings.expected_chain_id:
        raise SystemExit(f"unexpected chain id {chain_id}")
    c = Chain(rpc)
    accts = rpc.call("eth_accounts", [])
    admin, asset_mgr, registrar, kyc, minter, compliance_officer, relayer = accts[:7]
    wallets = {inv: accts[7 + i] for i, inv in enumerate(["INV-0001", "INV-0002", "INV-0004"])}
    reg_addr, rv, ids, token = (
        to_checksum_address(a) for a in (args.registry, args.rv, args.ids, args.token)
    )

    results: list[tuple[str, bool, str]] = []

    def check(tid: str, ok: bool, detail: str) -> None:
        results.append((tid, ok, detail))
        print(f"{'PASS' if ok else 'FAIL'}  {tid}  {detail}")

    # 1. Asset register: register every not-yet-matured fictional asset.
    now = c.timestamp()
    refs = assets()
    for code, ref in sorted(refs.items()):
        if ref.maturity > now:
            c.send(
                asset_mgr,
                reg_addr,
                call(
                    "registerAsset(bytes32,uint64,uint16)",
                    ["bytes32", "uint64", "uint16"],
                    [code_id(code), ref.maturity, ref.haircut_bps],
                ),
            )
            if not ref.eligible:
                c.send(
                    asset_mgr,
                    reg_addr,
                    call("setEligible(bytes32,bool)", ["bytes32", "bool"], [code_id(code), False]),
                )
    (eligible,) = c.view(
        reg_addr, call("isEligible(bytes32)", ["bytes32"], [code_id("SIM-GB-2031")]), ["bool"]
    )
    check("E2E-P2-01", eligible, "fictional assets registered; SIM-GB-2031 eligible on-chain")

    # 2. Custodian attestation signed off-chain, relayed by an unprivileged account.
    as_of = c.timestamp() - 60
    stmt = statement_from_book(as_of)
    pkg = attest(stmt, Domain(chain_id, rv), sequence=1)
    att = pkg.attestation
    att_tuple = (att.sequence, att.as_of, att.record_count, att.merkle_root, att.eligible_reserve_value)
    submit = call(
        "submitAttestation((uint64,uint64,uint32,bytes32,uint256),bytes)",
        ["(uint64,uint64,uint32,bytes32,uint256)", "bytes"],
        [att_tuple, pkg.signature],
    )
    err = c.try_send(relayer, rv, submit)
    value, fresh = c.view(rv, selector("attestedReserves()"), ["uint256", "bool"])
    check(
        "E2E-P2-02",
        err is None and fresh and value == att.eligible_reserve_value,
        f"signed attestation accepted on-chain: {value} base units, fresh={fresh}",
    )

    # 3. Replay of the same attestation is refused.
    err = c.try_send(relayer, rv, submit)
    check(
        "E2E-P2-03",
        err is not None and selector("ReserveVerification__UnexpectedSequence(uint64,uint64)").hex() in err,
        "replayed attestation refused",
    )

    # 4. Holding proof verifies on-chain for an eligible position.
    h = stmt.positions[2]
    hv = h.abi_values()
    (ok,) = c.view(
        rv,
        call(
            "verifyHolding((bytes32,bytes32,bytes32,uint256,uint256),bytes32[])",
            ["(bytes32,bytes32,bytes32,uint256,uint256)", "bytes32[]"],
            [hv, pkg.proof_for(h)],
        ),
        ["bool"],
    )
    check(
        "E2E-P2-04",
        ok,
        f"Merkle proof for {h.position_code} ({h.asset_code}) verifies against the signed root",
    )

    # 5. Onboard investors with salted references and KYC claims.
    people = {r["investor_id"]: InvestorRecord(**r) for r in investors_data()["investors"]}
    salts = {}
    for inv, wallet in wallets.items():
        salts[inv] = new_salt()
        r = registration(people[inv], wallet, salts[inv])
        c.send(
            registrar,
            ids,
            call(
                "registerIdentity(address,bytes32,uint16)",
                ["address", "bytes32", "uint16"],
                [r.wallet, r.identity_ref, r.country],
            ),
        )
        for cl in kyc_claims(people[inv], salts[inv], kyc_case_id=f"KYC-{inv}", now=c.timestamp()):
            c.send(
                kyc,
                ids,
                call(
                    "issueClaim(bytes32,uint8,bytes32,uint64)",
                    ["bytes32", "uint8", "bytes32", "uint64"],
                    [cl.identity_ref, cl.topic, cl.claim_ref, cl.expires_at],
                ),
            )
    verified = {
        inv: c.view(ids, call("isVerified(address)", ["address"], [w]), ["bool"])[0]
        for inv, w in wallets.items()
    }
    check(
        "E2E-P2-05",
        verified == {"INV-0001": True, "INV-0002": True, "INV-0004": False},
        f"professional investors verified, retail not: {verified}",
    )

    # 6. Reserve-gated mint: within reserves succeeds, beyond reserves is refused.
    a, b, retail = wallets["INV-0001"], wallets["INV-0002"], wallets["INV-0004"]
    mint = lambda to, amt: call("mint(address,uint256)", ["address", "uint256"], [to, amt])  # noqa: E731
    first = att.eligible_reserve_value // 2
    ok_mint = c.try_send(minter, token, mint(a, first)) is None
    err = c.try_send(minter, token, mint(b, att.eligible_reserve_value - first + 1))
    check(
        "E2E-P2-06",
        ok_mint
        and err is not None
        and selector("ReserveVerification__InsufficientReserves(uint256,uint256)").hex() in err,
        "mint of 50% of reserves accepted; mint taking supply 1 unit above reserves refused",
    )

    # 7. Transfers: eligible -> eligible works; eligible -> retail (KYC only) refused.
    xfer = lambda to, amt: call("transfer(address,uint256)", ["address", "uint256"], [to, amt])  # noqa: E731
    ok_x = c.try_send(a, token, xfer(b, 1_000_000)) is None
    err = c.try_send(a, token, xfer(retail, 1_000_000))
    check(
        "E2E-P2-07",
        ok_x and err is not None and selector("RWAToken__TransferNotCompliant(uint8)").hex() in err,
        "transfer to eligible investor accepted; to retail investor refused (CTL-09)",
    )

    # 8. After the freshness window passes, issuance stops.
    rpc.call("evm_increaseTime", [24 * 3600 + 1])
    rpc.call("evm_mine", [])
    err = c.try_send(minter, token, mint(a, 1))
    check(
        "E2E-P2-08",
        err is not None and selector("ReserveVerification__NoFreshAttestation()").hex() in err,
        "mint refused once the attestation is older than 24 h",
    )

    # 9. Register of record rebuilt from Transfer events equals on-chain balances.
    logs = rpc.call(
        "eth_getLogs",
        [{"address": token, "fromBlock": "0x0", "toBlock": "latest", "topics": [TRANSFER_TOPIC]}],
    )
    events = [
        TransferEvent(
            int(lg["blockNumber"], 16),
            int(lg["logIndex"], 16),
            "0x" + lg["topics"][1][-40:],
            "0x" + lg["topics"][2][-40:],
            int(lg["data"], 16),
        )
        for lg in logs
    ]
    register = Register({w.lower(): inv for inv, w in wallets.items()})
    register.apply_all(events)
    balances = {
        w: c.view(token, call("balanceOf(address)", ["address"], [w]), ["uint256"])[0]
        for w in wallets.values()
    }
    (supply,) = c.view(token, selector("totalSupply()"), ["uint256"])
    breaks = holder_breaks(register, balances)
    check(
        "E2E-P2-09",
        not breaks and register.total == supply and not register.issues,
        f"{len(events)} Transfer events applied; register total {register.total} = supply {supply}; 0 breaks",
    )

    # 10. Independent reconciliation of the same statement, attestation and supply is clean.
    report = reconcile(
        stmt, custody_book(), refs, now=as_of + 60, total_supply=supply, register_total=register.total
    )
    check(
        "E2E-P2-10",
        report.clean,
        f"reconciliation clean; coverage {report.coverage_bps / 100:.2f}% of supply",
    )

    failures = sum(not ok for _, ok, _ in results)
    print(f"\n{len(results) - failures} passed, {failures} failed (chain id {chain_id})")
    return failures


if __name__ == "__main__":
    sys.exit(main())
