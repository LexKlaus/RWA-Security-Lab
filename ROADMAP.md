# Roadmap - RWA Security Lab

Each phase ends with a **phase gate**: all listed tests executed and recorded in PROGRESS.md, threat model
updated (`make threat-model` clean), control statuses updated only with evidence, and a phase report
(implemented, files, tests executed, results, limitations, remaining tasks, next phase).

## Phase 1 - Architecture and foundation (complete)

| Deliverable | Status |
|---|---|
| Implementation plan, business and security requirements | Done |
| Repository structure, root documentation, ADRs | Done |
| Architecture diagrams (Mermaid) incl. trust boundaries, data flows, privileged roles, dependencies | Done |
| Initial threat model, asset inventory, risk register, control matrix (Module 01) | Done |
| Docker Compose: Anvil (chain A, optional chain B), PostgreSQL, API skeleton | Done |
| Foundry project with pinned solc/OpenZeppelin/forge-std; local-chain guard | Done |
| CI workflow (tests, drift check, Slither, Semgrep, Gitleaks) | Done; running on GitHub since PR 1 |

## Phase 2 - Asset tokenization and identity (Modules 02, 03) - complete (merged 2026-12-20)

- Simulated custodian records and asset registry (off-chain, PostgreSQL schema + seed of fictional bonds).
- Python Merkle tree builder/verifier; signed, timestamped attestations; reconciliation with exception flags
  (missing, duplicate, inconsistent, stale).
- `ReserveVerification` and `AssetRegistry` contracts; reserve-gated mint.
- `IdentityRegistry`, trusted claim issuers, claim expiry/revocation, `Compliance` module, permissioned `RWAToken`.
- Tests: SR-02, SR-03, SR-04, SR-12, SR-13, SR-14 (unit + fuzz). Decide and document ERC-3643 approximation level.
- **Exit:** AC-01 and AC-03 demonstrated by passing tests; CTL-08/09/10/11/12/13 move to implemented with evidence.
- **Result:** exit criteria met (see PROGRESS.md section 3b). CTL-34, CTL-37 and CTL-42 are partial; their remaining
  parts (UI disclaimers, governance timelock for recovery, scheduled register sync) are carried into Phases 3, 5 and 6.

## Phase 3 - Signing and governance (Modules 04, 05) - implemented 2026-12-21, in review

- EIP-712 typed approvals with nonce, expiry, domain separation; M-of-N approval contract and off-chain service.
- Signer policy engine (simulated HSM) with transaction content verification; MPC/HSM comparison write-up.
- Role matrix (Issuer, Custodian, Compliance Officer, Oracle Operator, Minter, Burner, Pauser, Governance Admin,
  Auditor), `TimelockController`, pause procedure, upgrade pattern with storage-layout checks.
- Tests: every role x every privileged function; replay/expiry/domain/quorum negatives; SMTChecker on core contracts.
- **Exit:** AC-02, AC-04, AC-09 (on-chain events) demonstrated.
- **Result:** see PROGRESS.md section 3c. CTL-01..07, CTL-35 and CTL-37 implemented; CTL-36 (key isolation is
  simulated) and CTL-41 (monitor consumption, Module 10) are partial. The per-identity holding limit carried from
  Phase 2 is still open.

## Phase 4 - Asset lifecycle (Modules 06, 07, 08)

- Oracle adapter (freshness, bounds, deviation circuit breaker, decimals, safe state, fallback procedure).
- Vault with ERC-4626 accounting and ERC-7540-style async redemption; liquidity limits.
- Foundry invariant suites and Echidna 2.4.0 properties for supply/reserve/redemption invariants.
- Two Anvil chains; lock-and-mint and burn-and-mint; unique message ids; finality depth; DvP with escrow/timeout.
- **Exit:** AC-05, AC-06, AC-07 demonstrated.
- **Result:** see PROGRESS.md section 3d. CTL-14..20 and CTL-39 implemented; CTL-38 partial (alerting is Module 10).
  Echidna runs in fork mode against the deployed system (ADR-0013). Burn-and-mint is used on chain B (the canonical
  token stays locked on chain A). The per-identity holding limit moves to Phase 5.

## Phase 5 - Application security (Module 09)

- FastAPI endpoints for investors, issuer, custodian, compliance; PostgreSQL schema with row-level tenancy.
- Authentication, sessions, simulated MFA, object/function-level authorisation, webhook HMAC verification,
  input validation, rate limiting (Redis introduced here if needed - ADR-0005), KYC field encryption.
- React + TypeScript + ethers.js + Tailwind portals.
- Defensive regression tests mapped to OWASP API Top 10 (2023) and ASVS 5.0; ZAP passive scan and Burp manual
  review of the **local** app only.
- **Exit:** AC-08 demonstrated.
- **Result:** see PROGRESS.md section 3e. CTL-21..26 and CTL-34 implemented; CTL-28 and CTL-40 partial. Redis is still
  not needed (ADR-0018). The per-identity holding limit carried over from Phase 3 is done. The Burp manual review was
  **not** executed; Module 09 contains the checklist.

## Phase 6 - Monitoring and assessment (Module 10)

- First: upgrade Foundry (ADR-0019) and repeat the regression.
- Structured security event pipeline (on-chain events + API audit log), alert rules, Security Monitoring Dashboard.
- Full Slither/Semgrep/Gitleaks/Echidna/SMTChecker runs, dependency audit, SBOM (CycloneDX).
- Executive summary, technical report, risk and control matrices, testing checklist, remediation roadmap, retest
  template, incident response playbooks; framework mapping review (ISO/IEC 27001/27005, NIST CSF 2.0, OWASP ASVS,
  API Top 10, SCSVS) without compliance claims.
- LinkedIn articles for all modules.
- **Exit:** AC-09, AC-10 demonstrated; final threat-model refresh.

## Module-to-phase map

| Module | Phase |
|---|---|
| 01 Threat modeling | 1 (refreshed every phase) |
| 02 Proof of reserve, 03 Identity | 2 |
| 04 Signatures, 05 Access control | 3 |
| 06 Oracle, 07 Vault, 08 Cross-chain | 4 |
| 09 Web/API | 5 |
| 10 Assessment | 6 |
