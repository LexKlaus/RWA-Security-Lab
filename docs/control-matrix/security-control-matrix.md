<!-- GENERATED FILE - do not edit by hand. Source: 01-threat-modeling/model/*.yaml. Regenerate with `make threat-model`. -->
# Security Control Matrix - RWA Security Lab

42 controls. Status: implemented 31, partial 9, planned 2.

## 1. Controls, threats and requirements

| Control | Name | Type | Layer | Module | Status | Mitigates | Requirements |
|---|---|---|---|---|---|---|---|
| CTL-01 | On-chain role-based access control (least privilege) | preventive | on-chain | M05 | implemented | TM-009, TM-010, TM-018 | SR-05 |
| CTL-02 | Separation of duties between privileged roles | preventive | on-chain | M05 | implemented | TM-010, TM-015, TM-016, TM-018, TM-020, TM-021 | SR-06 |
| CTL-03 | Multi-party (M-of-N) approval for privileged operations | preventive | off-chain | M04 | implemented | TM-001, TM-014, TM-015, TM-017, TM-019, TM-023, TM-035, TM-045 | SR-07 |
| CTL-04 | EIP-712 signatures with nonce, expiry and domain separation | preventive | on-chain | M04 | implemented | TM-013, TM-031 | SR-08 |
| CTL-05 | Transaction content verification (what you see is what you sign) | preventive | off-chain | M04 | implemented | TM-014, TM-017 | SR-09 |
| CTL-06 | Governance timelock for configuration and upgrades | preventive | on-chain | M05 | implemented | TM-018, TM-019 | SR-10 |
| CTL-07 | Emergency pause with independent pauser and runbook | corrective | on-chain | M05 | implemented | TM-001, TM-020 | SR-11 |
| CTL-08 | Identity registry with trusted issuers, claim expiry and revocation | preventive | on-chain | M03 | implemented | TM-007, TM-008, TM-009 | SR-02, SR-03 |
| CTL-09 | Transfer compliance checks on every balance-changing path | preventive | on-chain | M03 | implemented | TM-007, TM-008, TM-027 | SR-02 |
| CTL-10 | No personal data on-chain (salted claim references only) | preventive | on-chain | M03 | implemented | TM-011 | SR-04 |
| CTL-11 | Reserve-backed issuance check | preventive | on-chain | M02 | implemented | TM-001, TM-002, TM-004 | SR-12 |
| CTL-12 | Signed, timestamped Merkle reserve attestation with freshness window | preventive | off-chain | M02 | implemented | TM-002, TM-003, TM-004, TM-005, TM-006 | SR-13 |
| CTL-13 | Independent reserve reconciliation and exception flags | detective | off-chain | M02 | implemented | TM-002, TM-003, TM-005, TM-006, TM-042 | SR-14 |
| CTL-14 | Oracle freshness, bounds, deviation circuit breaker and decimal normalisation | preventive | on-chain | M06 | implemented | TM-022, TM-023, TM-024 | SR-15, SR-16 |
| CTL-15 | Documented safe state and fallback when valuation is untrusted | corrective | on-chain | M06 | implemented | TM-022, TM-023, TM-025 | SR-15 |
| CTL-16 | Redemption request state machine with unique request ids | preventive | on-chain | M07 | implemented | TM-026, TM-028, TM-029 | SR-17 |
| CTL-17 | Liquidity limits and redemption caps | preventive | on-chain | M07 | implemented | TM-028 | SR-18 |
| CTL-18 | Accounting invariants verified by fuzz and invariant tests | detective | on-chain | M07 | implemented | TM-024, TM-026, TM-027 | SR-19 |
| CTL-19 | Cross-chain message authentication, unique ids and replay protection | preventive | on-chain | M08 | implemented | TM-030, TM-031 | SR-20 |
| CTL-20 | Finality threshold and cross-chain supply reconciliation | detective | off-chain | M08 | implemented | TM-030, TM-031, TM-032, TM-033 | SR-21 |
| CTL-21 | Strong authentication, MFA (simulated) and session expiry | preventive | off-chain | M09 | implemented | TM-035, TM-036 | SR-22 |
| CTL-22 | Object-level and function-level authorisation with tenant isolation | preventive | off-chain | M09 | implemented | TM-034, TM-035, TM-047 | SR-23 |
| CTL-23 | Input validation and schema enforcement | preventive | off-chain | M09 | implemented | TM-012, TM-037, TM-046, TM-047 | SR-24 |
| CTL-24 | Rate limiting and resource quotas | preventive | off-chain | M09 | implemented | TM-036, TM-037 | SR-25 |
| CTL-25 | Webhook signature verification with timestamp and replay window | preventive | off-chain | M09 | implemented | TM-012 | SR-26 |
| CTL-26 | KYC data protection (encryption, minimisation, masking in logs and responses) | preventive | off-chain | M09 | implemented | TM-034, TM-038, TM-046, TM-047 | SR-27 |
| CTL-27 | Secret management and secret scanning | preventive | infrastructure | M10 | partial | TM-016, TM-038, TM-040, TM-043 | SR-28 |
| CTL-28 | Tamper-evident audit logging of security-sensitive operations | detective | off-chain | M10 | partial | TM-003, TM-010, TM-012, TM-013, TM-014, TM-015, TM-017, TM-021, TM-026, TM-029, TM-034, TM-035, TM-039, TM-041, TM-044, TM-045 | SR-29 |
| CTL-29 | Security monitoring and alerting across on-chain and off-chain events | detective | off-chain | M10 | planned | TM-001, TM-002, TM-004, TM-007, TM-008, TM-009, TM-016, TM-018, TM-021, TM-022, TM-023, TM-028, TM-033, TM-035, TM-036, TM-039, TM-041, TM-046, TM-047 | SR-30 |
| CTL-30 | Incident response playbooks and exercises | corrective | process | M10 | planned | TM-016, TM-020, TM-025, TM-033, TM-041 | SR-31 |
| CTL-31 | Secure SDLC with static analysis and automated security tests in CI | detective | infrastructure | M10 | partial | TM-011, TM-019, TM-038, TM-040, TM-043 | SR-32 |
| CTL-32 | Dependency and toolchain pinning, checksum verification and SBOM | preventive | infrastructure | M10 | partial | TM-040 | SR-33 |
| CTL-33 | Local-only environment guard | preventive | infrastructure | M01 | implemented | TM-043 | SR-01 |
| CTL-34 | Legal-technical reconciliation and transparent token terms | detective | process | M02 | implemented | TM-006, TM-044 | SR-34 |
| CTL-35 | Upgrade safety (storage layout checks, minimal upgradeability) | preventive | on-chain | M05 | implemented | TM-019 | SR-35 |
| CTL-36 | Key isolation and signer policy engine | preventive | off-chain | M04 | partial | TM-001, TM-014, TM-016, TM-017 | SR-36 |
| CTL-37 | Governed wallet recovery and forced transfer procedure | corrective | on-chain | M03 | implemented | TM-044, TM-045 | SR-37 |
| CTL-38 | Event confirmation depth and RPC cross-checking | preventive | off-chain | M08 | partial | TM-032, TM-042 | SR-38 |
| CTL-39 | Atomic DvP settlement with escrow and timeout | preventive | on-chain | M08 | implemented | TM-033 | SR-21 |
| CTL-40 | Append-only audit storage with restricted write access and external hash anchoring | preventive | off-chain | M10 | partial | TM-039 | SR-29 |
| CTL-41 | Mandatory security events for privileged and state-changing contract operations | preventive | on-chain | M05 | partial | TM-001, TM-021, TM-041 | SR-29, SR-30 |
| CTL-42 | Defined register of record and event-driven register synchronisation | preventive | process | M02 | partial | TM-044 | SR-34 |

## 2. Verification and evidence

| Control | Verification method | Evidence |
|---|---|---|
| CTL-01 | Module 05 role matrix tests: every privileged function reverts for every non-authorised role | Phase 3 (2026-12-21): forge RBAC-SC-01 (45 privileged functions x 17 actors = 765 calls since Phase 5; authorised holder succeeds, everyone else refused with an authorisation error), RBAC-SC-02; pytest RM-PY-01..08 (role-matrix.yaml vs Solidity sources vs on-chain test); role audit RA-PY-01..06 and E2E-P3-01 on Anvil (0 findings); MUT-20 killed. See 05-access-control/README.md |
| CTL-02 | Module 05 tests: no single account can hold conflicting roles; admin cannot self-grant minter without timelock | Phase 3: on-chain SeparationOfDuties in RWAToken (SOD-SC-01..05, SOD-SC-F1), requester/approver disjointness in ApprovalQuorum (SIG-SC-06, SIG-SC-22), timelock cannot grant itself MINTER (GOV-SC-08); cross-contract role audit RA-PY-04/05; MUT-16 killed |
| CTL-03 | Module 04 tests: execution fails below threshold, duplicate approver signatures counted once, requester cannot self-approve | Phase 3: ApprovalQuorum 2-of-3 on-chain (SIG-SC-01..06, 16, 19, 21, 22, SIG-SC-F3) and off-chain workflow (APR-PY-01..09); E2E-P3-04/06 on Anvil; MUT-11, MUT-15 killed. See 04-signature-security/README.md |
| CTL-04 | Module 04 tests: modified payload, expired deadline, reused nonce, wrong chain id and wrong verifying contract all rejected | Phase 3: SIG-SC-07..15, SIG-SC-F1..F2, naive-verifier exploits SIG-SC-N1..N5, cross-language SIG-X-01..03 (Python-signed approvals accepted on-chain), SIG-PY-20..31; E2E-P3-05; MUT-12..14 killed |
| CTL-05 | Module 04 tests: signer refuses when decoded calldata differs from the approved request digest | Phase 3: simulated signer decodes calldata (incl. calls nested in timelock.schedule) and refuses any difference from the displayed intent (SGN-PY-02..04, APR-PY-08); E2E-P3-03 (all 3 signers refused a tampered mint on Anvil) |
| CTL-06 | Module 05 tests: change executes only after minimum delay; cancel path works; delay cannot be reduced without delay | Phase 3: TimelockController (2-day minimum delay, quorum = only proposer/canceller, self-administered) holds every admin role (GOV-SC-01..09, PAU-SC-03/05, UPG-SC-03/04/06); invariants INV-04..06; E2E-P3-08; MUT-21 killed |
| CTL-07 | Module 05 tests: pauser can pause immediately, cannot unpause alone; paused state blocks transfers, mint and redemption settlement | Phase 3: PAU-SC-01..05 (pause immediate; blocks transfer, approved mint, burn and recovery; pauser cannot unpause; unpause = quorum + delay; pauser replaceable); runbook 05-access-control/runbooks/emergency-pause.md; E2E-P3-07/08; MUT-19 killed |
| CTL-08 | Module 03 tests: unverified, expired, revoked and untrusted-issuer claims rejected | Phase 2 (2026-12-20): forge ID-SC-01..13, ID-SC-F1..F2, TOK-SC-09..11; mutants MUT-08 and MUT-09 killed; E2E-P2-05 on Anvil. See 03-identity-security/README.md |
| CTL-09 | Module 03 tests and invariant: no ineligible address ever holds a non-zero balance across transfer, transferFrom, mint and vault paths | Phase 2: forge TOK-SC-05..15, TOK-SC-F1, invariants INV-01 and INV-03 (64 runs x 32 calls); mutants MUT-02 and MUT-03 killed; E2E-P2-07. Mint, transfer and transferFrom covered; the vault path is re-tested in Module 07. Phase 5 (2026-12-29): holding limit per identity across all its wallets (IDL-SC-01..06, IDL-SC-F1; MUT-37..39 killed) |
| CTL-10 | Module 03 review plus test: registry stores only bytes32 claim ids; Semgrep rule flags string PII fields | Phase 2: forge ID-SC-13, pytest ID-PY-01..03 (no PII bytes in on-chain calldata; salted refs resist enumeration), Semgrep rule rwa-lab-solidity-no-string-pii with positive control SEC-SG-01 |
| CTL-11 | Module 02/07 tests and invariant: totalSupply <= attested eligible reserves at all times | Phase 2: forge POR-SC-08..10, POR-SC-F3, TOK-SC-01..04, TOK-SC-F2, invariant INV-02; mutants MUT-01 and MUT-07 killed; E2E-P2-06 and E2E-P2-08. Vault issuance path re-tested in Module 07 |
| CTL-12 | Module 02 tests: tampered leaf, wrong root, unsigned or stale attestation rejected | Phase 2: forge POR-SC-01..07, POR-SC-11..15, POR-SC-F1..F2, cross-language POR-X-01..05 (Python-signed attestation and proofs verified on-chain); pytest POR-PY-01..15; mutants MUT-04..06 killed; E2E-P2-02..04 |
| CTL-13 | Module 02 tests: missing, duplicated, inconsistent and outdated records flagged | Phase 2: pytest POR-PY-20..23 (scenarios S02-01..12, report in 02-proof-of-reserve/evidence/reconciliation-scenarios.md); E2E-P2-10 |
| CTL-14 | Module 06 tests: stale, out-of-bounds, excessive-deviation and malformed updates rejected; decimals normalised | Phase 4: forge ORA-SC-01..09, ORA-SC-12..14, ORA-SC-16, ORA-SC-F1, DEC-SC-01..04, DEC-SC-F1..F2 (DEC-SC-04 shows the 1e8 mispricing of a naive decimal mix); invariant INV-10; Echidna ECH-06; pytest NAV-PY-01..06; mutants MUT-22..26 killed; E2E-P4-02, E2E-P4-05 |
| CTL-15 | Module 06 tests: issuance and redemption pricing halt when oracle is stale or unavailable; resume only after governance action | Phase 4: forge ORA-SC-07..11 (tryPrice never reverts; reset only by governance with a confirmed NAV), ORA-SC-15, RED-SC-05; Echidna ECH-04; pytest NAV-PY-06 (escalation, not publication); mutants MUT-25, MUT-28 killed; E2E-P4-04..06 (stale NAV and tripped breaker stop approvals; quorum + 2-day timelock reset resumes them) |
| CTL-16 | Module 07 tests: request can move Pending->Claimable->Claimed once; second claim reverts; events emitted at each step | Phase 4: forge RED-SC-01..04, RED-SC-09..14, RED-SC-18, RED-SC-F1; invariants INV-07..09; Echidna ECH-01..03; pytest RED-PY-01..04 (ledger rebuilt from events, double settlement flagged); mutant MUT-27 killed; E2E-P4-03, E2E-P4-07 |
| CTL-17 | Module 07 tests: settlement beyond configured liquidity reverts or queues | Phase 4: forge RED-SC-06..08, RED-SC-17 (insufficient liquidity, reserved cash not reusable, daily cap, cap changed only by governance); mutant MUT-29 killed; role matrix RBAC-SC-03 |
| CTL-18 | Module 07 Foundry invariant suite and Echidna properties | Phase 4: Foundry invariant suite INV-07..13 (64x32 locally, 256x32 in CI) and Echidna 2.4.0 properties ECH-01..07 in fork mode (50,000 calls); vault inflation tests VLT-SC-01..04; mutants MUT-30, MUT-31 killed |
| CTL-19 | Module 08 tests: duplicate and unauthorised messages rejected | Phase 4: forge BRG-SC-01..14, BRG-SC-F1, cross-language BRG-X-01..03 (Python attestations accepted, replay refused); invariants INV-11..12; pytest BRG-PY-01..04, BRG-PY-09..12; mutants MUT-32..34 killed; E2E-P4-08..09 |
| CTL-20 | Module 08 tests: supply(A)+supply(B) constant; incomplete settlements recorded and reconciled | Phase 4: pytest XRC-PY-01..05 (supply equation, forged, replayed, altered and stale in-flight messages); invariant INV-11 (locked on A == supply on B + in flight); E2E-P4-11 (reconciliation of both chains from events) |
| CTL-21 | Module 09 tests: expired sessions rejected; privileged actions require MFA step-up | Phase 5 (2026-12-29): pytest API-AUTH-01..19, API-RL-05; API-MUT-02..08, 10, 11 killed; E2E-P5-03, 12. One-time codes are simulated. See 09-web-api-security/README.md |
| CTL-22 | Module 09 tests: cross-account, cross-organisation and admin-endpoint access denied | Phase 5 (2026-12-29): pytest API-AUTHZ-01..12 (25 endpoints x 6 roles = 150 calls from access-matrix.yaml), API-RLS-01..06, API-WAL-01..04; API-MUT-01, 15..18, 22, 23 killed; E2E-P5-02, 04..06, 14. See 09-web-api-security/README.md |
| CTL-23 | Module 09 tests: malformed, oversized and unexpected fields rejected | Phase 5 (2026-12-29): pytest API-IN-01..06, API-HOOK-08, API-AUTHZ-08; API-MUT-24 killed; Semgrep rule rwa-lab-sql-built-from-data; E2E-P5-10. See 09-web-api-security/README.md |
| CTL-24 | Module 09 tests: requests above limit receive 429 | Phase 5 (2026-12-29): pytest API-RL-01..06, API-AUTH-12, 13, API-IN-05; API-MUT-09, 12 killed. In process memory, for one API process (ADR-0018). See 09-web-api-security/README.md |
| CTL-25 | Module 09 tests: invalid, missing, expired and replayed webhook signatures rejected | Phase 5 (2026-12-29): pytest API-HOOK-01..11; API-MUT-13, 14, 19 killed; E2E-P5-07, 08. See 09-web-api-security/README.md |
| CTL-26 | Module 09 tests: PII fields encrypted at rest, masked in API responses and absent from logs | Phase 5 (2026-12-29): pytest API-PII-01..15; API-MUT-20, 21, 24 killed; E2E-P5-15. The data key is a file on the same host, not in an HSM. See 09-web-api-security/README.md |
| CTL-27 | Gitleaks scan in CI and locally; .env git-ignored; Compose refuses to start without POSTGRES_PASSWORD | Phase 1: gitleaks run recorded in PROGRESS.md; repository hygiene tests REPO-*. Phase 5 (2026-12-29): API secrets are generated per installation into a volume and passed as files; the API gets no owner password (REPO-15, API-IN-08, E2E-P5-13). A managed secret store and scheduled rotation are not built |
| CTL-28 | Module 10 tests: hash chain detects modification and deletion; every privileged operation produces an entry | Phase 5 (2026-12-29): API operations and refusals are written to a hash-chained table; pytest API-AUD-01..08; E2E-P5-11. Removal of the newest entries is not detected (API-AUD-06), and the other services do not write to it yet (Module 10) |
| CTL-29 | Module 10 tests: seeded suspicious events raise alerts with all mandatory fields | - |
| CTL-30 | Module 10 tabletop exercise record and playbook review | - |
| CTL-31 | CI runs forge test, pytest, Slither, Semgrep and Gitleaks on every push | Phase 1: workflow committed; tools executed locally, results in PROGRESS.md |
| CTL-32 | Versions pinned (uv.lock, git submodule commits, image digests, action SHAs); Foundry tarball checksum verified at build; SBOM generation planned | Phase 1: docker build verifies Foundry SHA-256; ADR-0003 |
| CTL-33 | Contracts refuse non-lab chain ids; backend refuses non-local RPC/DB and non-lab chain ids; Compose binds ports to 127.0.0.1 | Phase 1 tests ENV-SC-01..05 (forge), ENV-BE-01..13 (pytest), ENV-E2E-01..05 (smoke script) - see PROGRESS.md |
| CTL-34 | Module 02 reconciliation report compares token ledger with off-chain register; disclaimers present in UI and docs | Phase 2: on-chain supply and holders reconciled with the off-chain register (POR-PY-40..44, E2E-P2-09); token NOTICE (TOK-SC-21) and README disclaimers. Phase 5 (2026-12-29): the portal shows the simulation and register-of-record notice on every page (API-UI-03) |
| CTL-35 | Module 05 tests: storage layout diff check; upgrade only via timelock; initializers locked | Phase 3: ProgrammeConfig is the only upgradeable contract (UUPS); UPG-SC-01..09 (initialisers locked, upgrade only via timelock, state preserved, non-UUPS target refused, bad layout corrupts state); storage-layout check UPG-LAYOUT-01..03 and SL-PY-01..06; MUT-17, MUT-18 killed |
| CTL-36 | Module 04 tests: signer refuses non-allowlisted targets, selectors and amounts above limit; keys never returned by any API | Phase 3: simulated HSM signer with allow-list policy, limits, deadline and anti-equivocation rules, no generic signing API, key never exposed through the object API (SGN-PY-01..16). Key isolation is a SIMULATION in a Python process; real isolation needs an HSM or MPC service (Module 04 README section 12) |
| CTL-37 | Module 03/05 tests: recovery needs compliance approval plus timelock and emits an event | Phase 2: compliance proposes, 2-day delay, same identity re-checked, events (TOK-SC-16..20, MUT-10). Phase 3: RECOVERY_AGENT_ROLE held only by the timelock, so execution needs 2-of-3 approval plus the timelock delay (GOV-SC-07, RBAC-SC-01); signer rotation and freshness window also timelocked (GOV-SC-02, GOV-SC-06) |
| CTL-38 | Module 08/10 tests: events acted on only after N confirmations; mismatch between two RPC sources raises alert | Phase 4 (bridge path): attesters sign only after N confirmations on two RPC sources and refuse on disagreement or reorg - pytest BRG-PY-05..08, E2E-P4-08, E2E-P4-10. Alerting to a monitoring system is Module 10 |
| CTL-39 | Module 08 tests: if either leg fails before timeout both legs revert or refund; no state where only one leg is final | Phase 4: forge DVP-SC-01..08 (DVP-SC-07 demonstrates the late-reveal risk of a bad timeout order); pytest DVP-PY-01..07 (coordinator refuses unsafe timeout plans); mutants MUT-35, MUT-36 killed; E2E-P4-12 |
| CTL-40 | Module 10 tests: application role cannot UPDATE or DELETE audit rows; periodic head hash anchored on-chain | Phase 5 (2026-12-29): the API role can only insert and read audit rows (API-RLS-04, API-AUD-08, E2E-P5-14). External anchoring of the head hash is pending (Module 10) |
| CTL-41 | Module 05 tests use vm.expectEmit for every privileged function; Module 10 monitor consumes them | Phase 3: every privileged function emits an attributable event, asserted for each authorised call in RBAC-SC-01; Issued/Redeemed name the actor, OperationExecuted names requester and approvers (SIG-SC-01); E2E-P3-10 reconstructs the trail from Anvil logs. Consumption by the Module 10 monitor pending |
| CTL-42 | Module 02: programme terms name the register of record; sync job applies on-chain events to the off-chain register and the reconciliation report shows zero unexplained breaks | Phase 2: register of record named in ADR-0009; event sync is idempotent and refuses gaps (POR-PY-40..44); E2E-P2-09 shows zero breaks. Scheduled sync job and persisted event log pending (Module 10) |

## 3. Indicative framework mapping

> These mappings are reference points for learning and gap analysis. Mapping a lab control to a framework item does **not** mean the lab complies with, or is certified against, that framework. ISO = ISO/IEC 27001:2022 Annex A control; CSF = NIST CSF 2.0 category; ASVS = OWASP ASVS 5.0 chapter; API = OWASP API Security Top 10 (2023); SCSVS = OWASP Smart Contract Security Verification Standard category identifier. Mappings will be reviewed in Module 10.

| Control | ISO/IEC 27001:2022 | NIST CSF 2.0 | OWASP ASVS 5.0 | OWASP API Top 10 | OWASP SCSVS |
|---|---|---|---|---|---|
| CTL-01 | 5.15, 8.2 | PR.AA | - | - | SCSVS-AUTH |
| CTL-02 | 5.3, 8.2 | PR.AA, GV.RR | - | - | SCSVS-AUTH, SCSVS-GOV |
| CTL-03 | 5.3, 8.2 | PR.AA | - | - | SCSVS-AUTH |
| CTL-04 | 8.24 | PR.DS | V11 | - | SCSVS-CRYPTO |
| CTL-05 | 8.24, 8.26 | PR.DS | - | - | SCSVS-CRYPTO |
| CTL-06 | 8.32 | PR.PS | - | - | SCSVS-GOV |
| CTL-07 | 5.26 | RS.MI | - | - | SCSVS-GOV |
| CTL-08 | 5.16 | PR.AA | - | - | SCSVS-AUTH |
| CTL-09 | 5.15 | PR.AA | - | - | SCSVS-GOV |
| CTL-10 | 5.34, 8.11 | PR.DS | V14 | - | - |
| CTL-11 | 8.26 | PR.DS | - | - | SCSVS-GOV |
| CTL-12 | 8.24 | PR.DS | - | - | SCSVS-CRYPTO |
| CTL-13 | 5.33 | DE.CM, ID.AM | - | - | - |
| CTL-14 | 8.26 | PR.DS | - | - | SCSVS-ORACLE |
| CTL-15 | 5.29, 8.14 | RS.MI, PR.IR | - | - | SCSVS-ORACLE |
| CTL-16 | 8.26 | PR.DS | - | - | SCSVS-GOV |
| CTL-17 | 8.6 | PR.IR | - | - | SCSVS-DEFI |
| CTL-18 | 8.29 | ID.RA | - | - | SCSVS-DEFI |
| CTL-19 | 8.24 | PR.DS | - | - | SCSVS-BRIDGE |
| CTL-20 | 5.33 | DE.CM | - | - | SCSVS-BRIDGE |
| CTL-21 | 8.5, 5.17 | PR.AA | V6, V7 | API2 | - |
| CTL-22 | 5.15, 8.3 | PR.AA | V8 | API1, API3, API5 | - |
| CTL-23 | 8.28 | PR.PS | V1, V2 | API3, API10 | - |
| CTL-24 | 8.6 | PR.IR | V2 | API4, API6 | - |
| CTL-25 | 8.24 | PR.DS | V4, V11 | API10 | - |
| CTL-26 | 5.34, 8.11, 8.12 | PR.DS | V14 | API3 | - |
| CTL-27 | 5.17, 8.4 | PR.DS, PR.PS | V13 | - | - |
| CTL-28 | 8.15, 5.28 | DE.CM, PR.PS | V16 | - | SCSVS-CODE |
| CTL-29 | 8.16 | DE.CM, DE.AE | - | - | - |
| CTL-30 | 5.24, 5.26 | RS.MA, RS.MI, RC.RP | - | - | - |
| CTL-31 | 8.25, 8.28, 8.29 | PR.PS, ID.RA | V15 | - | SCSVS-CODE |
| CTL-32 | 5.21, 8.8 | GV.SC, ID.AM | - | - | - |
| CTL-33 | 8.31, 8.20 | PR.PS, PR.IR | - | - | - |
| CTL-34 | 5.31, 5.33 | GV.OC, DE.CM | - | - | - |
| CTL-35 | 8.32 | PR.PS | - | - | SCSVS-ARCH, SCSVS-GOV |
| CTL-36 | 8.24, 8.2 | PR.AA, PR.DS | - | - | SCSVS-CRYPTO |
| CTL-37 | 5.29 | RC.RP | - | - | SCSVS-GOV |
| CTL-38 | 8.16 | DE.CM, PR.DS | - | - | SCSVS-BRIDGE |
| CTL-39 | 8.26 | PR.DS | - | - | SCSVS-BRIDGE, SCSVS-DEFI |
| CTL-40 | 8.15, 5.33 | PR.DS, PR.PS | V16 | - | - |
| CTL-41 | 8.15 | DE.CM | - | - | SCSVS-CODE |
| CTL-42 | 5.31, 5.33 | GV.OC, ID.AM | - | - | - |
