# Module 02 - Proof of Reserve and Asset Integrity

> **Status: implemented in Phase 2 (2026-12-20).** All results below come from executed runs; raw outputs are in
> [`evidence/`](evidence/) and [`docs/reports/phase-2-evidence/`](../docs/reports/phase-2-evidence/).
> Every issuer, custodian, bond, price and investor is fictional. Nothing here is investment, legal or audit advice.

## 1. Executive Summary

A tokenized bond is only as good as the link between tokens in circulation and bonds in custody. This module
builds that link for the lab's simulated programme and attacks it:

- The simulated custodian (Example Custody Trust) commits every holding to a **Merkle tree** and signs an
  **EIP-712 attestation** of the root, the record count, the eligible reserve value and a timestamp.
- `ReserveVerification` accepts an attestation only if the custodian key signed it, its sequence number is the next
  one, it is newer than the last and younger than the freshness window. `RWAToken.mint` refuses any issuance that
  would take supply above fresh attested reserves (CTL-11, CTL-12).
- An **independent reconciliation** recomputes reserves from the custodian's lines, the issuer's own custody book,
  the asset register and reference prices, and flags missing, duplicated, inconsistent and outdated records
  (CTL-13). It also reconciles the token ledger with the off-chain **register of record** (CTL-34, CTL-42).

Results: 24 Solidity tests specific to this module plus the shared token and invariant suites, 44 Python tests
including a real PostgreSQL schema run, a 10-step end-to-end run on the local Anvil chain, and 12 reconciliation scenarios (11 attacks
and an honest baseline), all passing. A mutation check shows that switching off any of the reserve controls makes the suite fail.

The most important finding is a limit, not a bug: **a custodian that inflates prices consistently passes every
cryptographic check** (scenario S02-07). Proof of reserve proves inclusion and authenticity, not value or
completeness. Only independent valuation caught it.

## 2. Business Context

Example Issuer Bank issues a permissioned token (`sEXB`, 6 decimals, 1 unit = 1 unit of face value in the
fictional Lab Currency Unit) backed by simulated government bonds held in segregated accounts at Example Custody
Trust. Programme terms (fictional) promise that supply never exceeds the haircut value of eligible bonds, that the
custodian reports daily, and that the issuer's off-chain register decides ownership ([ADR-0009](../docs/architecture/adr/ADR-0009-register-of-record.md)).

| Stakeholder | What they need from this module |
|---|---|
| Investors | Assurance that their tokens are backed; ability to check a holding is in the attested set |
| Issuer | Issuance that cannot outrun reserves, even if an operator makes a mistake |
| Custodian | A clear, minimal statement of what its signature asserts |
| Auditor / supervisor | Independent recomputation, exception reports, evidence trail |

## 3. Technical Background

- **Merkle commitment.** Each statement line becomes a leaf
  `keccak256(keccak256(abi.encode(positionId, assetId, accountId, quantity, marketValue)))`. Leaves are hashed
  twice, as in OpenZeppelin's StandardMerkleTree, so a 64-byte inner node can never pose as a leaf. Inner nodes hash
  the sorted pair, which OpenZeppelin `MerkleProof` verifies without left/right flags.
- **EIP-712 typed signature.** The custodian signs
  `ReserveAttestation(bytes32 custodianId, uint64 sequence, uint64 asOf, uint32 recordCount, bytes32 merkleRoot,
  uint256 eligibleReserveValue)` under a domain bound to chain id 31337 and the verifier's address. OpenZeppelin
  `ECDSA` rejects high-s (malleable) signatures.
- **Eligibility and haircut.** `AssetRegistry` holds only an opaque asset id, maturity, haircut and an on/off
  switch. A matured or switched-off bond counts zero. Eligible value = market value x (1 - haircut), floored per
  position, computed identically in Solidity and Python.
- **What the chain cannot do.** It never sees the lines, so it cannot sum them. The total is signed by the
  custodian and checked off-chain by recomputation ([ADR-0008](../docs/architecture/adr/ADR-0008-reserve-attestation-design.md)).

## 4. System Architecture

```mermaid
sequenceDiagram
    participant CUS as Custodian (simulated)
    participant REC as Reconciliation service
    participant RV as ReserveVerification
    participant TOK as RWAToken
    participant REG as Register of record
    CUS->>CUS: statement lines -> Merkle root, eligible total
    CUS->>REC: statement + signed EIP-712 attestation
    REC->>REC: recompute total from book, asset register, prices
    REC-->>CUS: exceptions (missing, duplicate, inconsistent, stale)
    CUS->>RV: submitAttestation (any relayer)
    RV->>RV: signer, sequence, asOf, freshness checks
    TOK->>RV: requireBacked(totalSupply + amount) on every mint
    TOK-->>REG: Transfer events
    REG->>REC: per-investor holdings for ledger reconciliation
```

| Component | Code | Role |
|---|---|---|
| `AssetRegistry` | [`contracts/src/reserves/AssetRegistry.sol`](../contracts/src/reserves/AssetRegistry.sol) | Eligibility, maturity, haircut |
| `ReserveVerification` | [`contracts/src/reserves/ReserveVerification.sol`](../contracts/src/reserves/ReserveVerification.sol) | Attestation intake, freshness, `requireBacked`, holding proofs |
| `RWAToken.mint` | [`contracts/src/token/RWAToken.sol`](../contracts/src/token/RWAToken.sol) | Calls `requireBacked` before every mint |
| Merkle + EIP-712 | [`backend/app/crypto/`](../backend/app/crypto/) | Tree builder, proofs, typed-data signing, off-chain acceptance rules |
| Custodian simulator | [`backend/app/services/custodian.py`](../backend/app/services/custodian.py) | Statements and signed attestations |
| Reconciliation | [`backend/app/services/reconciliation.py`](../backend/app/services/reconciliation.py) | Independent recomputation and exception codes |
| Register sync | [`backend/app/services/register_sync.py`](../backend/app/services/register_sync.py) | Event-driven register of record |
| Schema and seed | [`backend/app/db/`](../backend/app/db/) | PostgreSQL tables; fictional seed from [`backend/app/data/`](../backend/app/data/) |
| Scenarios | [`backend/app/tools/por_scenarios.py`](../backend/app/tools/por_scenarios.py), [`scenarios/`](scenarios/README.md) | S02-01..12 |

## 5. Security Threats

| Threat | Description | Inherent | How this module tests it |
|---|---|---|---|
| TM-002 | Issuance not backed by eligible reserves | 15 High | Mint cap, shortfall halt, S02-02/06/11 |
| TM-003 | Forged or altered custodian holdings statement | 15 High | Wrong signer, tampered fields and leaves, S02-04/08/09 |
| TM-004 | Stale reserve attestation accepted as current | 16 High | Freshness at intake and at use, replay, rollback, S02-05/10 |
| TM-005 | Duplicate or double-counted reserve records | 12 High | Duplicate leaves refused, DUPLICATE_POSITION, S02-03 |
| TM-006 | Overstated assurance from proof-of-reserve | 12 High | S02-07 and S02-12 show what signatures cannot prove |
| TM-044 | On-chain balance diverges from legal ownership register | 15 High | Register sync, holder/supply breaks, E2E-P2-09 |

## 6. Security Assumptions

1. The custodian signing key is kept secret. In the lab it is derived from a **public label**
   (`rwa-lab:simulated-custodian-signing-key:v1`) so runs are reproducible; it protects nothing real.
2. The issuer's custody book and the asset register are maintained independently of the custodian.
3. Reference prices come from a source the custodian does not control (simulated by fixed prices in the seed).
4. The reserve administrator role is trustworthy until Phase 3 moves it behind a timelock and M-of-N approval.
5. Anvil has instant finality; re-orgs are Module 08's concern.
6. Block timestamps can drift by seconds; every time window here is hours or days.

## 7. Security Controls

| Control | Status | What was built | Evidence |
|---|---|---|---|
| CTL-11 Reserve-backed issuance | **implemented** | `requireBacked` in every `mint`; stale or insufficient attestation reverts | POR-SC-08..10, F3; TOK-SC-01..04, F2; INV-02; MUT-01, MUT-07; E2E-P2-06/08 |
| CTL-12 Signed, timestamped Merkle attestation with freshness window | **implemented** | EIP-712, sequence, monotonic `asOf`, bounded window, double-hashed leaves, low-s | POR-SC-01..07, 11..15, F1..F2; POR-X-01..05; POR-PY-01..15; MUT-04..06; E2E-P2-02..04 |
| CTL-13 Independent reconciliation and exception flags | **implemented** | 18 exception codes in four families plus attestation and ledger checks | POR-PY-20..23 (S02-01..12); E2E-P2-10 |
| CTL-34 Legal-technical reconciliation, transparent terms | partial | Ledger vs register reconciliation; token `NOTICE`; disclaimers in docs | POR-PY-40..44; TOK-SC-21. UI disclaimers: Module 09 |
| CTL-42 Register of record and event-driven sync | partial | ADR-0009; idempotent, gap-refusing sync; per-investor aggregation | POR-PY-40..44; E2E-P2-09. Scheduled job: Modules 09/10 |

Exception codes raised by the reconciler: `STALE_STATEMENT`, `FUTURE_DATED_STATEMENT` (outdated);
`MISSING_POSITION`, `UNEXPECTED_POSITION` (missing); `DUPLICATE_POSITION` (duplicated); `QUANTITY_MISMATCH`,
`POSITION_DETAIL_MISMATCH`, `UNKNOWN_ASSET`, `INELIGIBLE_ASSET`, `VALUATION_OUT_OF_TOLERANCE` (inconsistent);
`ATTESTATION_REJECTED`, `ATTESTATION_ROOT_MISMATCH`, `ATTESTATION_COUNT_MISMATCH`, `ATTESTATION_VALUE_OVERSTATED`,
`ATTESTATION_VALUE_UNDERSTATED`; `RESERVE_SHORTFALL`, `SUPPLY_REGISTER_BREAK`, `HOLDER_REGISTER_BREAK`.

## 8. Test Environment

| Item | Version / setting |
|---|---|
| Foundry / solc / EVM | v1.10.1 / 0.8.39 / osaka; OpenZeppelin v5.7.0; forge-std v1.18.0 |
| Fuzz / invariant (CI profile) | 1024 fuzz runs; invariants 256 runs x 32 calls; fixed seed `0x5241` |
| Python | 3.13, uv-locked; eth-account 0.14.0, eth-abi 6.0.0, eth-utils 6.0.0, hypothesis 6.177.1 |
| Database | PostgreSQL 18.7 (digest-pinned image), throwaway schema per test |
| Chain | Local Anvil, chain id 31337, unlocked development accounts |
| Where run | Cloud sandbox (Linux x86_64), 2026-12-20. Lex's Windows machine: not yet |

Reproduce: `make test` (unit, fuzz, invariant, Python); `make mutation`; with the stack up, `make e2e-phase2`.
Database tests run when `LAB_TEST_DATABASE_URL` points at a local PostgreSQL; otherwise they are reported as skipped.

## 9. Security Test Cases

| Test ID | Security objective | Threat | Preconditions | Expected behaviour | Actual behaviour | Evidence | Status | Remediation recommendation |
|---|---|---|---|---|---|---|---|---|
| POR-SC-01 | Accept a genuine attestation | - | Custodian key | Stored, event emitted, fresh | As expected | [forge-test.txt](../docs/reports/phase-2-evidence/forge-test.txt) | Pass | - |
| POR-SC-02 | Reject non-custodian signer | TM-003 | Attacker key | `InvalidSigner(attacker)` | As expected | same | Pass | - |
| POR-SC-03 | Reject value changed after signing | TM-003 | Signed attestation | Signature no longer matches | As expected | same | Pass | - |
| POR-SC-04 | Reject replay | TM-004 | Accepted seq 1 | `UnexpectedSequence(2,1)` | As expected | same | Pass | - |
| POR-SC-05 | Reject rollback to older, larger attestation even if re-signed with a new sequence | TM-004 | Two attestations | `NotNewer` | As expected | same | Pass | - |
| POR-SC-06 | Reject stale attestation at intake | TM-004 | Age > 24 h | `Stale` | As expected | same | Pass | - |
| POR-SC-07 | Reject future-dated attestation | TM-004 | `asOf` > now | `FutureDated` | As expected | same | Pass | - |
| POR-SC-08 | Accepted attestation expires at window + 1 s | TM-004 | Accepted | `isFresh` false, `requireBacked` reverts | As expected | same | Pass | - |
| POR-SC-09/10 | Supply cap; no attestation = no backing | TM-002 | - | Revert above reserves / with none | As expected | same | Pass | - |
| POR-SC-11 | Reject empty attestation | TM-003 | 0 records | `EmptyAttestation` | As expected | same | Pass | - |
| POR-SC-12 | Reject malleable signature | TM-003 | High-s variant | `ECDSAInvalidSignatureS` | As expected | same | Pass | - |
| POR-SC-13 | Signature bound to one deployment | TM-003 | Second verifier | Valid there, rejected here | As expected | same | Pass | - |
| POR-SC-14/15 | Admin functions restricted and bounded; rotated-out key worthless | TM-003 | - | Unauthorised revert; window 1 h..7 d | As expected | same | Pass | Move behind timelock (Phase 3) |
| POR-SC-16 | Matured / switched-off asset counts zero; haircut applied | TM-002 | Registered bond | 970,000 of 1,000,000 at 3%; 0 when off or matured | As expected | same | Pass | - |
| POR-SC-F1..F3 | Fuzz: any field change breaks signature; freshness boundary; supply cap | TM-002/003/004 | 1024 runs each | No counter-example | None found | same | Pass | - |
| POR-X-01..03 | Python and Solidity agree on domain, digest, signature, leaves and proofs | TM-003 | [fixture](../contracts/test/fixtures/reserve-attestation.json) | Python-signed attestation accepted; 5/5 proofs verify | As expected | same | Pass | - |
| POR-X-04 | Tampered holding fails on-chain proof (fuzz) | TM-003 | Fixture | Not included | As expected | same | Pass | - |
| POR-X-05 | Inner node cannot pose as a leaf | TM-003 | Fixture | Not included | As expected | same | Pass | - |
| TOK-SC-01..04, F2 | Mint capped by fresh reserves; shortfall halts; only minter | TM-002, TM-004 | Token deployed | Reverts as specified | As expected | same | Pass | - |
| INV-02 | No mint ever leaves supply above fresh reserves | TM-002 | 256 x 32 random calls | 0 violations | 0 | same | Pass | - |
| POR-PY-01..06 | Merkle: inclusion, tamper, duplicates, order, double hash | TM-003, TM-005 | hypothesis, 200 examples | All hold | As expected | [pytest-backend.txt](../docs/reports/phase-2-evidence/pytest-backend.txt) | Pass | - |
| POR-PY-10..15 | EIP-712 equals eth-account's generic encoder; off-chain acceptance rules | TM-003, TM-004 | - | Identical digest and signature; each bad case flagged | As expected | same | Pass | - |
| POR-PY-20 | Scenarios S02-01..12 raise exactly the expected codes | TM-002..006 | Fictional data | 12/12 match | 12/12 match | [reconciliation-scenarios.md](evidence/reconciliation-scenarios.md) | Pass | - |
| POR-PY-23 | Consistent price inflation passes all crypto checks, caught only by valuation | TM-006 | S02-07 | Only `VALUATION_OUT_OF_TOLERANCE` | As expected | same | Pass | Keep an independent price source |
| POR-PY-30/31 | Fixture and scenario report cannot drift from code | Doc drift | - | Equal to fresh render | Equal | pytest | Pass | `make por-fixture`, `make por-report` |
| POR-PY-40..44 | Register sync: build, replay-safe, gap refused, breaks found, recovery aggregated | TM-044 | - | As specified | As expected | pytest | Pass | - |
| POR-DB-01..05 | Schema applies once; seed fictional and idempotent; duplicates kept for detection; event PK; constraints | TM-005, TM-044 | PostgreSQL 18.7 | As specified | 5/5 pass | pytest | Pass | - |
| E2E-P2-01..10 | Whole flow on Anvil: assets, signed attestation, replay, proof, onboarding, capped mint, transfer rules, staleness, register, reconciliation | All | Local Anvil | 10/10 | 10/10 | [e2e-phase2.txt](../docs/reports/phase-2-evidence/e2e-phase2.txt) | Pass | - |
| MUT-01, 04..07 | Removing each reserve check makes tests fail | All | Mutation script | Killed | 5/5 killed | [mutation-check.txt](../docs/reports/phase-2-evidence/mutation-check.txt) | Pass | - |

Scenario catalogue: [scenarios/README.md](scenarios/README.md).

## 10. Expected Results

- Only a fresh attestation signed by the custodian key, with the next sequence number and a newer timestamp, is
  accepted; every other variant reverts with a specific error.
- No sequence of calls can mint beyond fresh attested reserves.
- Python and Solidity produce byte-identical digests, leaves and proofs.
- Each scenario raises exactly its expected exception codes; only the honest scenario is clean.
- Removing any reserve check makes at least one test fail.

## 11. Actual Results

Executed on 2026-12-20 in the cloud sandbox.

| Suite | Result |
|---|---|
| `FOUNDRY_PROFILE=ci forge test` (whole project) | **69 passed**, 0 failed; invariants 256 runs x 32 calls, 0 violations |
| Module 02 Solidity (ReserveVerification 19, cross-language 5) | 24 passed |
| Backend `uv run pytest` with PostgreSQL | **117 passed** (Module 02: 44, Module 03: 12, existing backend: 61) |
| Reconciliation scenarios | **12 of 12** matched |
| Anvil end-to-end | **10 passed**, 0 failed |
| Mutation check | **10 of 10** mutants killed (5 belong to this module) |
| Slither 0.11.6 | 0 High/Medium; 7 Low `timestamp` findings, triaged as accepted (windows of hours/days) |
| Semgrep (6 rules) / Gitleaks | 0 findings / no leaks |

Findings during development (real, not staged):

1. **My own scenario expectation was wrong.** S02-06 (matured bond swapped in) was first expected to raise
   `QUANTITY_MISMATCH`; the swap used the same quantity, so it correctly did not. The expectation was fixed, not the
   code. The scenario is caught by `POSITION_DETAIL_MISMATCH`, `INELIGIBLE_ASSET` and `ATTESTATION_VALUE_OVERSTATED`.
2. **Cheatcode ordering made six negative tests fail for the wrong reason.** `vm.expectRevert` applied to the
   helper's signing call instead of `submitAttestation`. Signing now happens before the expectation.
3. **An over-strict invariant sanity check failed** on runs where random calls happened to revoke everyone first;
   it was replaced by an explicit sanity test, keeping the invariants themselves unchanged.
4. **S02-07 is the result that matters:** a custodian inflating prices by 10% and signing the consistent total
   passes signature, root, count and total checks.

## 12. Residual Risks

- **Custodian honesty about completeness and price** (TM-006). A Merkle root shows what was included, not what was
  left out. Mitigation outside code: independent price source, periodic physical/registry confirmation, audit.
- **Single custodian key.** Compromise allows a fresh, valid, false attestation until rotation. Phase 3 adds
  governance over rotation; an HSM/MPC signer is Module 04.
- **Admin can widen the freshness window** (within 1 h..7 d) and rotate the signer without delay until Phase 3.
- **Haircuts and reference prices are static seed data.** Market moves inside the window are not reflected; the
  oracle module (06) addresses valuation.
- **Register sync runs on demand**, not as a scheduled service with persisted cursor (CTL-42 partial).
- Per the register, every Module 02 threat except TM-005 keeps its inherent rating because CTL-29 (monitoring) is
  still planned.

## 13. Financial Institution Implications

- Treat a proof-of-reserve feed as **custodian attestation with cryptographic packaging**, not as an audit. Contract
  terms should say what the signature asserts and what it does not.
- The control that stops unbacked issuance must sit **in the issuance path** (here, inside `mint`), not in a
  dashboard. Detective reconciliation is the second line, not the first.
- Freshness is a business parameter. A 24-hour window means up to a day of issuance on yesterday's reserves; choose
  it with treasury and risk, and alert well before expiry.
- Keep the **register of record** decision explicit. Reconciling the ledger with that register is an operational
  control with owners, SLAs and break management, as in traditional securities operations.

## 14. References

- EIP-712 Typed structured data hashing and signing; OpenZeppelin Contracts v5.7.0 (`EIP712`, `ECDSA`, `MerkleProof`)
- OpenZeppelin StandardMerkleTree leaf encoding (double hashing)
- ERC-3643 (T-REX) for the permissioned token context
- ISO/IEC 27001:2022 Annex A 5.33, 8.24, 8.26; NIST CSF 2.0 PR.DS, DE.CM; OWASP SCSVS (CRYPTO, GOV)
- Lab: [ADR-0008](../docs/architecture/adr/ADR-0008-reserve-attestation-design.md),
  [ADR-0009](../docs/architecture/adr/ADR-0009-register-of-record.md), [threat model](../THREAT_MODEL.md)

## 15. LinkedIn Article Draft

See [docs/articles/02-proof-of-reserve.md](../docs/articles/02-proof-of-reserve.md) (300-500 words, length checked
by REPO-11).
