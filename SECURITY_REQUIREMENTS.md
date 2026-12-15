<!-- GENERATED FILE - do not edit by hand. Source: 01-threat-modeling/model/*.yaml. Regenerate with `make threat-model`. -->
# Security Requirements - RWA Security Lab

Security requirements are derived from the [threat model](THREAT_MODEL.md) and the project acceptance criteria (AC-01..AC-10, see [README](README.md#6-acceptance-criteria)). Each requirement is implemented by one or more controls in the [security control matrix](docs/control-matrix/security-control-matrix.md) and verified by automated tests in the module listed. MUST = required for the module to be accepted; SHOULD = expected unless a documented exception exists.

This file is generated from `01-threat-modeling/model/requirements.yaml` so that requirements, controls and threats stay traceable; the test suite fails if it drifts.

## Environment

| Id | Priority | Requirement | Controls | Threats | Acceptance | Module |
|---|---|---|---|---|---|---|
| SR-01 | MUST | **Local-only and fictional operation.** The lab shall run only on local lab chains (chain ids 31337/31338), local services and synthetic data, and shall refuse configuration that points to public networks. | CTL-33 | TM-043 | - | M01 |

## Identity and compliance

| Id | Priority | Requirement | Controls | Threats | Acceptance | Module |
|---|---|---|---|---|---|---|
| SR-02 | MUST | **Restricted holding.** Only investors with a valid identity and eligibility claim from a trusted issuer shall be able to receive or hold restricted tokens, on every balance-changing path. | CTL-08, CTL-09 | TM-007, TM-008, TM-009, TM-027 | AC-01 | M03 |
| SR-03 | MUST | **Claim validity.** Expired or revoked claims, and claims from issuers that are not (or no longer) trusted, shall not confer eligibility. | CTL-08 | TM-007, TM-008, TM-009 | AC-01 | M03 |
| SR-04 | MUST | **No personal data on-chain.** Personal data shall never be written on-chain; only opaque claim identifiers or salted commitments may be stored. | CTL-10 | TM-011 | - | M03 |
| SR-37 | SHOULD | **Governed recovery.** Lost-wallet recovery and forced transfers shall require compliance approval, a timelock and an on-chain event. | CTL-37 | TM-044, TM-045 | AC-01, AC-09 | M03 |

## Access control

| Id | Priority | Requirement | Controls | Threats | Acceptance | Module |
|---|---|---|---|---|---|---|
| SR-05 | MUST | **Least privilege.** Each privileged contract function shall be callable only by its explicitly authorised role. | CTL-01 | TM-009, TM-010, TM-018 | AC-02 | M05 |
| SR-06 | MUST | **Separation of duties.** No single account or person shall be able to request, approve and execute issuance, or hold conflicting roles (e.g. minter and governance admin). | CTL-02 | TM-010, TM-015, TM-016, TM-018, TM-020, TM-021 | AC-02 | M05 |

## Signing and approval

| Id | Priority | Requirement | Controls | Threats | Acceptance | Module |
|---|---|---|---|---|---|---|
| SR-07 | MUST | **Multi-party approval.** Issuance, redemption settlement and configuration changes shall require M-of-N approvals from distinct approvers. | CTL-03 | TM-001, TM-014, TM-015, TM-017, TM-019, TM-023, TM-035, TM-045 | AC-04 | M04 |
| SR-08 | MUST | **Signature integrity.** Signed approvals shall use EIP-712 with domain separation (chain id, verifying contract), single-use nonces and expiry. | CTL-04 | TM-013, TM-031 | AC-04 | M04 |
| SR-09 | MUST | **Transaction content verification.** The signer shall sign only transactions whose decoded content matches the approved request. | CTL-05 | TM-014, TM-017 | AC-04 | M04 |
| SR-36 | MUST | **Key isolation.** Operational keys shall be held only by the signer, which enforces an allow-list policy and never exposes key material. | CTL-36 | TM-001, TM-014, TM-016, TM-017 | AC-02, AC-04 | M04 |

## Governance

| Id | Priority | Requirement | Controls | Threats | Acceptance | Module |
|---|---|---|---|---|---|---|
| SR-10 | MUST | **Timelocked governance.** Configuration changes and upgrades shall be executed through a timelock with a documented minimum delay. | CTL-06 | TM-018, TM-019 | AC-02 | M05 |
| SR-11 | MUST | **Emergency pause.** An independent pauser shall be able to halt transfers, issuance and settlement immediately; unpausing shall require governance. | CTL-07 | TM-001, TM-020 | AC-02 | M05 |
| SR-35 | SHOULD | **Upgrade safety.** Upgradeable contracts shall have locked initialisers, storage-layout checks and timelocked upgrade authority. | CTL-35 | TM-019 | AC-02 | M05 |

## Reserves

| Id | Priority | Requirement | Controls | Threats | Acceptance | Module |
|---|---|---|---|---|---|---|
| SR-12 | MUST | **Reserve-backed issuance.** Token supply shall never exceed the attested value of eligible reserves. | CTL-11 | TM-001, TM-002, TM-004 | AC-03 | M02 |
| SR-13 | MUST | **Attestation integrity and freshness.** Reserve attestations shall be signed by the custodian key, bound to a timestamp, and rejected when older than the freshness window. | CTL-12 | TM-002, TM-003, TM-004, TM-005, TM-006 | AC-03 | M02 |
| SR-14 | MUST | **Independent reconciliation.** Reserve records shall be reconciled independently and missing, duplicated, inconsistent or outdated records flagged. | CTL-13 | TM-002, TM-003, TM-005, TM-006, TM-042 | AC-03 | M02 |

## Oracle

| Id | Priority | Requirement | Controls | Threats | Acceptance | Module |
|---|---|---|---|---|---|---|
| SR-15 | MUST | **Trusted valuation or safe state.** Valuation data shall be checked for freshness, bounds and deviation; untrusted data shall put the system into a documented safe state. | CTL-14, CTL-15 | TM-022, TM-023, TM-024, TM-025 | AC-05 | M06 |
| SR-16 | MUST | **Decimal normalisation.** All price and amount values shall be normalised to a documented precision before use. | CTL-14 | TM-022, TM-023, TM-024 | AC-05 | M06 |

## Vault and redemption

| Id | Priority | Requirement | Controls | Threats | Acceptance | Module |
|---|---|---|---|---|---|---|
| SR-17 | MUST | **Single settlement.** Each redemption request shall have a unique id and be settled at most once, with every state transition emitted as an event. | CTL-16 | TM-026, TM-028, TM-029 | AC-06 | M07 |
| SR-18 | SHOULD | **Liquidity limits.** Redemption settlement shall respect configured liquidity limits. | CTL-17 | TM-028 | AC-06 | M07 |
| SR-19 | MUST | **Accounting invariants.** Asset and share accounting invariants shall hold under fuzzed sequences of operations. | CTL-18 | TM-024, TM-026, TM-027 | AC-06, AC-10 | M07 |

## Cross-chain

| Id | Priority | Requirement | Controls | Threats | Acceptance | Module |
|---|---|---|---|---|---|---|
| SR-20 | MUST | **Message authenticity and uniqueness.** Cross-chain messages shall be authenticated, uniquely identified and processed at most once. | CTL-19 | TM-030, TM-031 | AC-07 | M08 |
| SR-21 | MUST | **Supply conservation.** Total supply across chains shall be conserved; incomplete settlements shall be recorded and reconciled. | CTL-20, CTL-39 | TM-030, TM-031, TM-032, TM-033 | AC-07 | M08 |

## Web and API

| Id | Priority | Requirement | Controls | Threats | Acceptance | Module |
|---|---|---|---|---|---|---|
| SR-22 | MUST | **Authentication and sessions.** Users shall authenticate with MFA (simulated) for privileged actions; sessions shall expire and be revocable. | CTL-21 | TM-035, TM-036 | AC-08 | M09 |
| SR-23 | MUST | **Authorisation and isolation.** Every API request shall be authorised at object and function level; investor and organisation data shall be isolated. | CTL-22 | TM-034, TM-035, TM-047 | AC-08 | M09 |
| SR-24 | MUST | **Input validation.** All external input shall be validated against strict schemas. | CTL-23 | TM-012, TM-037, TM-046, TM-047 | - | M09 |
| SR-25 | SHOULD | **Rate limiting.** Authentication and expensive endpoints shall be rate limited. | CTL-24 | TM-036, TM-037 | - | M09 |
| SR-26 | MUST | **Webhook authenticity.** Inbound webhooks shall be verified with a shared-secret signature, timestamp and replay window. | CTL-25 | TM-012 | - | M09 |

## Data protection

| Id | Priority | Requirement | Controls | Threats | Acceptance | Module |
|---|---|---|---|---|---|---|
| SR-27 | MUST | **KYC data protection.** KYC data shall be minimised, encrypted at rest, masked in responses and excluded from logs. | CTL-26 | TM-034, TM-038, TM-046, TM-047 | AC-08 | M09 |

## Secrets

| Id | Priority | Requirement | Controls | Threats | Acceptance | Module |
|---|---|---|---|---|---|---|
| SR-28 | MUST | **Secret management.** No credential or private key shall be hardcoded or committed; configuration shall come from the environment and be scanned in CI. | CTL-27 | TM-016, TM-038, TM-040, TM-043 | - | M10 |

## Logging and monitoring

| Id | Priority | Requirement | Controls | Threats | Acceptance | Module |
|---|---|---|---|---|---|---|
| SR-29 | MUST | **Audit evidence.** Security-sensitive operations shall produce tamper-evident audit records with actor, action, target, time and transaction id. | CTL-28, CTL-40, CTL-41 | TM-001, TM-003, TM-010, TM-012, TM-013, TM-014, TM-015, TM-017, TM-021, TM-026, TM-029, TM-034, TM-035, TM-039, TM-041, TM-044, TM-045 | AC-09 | M10 |
| SR-30 | MUST | **Security monitoring.** Suspicious on-chain and off-chain events shall raise alerts containing timestamp, component, severity, description, transaction id, related control and recommended action. | CTL-29, CTL-41 | TM-001, TM-002, TM-004, TM-007, TM-008, TM-009, TM-016, TM-018, TM-021, TM-022, TM-023, TM-028, TM-033, TM-035, TM-036, TM-039, TM-041, TM-046, TM-047 | AC-09 | M10 |
| SR-31 | SHOULD | **Incident response.** Documented playbooks shall exist for key compromise, oracle failure, reserve shortfall and cross-chain inconsistency. | CTL-30 | TM-016, TM-020, TM-025, TM-033, TM-041 | - | M10 |
| SR-38 | SHOULD | **Event data integrity.** Off-chain decisions based on chain data shall wait for confirmation depth and detect RPC inconsistencies. | CTL-38 | TM-032, TM-042 | AC-07 | M08 |

## Secure development

| Id | Priority | Requirement | Controls | Threats | Acceptance | Module |
|---|---|---|---|---|---|---|
| SR-32 | MUST | **Automated security verification.** Static analysis and security regression tests shall run automatically on every change. | CTL-31 | TM-011, TM-019, TM-038, TM-040, TM-043 | AC-10 | M10 |
| SR-33 | MUST | **Supply-chain integrity.** Dependencies, toolchains, images and CI actions shall be pinned and, where possible, checksum-verified; an SBOM shall be produced. | CTL-32 | TM-040 | - | M10 |

## Legal-technical

| Id | Priority | Requirement | Controls | Threats | Acceptance | Module |
|---|---|---|---|---|---|---|
| SR-34 | MUST | **Representation, not ownership.** The platform shall state that tokens represent simulated claims and reconcile the token ledger with the off-chain register. | CTL-34, CTL-42 | TM-006, TM-044 | AC-03 | M02 |
