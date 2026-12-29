<!-- GENERATED FILE - do not edit by hand. Source: 01-threat-modeling/model/*.yaml. Regenerate with `make threat-model`. -->
# Risk Register - RWA Security Lab (Phase 5)

Model version 0.5.0, dated 2026-12-29. 47 risks. Inherent rating distribution: Critical: 2, High: 39, Medium: 6, Low: 0.

Scoring: likelihood (L) x impact (I), each 1-5; Critical >= 20, High 10-19, Medium 5-9, Low 1-4. See [methodology](methodology.md). Impact dimensions: C confidentiality, I integrity, A availability, O ownership-record integrity.

> **Read this first.** *Target residual* is the rating the lab expects **after** the listed controls are implemented and verified. A risk's *current residual* drops to target only when **every** listed control is implemented with executed-test evidence; until then the **current residual risk equals the inherent risk**, and the column names the controls already verified. Risk IDs R-xxx correspond one-to-one to threats TM-xxx.

| Risk | Title | STRIDE | Component | Dims | L | I | Inherent | Controls | Target residual | Current residual | Module |
|---|---|---|---|---|---|---|---|---|---|---|---|
| R-018 | Single administrator holds all roles | Elevation of Privilege | CT-GOVERNANCE | IO | 4 | 5 | 20 Critical | CTL-02, CTL-01, CTL-06, CTL-29 | 4 Low | = inherent; verified CTL-02, CTL-01, CTL-06; pending CTL-29 | M05 |
| R-038 | Secrets committed to the repository or leaked in logs | Information Disclosure | INF-CICD | CI | 4 | 5 | 20 Critical | CTL-27, CTL-26, CTL-31 | 4 Low | = inherent; verified CTL-26; pending CTL-27, CTL-31 | M10 |
| R-004 | Stale reserve attestation accepted as current | Tampering | CT-RESERVE | IO | 4 | 4 | 16 High | CTL-12, CTL-11, CTL-29 | 6 Medium | = inherent; verified CTL-12, CTL-11; pending CTL-29 | M02 |
| R-007 | Transfer to an unverified or ineligible investor | Elevation of Privilege | CT-COMPLIANCE | IO | 4 | 4 | 16 High | CTL-09, CTL-08, CTL-29 | 4 Low | = inherent; verified CTL-09, CTL-08; pending CTL-29 | M03 |
| R-012 | Forged KYC provider webhook | Spoofing | SVC-KYC | I | 4 | 4 | 16 High | CTL-25, CTL-23, CTL-28 | 3 Low | = inherent; verified CTL-25, CTL-23; pending CTL-28 | M09 |
| R-022 | Stale NAV used for issuance or redemption pricing | Tampering | CT-ORACLE-ADAPTER | I | 4 | 4 | 16 High | CTL-14, CTL-15, CTL-29 | 6 Medium | = inherent; verified CTL-14, CTL-15; pending CTL-29 | M06 |
| R-034 | Broken object-level authorisation exposes another investor's holdings or KYC data | Information Disclosure | SVC-API | C | 4 | 4 | 16 High | CTL-22, CTL-26, CTL-28 | 3 Low | = inherent; verified CTL-22, CTL-26; pending CTL-28 | M09 |
| R-036 | Session hijacking or credential stuffing | Spoofing | SVC-API | CI | 4 | 4 | 16 High | CTL-21, CTL-24, CTL-29 | 6 Medium | = inherent; verified CTL-21, CTL-24; pending CTL-29 | M09 |
| R-041 | Undetected suspicious on-chain activity | Repudiation | SVC-MONITOR | IA | 4 | 4 | 16 High | CTL-29, CTL-30, CTL-28, CTL-41 | 6 Medium | = inherent (controls not yet verified) | M10 |
| R-001 | Unauthorised minting through a compromised minter key | Elevation of Privilege | CT-TOKEN | IO | 3 | 5 | 15 High | CTL-36, CTL-03, CTL-11, CTL-29, CTL-07, CTL-41 | 4 Low | = inherent; verified CTL-03, CTL-11, CTL-07; pending CTL-36, CTL-29, CTL-41 | M05 |
| R-002 | Issuance not backed by eligible reserves | Tampering | SVC-RECON | IO | 3 | 5 | 15 High | CTL-11, CTL-12, CTL-13, CTL-29 | 4 Low | = inherent; verified CTL-11, CTL-12, CTL-13; pending CTL-29 | M02 |
| R-003 | Forged or altered custodian holdings statement | Spoofing | SVC-CUSTODIAN | IO | 3 | 5 | 15 High | CTL-12, CTL-13, CTL-28 | 4 Low | = inherent; verified CTL-12, CTL-13; pending CTL-28 | M02 |
| R-013 | Signature replay across transactions, chains or contracts | Spoofing | SVC-SIGNER | IO | 3 | 5 | 15 High | CTL-04, CTL-28 | 4 Low | = inherent; verified CTL-04; pending CTL-28 | M04 |
| R-014 | Approver signs a different transaction than displayed (blind signing) | Tampering | SVC-APPROVAL | IO | 3 | 5 | 15 High | CTL-05, CTL-03, CTL-36, CTL-28 | 8 Medium | = inherent; verified CTL-05, CTL-03; pending CTL-36, CTL-28 | M04 |
| R-016 | Extraction of signing keys from the signer | Information Disclosure | SVC-SIGNER | CIO | 3 | 5 | 15 High | CTL-36, CTL-27, CTL-02, CTL-29, CTL-30 | 8 Medium | = inherent; verified CTL-02; pending CTL-36, CTL-27, CTL-29, CTL-30 | M04 |
| R-017 | Signer used as an oracle to sign arbitrary payloads | Elevation of Privilege | SVC-SIGNER | IO | 3 | 5 | 15 High | CTL-36, CTL-05, CTL-03, CTL-28 | 4 Low | = inherent; verified CTL-05, CTL-03; pending CTL-36, CTL-28 | M04 |
| R-019 | Malicious or faulty contract upgrade | Tampering | CT-GOVERNANCE | IOA | 3 | 5 | 15 High | CTL-06, CTL-35, CTL-03, CTL-31 | 4 Low | = inherent; verified CTL-06, CTL-35, CTL-03; pending CTL-31 | M05 |
| R-023 | Manipulated or erroneous valuation update | Tampering | SVC-VALUATION | I | 3 | 5 | 15 High | CTL-14, CTL-15, CTL-03, CTL-29 | 4 Low | = inherent; verified CTL-14, CTL-15, CTL-03; pending CTL-29 | M06 |
| R-024 | Decimal or unit mismatch in valuation | Tampering | CT-ORACLE-ADAPTER | I | 3 | 5 | 15 High | CTL-14, CTL-18 | 4 Low | target (controls implemented) | M06 |
| R-026 | Redemption settled twice | Tampering | CT-VAULT | IO | 3 | 5 | 15 High | CTL-16, CTL-18, CTL-28 | 4 Low | = inherent; verified CTL-16, CTL-18; pending CTL-28 | M07 |
| R-030 | Replayed or duplicated cross-chain settlement message | Spoofing | CT-SETTLEMENT | IO | 3 | 5 | 15 High | CTL-19, CTL-20 | 4 Low | target (controls implemented) | M08 |
| R-031 | Forged cross-chain message from an unauthorised relayer | Spoofing | SVC-RELAYER | IO | 3 | 5 | 15 High | CTL-19, CTL-04, CTL-20 | 4 Low | target (controls implemented) | M08 |
| R-035 | Investor reaches administrative functions | Elevation of Privilege | SVC-API | IO | 3 | 5 | 15 High | CTL-22, CTL-21, CTL-03, CTL-28, CTL-29 | 4 Low | = inherent; verified CTL-22, CTL-21, CTL-03; pending CTL-28, CTL-29 | M09 |
| R-040 | Compromised dependency, compiler or CI action | Tampering | INF-CICD | ICO | 3 | 5 | 15 High | CTL-32, CTL-31, CTL-27 | 8 Medium | = inherent (controls not yet verified) | M10 |
| R-044 | On-chain balance diverges from legal ownership register | Tampering | LEGAL-REGISTER | IO | 3 | 5 | 15 High | CTL-34, CTL-37, CTL-28, CTL-42 | 8 Medium | = inherent; verified CTL-34, CTL-37; pending CTL-28, CTL-42 | M02 |
| R-047 | SQL injection or over-privileged database access | Tampering | DS-POSTGRES | CI | 3 | 5 | 15 High | CTL-23, CTL-22, CTL-26, CTL-29 | 4 Low | = inherent; verified CTL-23, CTL-22, CTL-26; pending CTL-29 | M09 |
| R-005 | Duplicate or double-counted reserve records | Tampering | SVC-ASSET-REGISTRY | IO | 3 | 4 | 12 High | CTL-13, CTL-12 | 3 Low | target (controls implemented) | M02 |
| R-006 | Overstated assurance from proof-of-reserve | Repudiation | CT-RESERVE | IO | 4 | 3 | 12 High | CTL-34, CTL-13, CTL-12 | 6 Medium | target (controls implemented) | M02 |
| R-008 | Expired or revoked KYC claim still grants eligibility | Elevation of Privilege | CT-IDENTITY-REGISTRY | I | 4 | 3 | 12 High | CTL-08, CTL-09, CTL-29 | 3 Low | = inherent; verified CTL-08, CTL-09; pending CTL-29 | M03 |
| R-009 | Rogue or compromised claim issuer | Spoofing | CT-IDENTITY-REGISTRY | IO | 3 | 4 | 12 High | CTL-08, CTL-01, CTL-29 | 4 Low | = inherent; verified CTL-08, CTL-01; pending CTL-29 | M03 |
| R-010 | Unauthorised modification of identity records | Tampering | CT-IDENTITY-REGISTRY | IOA | 3 | 4 | 12 High | CTL-01, CTL-02, CTL-28 | 3 Low | = inherent; verified CTL-01, CTL-02; pending CTL-28 | M03 |
| R-011 | Personal data written on-chain | Information Disclosure | CT-IDENTITY-REGISTRY | C | 3 | 4 | 12 High | CTL-10, CTL-31 | 4 Low | = inherent; verified CTL-10; pending CTL-31 | M03 |
| R-015 | Insufficient or duplicate approvals counted as quorum | Elevation of Privilege | SVC-APPROVAL | I | 3 | 4 | 12 High | CTL-03, CTL-02, CTL-28 | 3 Low | = inherent; verified CTL-03, CTL-02; pending CTL-28 | M04 |
| R-020 | Pause function abused or unavailable | Denial of Service | CT-GOVERNANCE | A | 3 | 4 | 12 High | CTL-07, CTL-02, CTL-30 | 6 Medium | = inherent; verified CTL-07, CTL-02; pending CTL-30 | M05 |
| R-027 | Share price manipulation through donation or rounding | Tampering | CT-VAULT | I | 3 | 4 | 12 High | CTL-18, CTL-09 | 3 Low | target (controls implemented) | M07 |
| R-028 | Redemption run exceeding available liquidity | Denial of Service | CT-VAULT | AO | 3 | 4 | 12 High | CTL-17, CTL-16, CTL-29 | 6 Medium | = inherent; verified CTL-17, CTL-16; pending CTL-29 | M07 |
| R-033 | Partial DvP settlement leaves one leg executed | Denial of Service | CT-SETTLEMENT | IAO | 3 | 4 | 12 High | CTL-20, CTL-29, CTL-30, CTL-39 | 6 Medium | = inherent; verified CTL-20, CTL-39; pending CTL-29, CTL-30 | M08 |
| R-039 | Audit log tampering or deletion | Repudiation | SVC-AUDIT | I | 3 | 4 | 12 High | CTL-28, CTL-29, CTL-40 | 3 Low | = inherent (controls not yet verified) | M10 |
| R-043 | Lab code or keys used against a public network | Elevation of Privilege | INF-NODE | IC | 3 | 4 | 12 High | CTL-33, CTL-27, CTL-31 | 3 Low | = inherent; verified CTL-33; pending CTL-27, CTL-31 | M01 |
| R-046 | KYC documents exposed in transit or over-collected | Information Disclosure | SVC-KYC | C | 3 | 4 | 12 High | CTL-26, CTL-23, CTL-29 | 3 Low | = inherent; verified CTL-26, CTL-23; pending CTL-29 | M09 |
| R-032 | Settlement acted on before source-chain finality | Tampering | SVC-RELAYER | IO | 2 | 5 | 10 High | CTL-20, CTL-38 | 4 Low | = inherent; verified CTL-20; pending CTL-38 | M08 |
| R-021 | Privileged action without attributable record | Repudiation | CT-GOVERNANCE | I | 3 | 3 | 9 Medium | CTL-28, CTL-02, CTL-29, CTL-41 | 3 Low | = inherent; verified CTL-02; pending CTL-28, CTL-29, CTL-41 | M05 |
| R-025 | Oracle unavailability halts operations without a safe state | Denial of Service | CT-ORACLE-ADAPTER | AI | 3 | 3 | 9 Medium | CTL-15, CTL-30 | 4 Low | = inherent; verified CTL-15; pending CTL-30 | M06 |
| R-029 | Pending redemption requests not traceable | Repudiation | CT-VAULT | I | 3 | 3 | 9 Medium | CTL-16, CTL-28 | 2 Low | = inherent; verified CTL-16; pending CTL-28 | M07 |
| R-045 | Lost investor wallet strands entitlement | Denial of Service | EXT-WALLET | AO | 3 | 3 | 9 Medium | CTL-37, CTL-03, CTL-28 | 4 Low | = inherent; verified CTL-37, CTL-03; pending CTL-28 | M03 |
| R-037 | API resource exhaustion | Denial of Service | SVC-API | A | 4 | 2 | 8 Medium | CTL-24, CTL-23 | 4 Low | target (controls implemented) | M09 |
| R-042 | Tampered or wrong RPC data drives off-chain decisions | Spoofing | INF-NODE | I | 2 | 4 | 8 Medium | CTL-38, CTL-13 | 3 Low | = inherent; verified CTL-13; pending CTL-38 | M10 |

## Inherent risk heat map (threat numbers)

| Likelihood \ Impact | I1 | I2 | I3 | I4 | I5 |
|---|---|---|---|---|---|
| **L5** | . | . | . | . | . |
| **L4** | . | 037 | 006, 008 | 004, 007, 012, 022, 034, 036, 041 | 018, 038 |
| **L3** | . | . | 021, 025, 029, 045 | 005, 009, 010, 011, 015, 020, 027, 028, 033, 039, 043, 046 | 001, 002, 003, 013, 014, 016, 017, 019, 023, 024, 026, 030, 031, 035, 040, 044, 047 |
| **L2** | . | . | . | 042 | 032 |
| **L1** | . | . | . | . | . |

## Target residual heat map (after planned controls are verified)

| Likelihood \ Impact | I1 | I2 | I3 | I4 | I5 |
|---|---|---|---|---|---|
| **L5** | . | . | . | . | . |
| **L4** | . | . | . | . | . |
| **L3** | . | . | . | . | . |
| **L2** | . | 025, 037, 045 | 004, 006, 020, 022, 028, 033, 036, 041 | 014, 016, 040, 044 | . |
| **L1** | . | 029 | 005, 008, 010, 012, 015, 021, 027, 034, 039, 042, 043, 046 | 001, 002, 003, 007, 009, 011, 013, 017, 018, 019, 023, 024, 026, 030, 031, 032, 035, 038, 047 | . |
