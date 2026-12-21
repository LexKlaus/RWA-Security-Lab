# Module 04 - Wallet and Transaction Signing Security

> **Status: implemented in Phase 3 (2026-12-21).** All results below come from executed runs; raw outputs are in
> [`docs/reports/phase-3-evidence/`](../docs/reports/phase-3-evidence/). Every issuer, approver, investor and key in
> this module is fictional. The "HSM" is a Python simulation. Nothing here is investment, legal or audit advice.

## 1. Executive Summary

Issuing a tokenized bond is a signing problem: whoever controls the signature that reaches the token controls supply.
This module replaces "one minter key" with three layers and attacks each one:

- **M-of-N on-chain** (CTL-03). `ApprovalQuorum` executes a call only with EIP-712 signatures from at least 2 of 3
  approvers, submitted by a registered requester who is never an approver. In the governed deployment it holds the
  token's `MINTER_ROLE` and is the only proposer of the governance timelock (Module 05).
- **Signature integrity** (CTL-04). Each approval covers the target, the exact calldata hash, the requester, a
  single-use nonce and a deadline; the EIP-712 domain binds chain id and contract address. Duplicates, unsorted
  sets, malleable (high-s) and malformed signatures are refused.
- **What you see is what you sign** (CTL-05, CTL-36). Each approver signs through a simulated HSM that decodes the
  calldata itself, including the call nested inside a timelock `schedule`, and refuses if it differs in any field
  from the intent the approver was shown. It enforces an allow-list, amount and daily limits, deadline bounds and
  no-equivocation, and has no API that signs an arbitrary hash.

Results: 33 Solidity tests (unit, fuzz, naive-verifier exploits, Python-to-Solidity fixture), 31 Python tests, a
10-step Anvil end-to-end run shared with Module 05, and 5 mutants of this module's controls, all killed.

The most useful finding is a demonstration rather than a bug: the **naive verifier** that many early contracts used
(`ecrecover` over `keccak256(to, amount)`) accepted one approval five times, on two other deployments, on another
chain, in a malleable form, ten years later, and with an all-zero signature when its signer was unset.

## 2. Business Context

Example Issuer Bank (fictional) issues `sEXB` after settlement of a primary subscription. Its operating model, which
mirrors a bank payment-release process, requires a maker (the Issuer's operations desk) and two of three checkers
(Governance Administrators) to release any issuance or configuration change.

| Stakeholder | What they need from this module |
|---|---|
| Issuer operations (maker) | A way to request issuance that cannot be executed without checkers |
| Approvers (checkers) | Confidence that what they approve is exactly what executes |
| Security / key management | Keys that cannot be extracted through the signing service, and a policy that limits damage |
| Auditor / supervisor | Evidence of who requested, who approved and what executed |

## 3. Technical Background

- **EIP-712.** Typed structured data hashing: `digest = keccak256(0x1901 || domainSeparator || structHash)`. The
  domain (`name`, `version`, `chainId`, `verifyingContract`) prevents a signature for one chain or contract from
  being valid on another. OpenZeppelin's `EIP712` recomputes the separator if the chain id changes (fork safety).
- **The signed struct.** `Operation(address target, bytes32 dataHash, address requester, uint256 nonce, uint64
  deadline)`. `dataHash = keccak256(calldata)`, so an approval authorises one exact call.
- **ECDSA pitfalls.** Raw `ecrecover` returns `address(0)` on invalid input and accepts both `s` and `n - s`.
  OpenZeppelin `ECDSA.tryRecover` rejects high-s and wrong lengths and reports why.
- **Duplicate detection.** Requiring signer addresses in strictly increasing order makes "same approver twice"
  impossible to count, in O(n) without storage.
- **Single-sig vs multisig vs MPC vs HSM.**

| Model | Where the key lives | Strength | Weakness | Lab |
|---|---|---|---|---|
| Single-sig EOA | One private key | Simple | One compromise = full control (TM-001) | Phase 2 minter, now removed from governed deployment |
| On-chain multisig (this module) | N independent keys, M required on-chain | Policy enforced by the contract; transparent | Approvers can still be tricked into signing (blind signing) | `ApprovalQuorum` |
| MPC / threshold signatures | Key shares; one ordinary signature produced jointly | No single full key; cheaper on-chain | Policy lives off-chain in the MPC service; harder to audit | Not built; compared only |
| HSM | Key generated and used inside tamper-resistant hardware | Key extraction very hard; policy can run in the device | Blind signing still possible if the device signs opaque hashes | Simulated (`SimulatedHsmSigner`) |

## 4. System Architecture

```mermaid
sequenceDiagram
    participant ISS as Issuer (requester)
    participant WF as Approval workflow
    participant HSM as Approver signer (simulated HSM) x3
    participant Q as ApprovalQuorum
    participant TOK as RWAToken
    ISS->>WF: submit(intent shown to approvers, operation = target + calldata + nonce + deadline)
    WF->>HSM: approve(request)
    HSM->>HSM: policy: chain, quorum, target, function, limits, deadline
    HSM->>HSM: decode calldata, must equal the intent (incl. nested timelock call)
    HSM-->>WF: EIP-712 signature (or refusal + audit entry)
    WF->>WF: distinct approvers, threshold, sort by address
    ISS->>Q: execute(target, calldata, nonce, deadline, signatures)
    Q->>Q: requester? target allowed? deadline? nonce unused? 2 distinct approvers?
    Q->>TOK: mint(to, amount)
    TOK-->>Q: Issued(to, amount, by = quorum)
    Q-->>ISS: OperationExecuted(digest, requester, target, selector, approvers)
```

| Component | Code | Role |
|---|---|---|
| `ApprovalQuorum` | [`contracts/src/governance/ApprovalQuorum.sol`](../contracts/src/governance/ApprovalQuorum.sol) | On-chain M-of-N, EIP-712 verification, nonce/deadline, allow-list |
| EIP-712 encoding | [`backend/app/crypto/approval.py`](../backend/app/crypto/approval.py) | Same digest in Python (cross-language tested) |
| Simulated HSM signer | [`backend/app/services/signer.py`](../backend/app/services/signer.py) | Policy engine, calldata decoding, content verification, key isolation |
| Approval workflow | [`backend/app/services/approvals.py`](../backend/app/services/approvals.py) | Maker-checker state machine, bundle ordering |
| Fixture tool | [`backend/app/tools/approval_fixture.py`](../backend/app/tools/approval_fixture.py) | Python-signed approvals replayed by Foundry |
| Naive verifier (test only) | [`contracts/test/signatures/NaiveSignedMinter.sol`](../contracts/test/signatures/NaiveSignedMinter.sol) | The "before" picture; never deployable |

## 5. Security Threats

| Threat | Description | Inherent | How this module tests it |
|---|---|---|---|
| TM-013 | Signature replay across transactions, chains or contracts | 15 High | SIG-SC-07, 11, 12, 13; SIG-SC-N1/N2; E2E-P3-05 |
| TM-014 | Approver signs a different transaction than displayed (blind signing) | 15 High | SIG-SC-08, F1; SGN-PY-02..04; APR-PY-08; E2E-P3-03 |
| TM-015 | Insufficient or duplicate approvals counted as quorum | 15 High | SIG-SC-02..06; APR-PY-02/03; E2E-P3-06 |
| TM-016 | Extraction of signing keys from the signer | 15 High | SGN-PY-13/14/16 (simulation only, see section 12) |
| TM-017 | Signer used as an oracle to sign arbitrary payloads | 15 High | SGN-PY-05..08, 13, 15 |
| TM-001 | Unauthorised minting through a compromised minter key | 15 High | Minter is now the quorum: one key cannot mint (SIG-SC-02, RBAC-SC-01) |

## 6. Security Assumptions

1. Approver keys are independent: different people, devices and locations. In the lab they are derived from public
   labels (`rwa-lab:simulated-approver-key:1..3`) so runs are reproducible; they protect nothing real.
2. The intent shown to an approver comes from a trusted display path (in a real HSM, the device's own screen).
   The simulation receives it as data; content verification is only as good as that path.
3. The requester's account is protected separately; a stolen requester key alone cannot execute anything.
4. The timelock and quorum contracts are deployed once on the lab chain (31337) and not upgradeable (ADR-0012).
5. Anvil has instant finality; transaction ordering attacks are out of scope for this module.

## 7. Security Controls

| Control | Status | What was built | Evidence |
|---|---|---|---|
| CTL-03 Multi-party (M-of-N) approval | **implemented** | 2-of-3 quorum on-chain; requester/approver disjoint; membership only via quorum; off-chain maker-checker workflow | SIG-SC-01..06, 16, 19, 21, 22, F3; APR-PY-01..09; E2E-P3-04/06; MUT-11, MUT-15 |
| CTL-04 EIP-712 with nonce, expiry, domain separation | **implemented** | Typed `Operation`, per-requester nonce, deadline <= 7 days, chain + contract domain, low-s, sorted signers | SIG-SC-07..15, F1, F2; SIG-SC-N1..N5; SIG-X-01..03; SIG-PY-20..31; E2E-P3-05; MUT-12..14 |
| CTL-05 Transaction content verification | **implemented** | Signer decodes calldata (and nested timelock calls) and refuses any difference from the shown intent | SGN-PY-02..04; APR-PY-08; E2E-P3-03 |
| CTL-36 Key isolation and signer policy engine | partial | Allow-listed contracts/functions, amount and daily limits, deadline bounds, anti-equivocation, no generic signing API, key never exposed via the object | SGN-PY-01..16. Isolation is simulated in Python; a real HSM/MPC is required for production |

## 8. Test Environment

| Item | Version / setting |
|---|---|
| Foundry / solc / EVM | v1.10.1 / 0.8.39 / osaka; OpenZeppelin v5.7.0 (`EIP712`, `ECDSA`, `ReentrancyGuard`); forge-std v1.18.0 |
| Fuzz (CI profile) | 1024 runs per fuzz test; fixed seed `0x5241` |
| Python | 3.13, uv-locked; eth-account 0.14.0, eth-abi 6.0.0, eth-utils 6.0.0 |
| Chain | Local Anvil, chain id 31337 |
| Where run | Cloud sandbox (Linux x86_64), 2026-12-21. Lex's Windows machine: not yet ([how](../docs/RUNNING_TESTS.md)) |

Reproduce: `make test` or, on Windows with only Docker, `docker compose --profile tests run --rm --build tests`;
with the stack up, `make e2e-phase3`; `make mutation`; `make approval-fixture` regenerates the fixture.

## 9. Security Test Cases

| Test ID | Security objective | Threat | Preconditions | Expected behaviour | Actual behaviour | Evidence | Status | Remediation recommendation |
|---|---|---|---|---|---|---|---|---|
| SIG-SC-01 | 2-of-3 approval executes and is attributable | - | Governed deployment, fresh reserves | Mint; `OperationExecuted` with both approvers; `Issued(by=quorum)` | As expected | [forge-test.txt](../docs/reports/phase-3-evidence/forge-test.txt) | Pass | - |
| SIG-SC-02 | One approval is not a quorum | TM-015 | 1 valid signature | `BelowThreshold(1,2)` | As expected | same | Pass | - |
| SIG-SC-03/04 | Same approver twice / unsorted set refused | TM-015 | 2 signatures | `SignersNotStrictlyIncreasing` | As expected | same | Pass | - |
| SIG-SC-05 | Non-approver signature does not count | TM-015 | Outsider key | `NotApprover(outsider)` | As expected | same | Pass | - |
| SIG-SC-06 | Requester can never approve own request | TM-015 | Requester key | `RoleConflict` / `NotApprover` | As expected | same | Pass | - |
| SIG-SC-07 | Replay refused | TM-013 | Executed once | `NonceUsed` | As expected | same | Pass | - |
| SIG-SC-08 | Changed amount or recipient refused | TM-014 | Valid approvals | `NotApprover(<recovered>)` | As expected | same | Pass | - |
| SIG-SC-09/10 | Expired, or deadline > 7 days, refused | TM-013 | - | `Expired` / `DeadlineTooFar` | As expected | same | Pass | - |
| SIG-SC-11 | Signed for chain 31338, used on 31337 | TM-013 | Domain switch | Separator differs; refused | As expected | same | Pass | - |
| SIG-SC-12 | Signed for quorum A, used on quorum B | TM-013 | Same approvers | Refused | As expected | same | Pass | - |
| SIG-SC-13 | Approval bound to requester | TM-013 | Second requester | Refused | As expected | same | Pass | - |
| SIG-SC-14 | Malleable high-s twin refused | TM-013 | `ecrecover` accepts it | `InvalidSignature(1, InvalidSignatureS, s')` | As expected | same | Pass | - |
| SIG-SC-15 | 64-byte and all-zero signatures refused | TM-015 | - | `InvalidSignature` with reason | As expected | same | Pass | - |
| SIG-SC-16/17 | Only requesters submit; only allow-listed targets | TM-017 | Valid approvals | `NotRequester` / `TargetNotAllowed` | As expected | same | Pass | - |
| SIG-SC-18 | Requester withdraws collected approvals | TM-013 | Unused nonce | `NonceCancelled`; later use refused | As expected | same | Pass | - |
| SIG-SC-19 | Membership/threshold only via quorum, bounded | TM-015 | - | `OnlySelf`; threshold 1 and below-count refused | As expected | same | Pass | - |
| SIG-SC-20 | Failed call reverts all and keeps nonce | - | Mint above reserves | Bubbled error; nonce unused; later succeeds | As expected | same | Pass | - |
| SIG-SC-21 | Removed approver's outstanding signature is void | TM-016 | Signed before removal | `NotApprover` | As expected | same | Pass | - |
| SIG-SC-22 | Unsafe constructor setups refused | TM-015 | - | Conflict, threshold 1, non-lab chain refused | As expected | same | Pass | - |
| SIG-SC-F1..F3 | Fuzz: any byte flip; exactly-once; outsider keys | TM-013/014/015 | 1024 runs each | No counter-example | None found | same | Pass | - |
| SIG-SC-N1..N5 | Naive verifier: replay, cross-contract/chain, malleability, zero signer, no expiry | TM-013/014 | Test-only contract | Exploits succeed on naive, fail on quorum | As expected | same | Pass | Never use raw `ecrecover` over packed data |
| SIG-X-01..03 | Python and Solidity agree; Python bundle executes; bound to calldata | TM-013/014 | [fixture](../contracts/test/fixtures/approval-operation.json) | Same separator and digest; mint executes; +1 unit refused | As expected | same | Pass | - |
| SGN-PY-01 | Matching request signed; signature recovers | - | Policy | Signed, audited | As expected | [pytest-backend.txt](../docs/reports/phase-3-evidence/pytest-backend.txt) | Pass | - |
| SGN-PY-02/03 | Blind signing refused (recipient, amount) | TM-014 | Tampered calldata | `CONTENT_MISMATCH` with field | As expected | same | Pass | - |
| SGN-PY-04 | Nested timelock call verified | TM-014 | Shown "unpause", scheduled signer rotation | `CONTENT_MISMATCH` | As expected | same | Pass | - |
| SGN-PY-05..08 | Target, function, schedulable call, delay allow-list | TM-017 | - | Specific refusal codes | As expected | same | Pass | - |
| SGN-PY-09/10 | Per-operation and daily limits; deadline bounds | TM-001 | Clock | Refused; next day allowed | As expected | same | Pass | - |
| SGN-PY-11 | Wrong chain or quorum refused; mainnet inexpressible | TM-013 | - | Refused | As expected | same | Pass | - |
| SGN-PY-12 | No two different operations under one nonce | TM-014 | - | `NONCE_ALREADY_SIGNED`; same content idempotent | As expected | same | Pass | - |
| SGN-PY-13 | No generic signing API | TM-017 | - | Public API = address, approve, audit_log, label, policy | As expected | same | Pass | - |
| SGN-PY-14/16 | Key not in attributes, repr, logs, errors; no pickle/copy | TM-016 | - | Not found; TypeError | As expected | same | Pass | Real HSM/MPC for production |
| SGN-PY-15 | Truncated calldata refused | TM-017 | - | `UNDECODABLE` | As expected | same | Pass | - |
| APR-PY-01..09 | Workflow: 2-of-3 bundle sorted; below threshold; duplicate once; self-approval; outsider; requester checks; expiry; tampered request gets 0 signatures; closed states | TM-014/015 | - | As specified | As expected | same | Pass | - |
| SIG-PY-20..31 | Typehash; every field changes digest; key derivation equals Foundry; ordering; fixture drift; fixture recovers | TM-013 | - | As specified | As expected | same | Pass | - |
| E2E-P3-03..06 | On Anvil: tampered request refused by all 3 signers; 2-of-3 mint; replay; single approval | TM-013/014/015 | Local Anvil | As specified | 4/4 pass | [e2e-phase3.txt](../docs/reports/phase-3-evidence/e2e-phase3.txt) | Pass | - |
| MUT-11..15 | Removing each signature control fails the suite | All | Mutation script | Killed | 5/5 killed | [mutation-check.txt](../docs/reports/phase-3-evidence/mutation-check.txt) | Pass | - |

## 10. Expected Results

- An operation executes only with signatures from at least two distinct registered approvers over exactly that
  target, calldata, requester, nonce and deadline, on this chain and this contract, before the deadline, once.
- Every variant (replay, other chain, other contract, other requester, changed byte, duplicate, unsorted, malleable,
  malformed, expired, over-long validity) is refused with a specific error.
- No approver device signs calldata that differs from what its approver was shown, or anything outside its policy.

## 11. Actual Results

Executed on 2026-12-21 in the cloud sandbox. See [PROGRESS.md §3c](../PROGRESS.md) for the whole-project table.

| Suite | Result |
|---|---|
| Module 04 Solidity (ApprovalQuorum 25, naive exploits 5, cross-language 3) | **33 passed**, 0 failed (fuzz 1024 runs each in the CI profile) |
| Module 04 Python (signer 16, workflow 9, crypto/fixture 6) | **31 passed**, 0 failed |
| Anvil end-to-end E2E-P3-03..06 | 4 passed (whole run 10/10) |
| Mutation check MUT-11..15 | 5 of 5 killed |
| Slither 0.11.6 | 0 High/Medium; Low/informational items triaged in [slither.txt](../docs/reports/phase-3-evidence/slither.txt) |

Findings during development (real, not staged):

1. **Slither could not analyse `ReentrancyGuardTransient`** (transient storage, "Impossible to generate IR") and
   also flagged the ignored third return value of `ECDSA.tryRecover` as `unused-return` (Medium), which failed the
   CI gate. The quorum now uses the classic `ReentrancyGuard` (full analysis coverage) and reports the ECDSA error
   reason and detail in `InvalidSignature(index, reason, detail)`, which is also more useful to an operator.
2. **The approval negatives first all passed** (no red phase), which proves nothing on its own. The mutation check
   was extended (MUT-11..15) and each mutant was killed, showing the tests do depend on each check.
3. One test helper initially read a role constant inside `vm.expectRevert(...)` after `vm.prank`, so the prank was
   consumed by the view call (three Module 05 tests failed for the wrong reason). Constants are now read first.

## 12. Residual Risks

- **Key isolation is simulated.** Anyone with code execution in the signer process can read the closure. A real
  deployment needs keys generated in an HSM or split by MPC, with the policy evaluated inside that boundary.
- **The display path is trusted.** If the system that renders the intent to the approver is compromised along with
  the requester, content verification compares two forged things. Real HSMs show the decoded call on their own
  screen; the lab cannot simulate that trust boundary.
- **Approver collusion.** Two of three approvers can approve anything within policy; the timelock delay (Module 05)
  and monitoring (Module 10, CTL-29) are the next lines. TM-013..017 keep their inherent ratings in the register
  until CTL-28/29 (audit log, monitoring) are implemented.
- **Policy completeness.** The allow-list covers the functions the lab uses; a new function needs an explicit
  policy change, which is the desired failure mode but an operational cost.
- **Liveness.** If two approvers are unavailable, nothing executes. Approver replacement itself needs the quorum.

## 13. Financial Institution Implications

- Treat smart-contract issuance like payment release: **maker-checker enforced by the system**, not by procedure.
  Putting the threshold on-chain means a compromised back office cannot bypass it.
- **Blind signing is the realistic attack** on multisig, not breaking cryptography. Approval tools must decode and
  show exactly what will execute, including nested and batched calls, and refuse on mismatch.
- Signing keys belong in HSM or MPC custody with **policy at the key** (allow-lists, limits, velocity), mirroring
  payment limits and dual control in treasury systems.
- Keep approvals short-lived and single-use; long-lived pre-signed approvals are bearer instruments.

## 14. References

- EIP-712 Typed structured data hashing and signing; EIP-2 (low-s); OpenZeppelin Contracts v5.7.0 (`EIP712`,
  `ECDSA`, `ReentrancyGuard`)
- OWASP SCSVS (CRYPTO, AUTH); ISO/IEC 27001:2022 Annex A 5.3, 8.2, 8.24; NIST CSF 2.0 PR.AA, PR.DS
- Lab: [ADR-0010](../docs/architecture/adr/ADR-0010-m-of-n-approval-quorum.md), [Module 05](../05-access-control/README.md),
  [threat model](../THREAT_MODEL.md), [running the tests](../docs/RUNNING_TESTS.md)

## 15. LinkedIn Article Draft

See [docs/articles/04-signature-security.md](../docs/articles/04-signature-security.md) (300-500 words, length
checked by REPO-11).
