# Module 03 - On-chain Identity and Compliance

> **Status: implemented in Phase 2 (2026-12-20).** All results below come from executed runs; raw outputs are in
> [`docs/reports/phase-2-evidence/`](../docs/reports/phase-2-evidence/). Investors, KYC providers and countries are
> fictional. No personal data exists on-chain or in the repository beyond invented names in the seed file.

## 1. Executive Summary

A restricted security may only be held by investors who passed KYC and are eligible. This module enforces that on
the token itself, on every balance-changing path, while keeping personal data off the chain:

- `IdentityRegistry` links wallets to a **salted 32-byte identity reference**, records which **claim issuers** are
  trusted for which topics, and stores claims with **expiry and revocation**. Validity is evaluated at the moment of
  use, so expiry, revocation or removal of an issuer takes effect on the very next transfer (CTL-08).
- `Compliance` checks both parties' verification, blocked jurisdictions and a holding limit. `RWAToken` calls it
  from OpenZeppelin v5's single `_update` hook, which mint, transfer and transferFrom all pass through (CTL-09).
- Only opaque references reach the chain; a Semgrep rule fails the build if a contract gains a string field
  (CTL-10).
- Lost wallets are recovered by a **two-role, delayed** procedure to a wallet of the same identity (CTL-37, partial).

Results: 15 identity tests, 23 token tests (shared with Module 02), 3 invariants over 8,192 random calls, 12 Python
tests and 2 end-to-end checks on Anvil, all passing; all five identity, compliance and recovery mutants were caught.

The design decision worth discussing with compliance teams is **evaluation on use**: an issuer that is
de-listed takes every claim it ever issued with it, immediately. That is the right failure mode for a compromised
KYC provider, and a painful one for a merely late renewal, so it needs an operational playbook.

## 2. Business Context

Programme terms (fictional) restrict holding to professional investors from permitted jurisdictions who hold a
current KYC claim. Example Issuer Bank's onboarding team (registrar) links wallets; a contracted KYC provider issues
claims; the compliance officer can freeze wallets, block jurisdictions and propose recoveries.

| Stakeholder | Need |
|---|---|
| Compliance officer | Transfers to ineligible persons are impossible, not just detectable |
| Investor | Privacy: nobody can learn their identity from the chain; recovery if a wallet is lost |
| KYC provider | A narrow role: issue and revoke its own claim topics, nothing else |
| Regulator / auditor | Evidence that rules apply on every path and that PII is not published |

## 3. Technical Background

ERC-3643 (T-REX) is the reference standard for permissioned tokens: an identity per investor (ONCHAINID),
claims from trusted issuers, claim topics, and a compliance contract consulted on transfer. The lab implements the
security-relevant subset with simpler interfaces and documents the differences in
[ADR-0007](../docs/architecture/adr/ADR-0007-erc3643-approximation.md).

| Concept | Lab implementation |
|---|---|
| Identity | `identityRef = keccak256("rwa-lab:identity-ref:v1" ‖ salt ‖ investorId)`, salt = 32 random bytes kept off-chain |
| Claim | `{issuer, issuedAt, expiresAt, revoked, claimRef}` per identity and topic; `claimRef` binds salt, investor, topic, KYC case and expiry |
| Topics | 1 = KYC passed, 2 = eligible (professional) investor; both required by default |
| Trusted issuers | Bitmask of topics per issuer; mask 0 removes the issuer |
| Transfer rules | Receiver verified; sender verified (except on issuance and governed recovery); neither in a blocked country; receiver under the holding limit; neither frozen |

## 4. System Architecture

```mermaid
flowchart LR
    INV[Investor wallet] -->|transfer / transferFrom| TOK[RWAToken _update]
    MINT[Minter] -->|mint| TOK
    TOK -->|check from, to, amount| CMP[Compliance]
    CMP -->|isVerified, countryOf| IDR[IdentityRegistry]
    KYC[KYC provider, trusted for topics 1-2] -->|issueClaim / revokeClaim| IDR
    REG[Registrar] -->|registerIdentity wallet to identityRef| IDR
    ADM[Issuer admin] -->|setTrustedIssuer, setRequiredTopics| IDR
    CO[Compliance officer] -->|freeze, block country, proposeRecovery| TOK
    RA[Recovery agent] -->|executeRecovery after 2 days| TOK
    DB[(Off-chain investor DB: names, DOB, salts)] -.->|salted refs only| REG
```

| Component | Code |
|---|---|
| `IdentityRegistry` | [`contracts/src/identity/IdentityRegistry.sol`](../contracts/src/identity/IdentityRegistry.sol) |
| `Compliance` | [`contracts/src/identity/Compliance.sol`](../contracts/src/identity/Compliance.sol) |
| `RWAToken` (`_update`, freeze, recovery) | [`contracts/src/token/RWAToken.sol`](../contracts/src/token/RWAToken.sol) |
| Simulated KYC provider, salted refs | [`backend/app/services/identity.py`](../backend/app/services/identity.py) |
| Investor tables (PII off-chain) | [`backend/app/db/migrations/0001_phase2_reserves_identity.sql`](../backend/app/db/migrations/0001_phase2_reserves_identity.sql) |
| Fictional investors | [`backend/app/data/fictional_investors.json`](../backend/app/data/fictional_investors.json) |

## 5. Security Threats

| Threat | Description | Inherent | How this module tests it |
|---|---|---|---|
| TM-007 | Transfer to an unverified or ineligible investor | 16 High | Mint/transfer/transferFrom to unregistered, claimless and retail wallets; fuzz over receivers; INV-01 |
| TM-008 | Expired or revoked KYC claim still grants eligibility | 12 High | Expiry boundary, revocation, ineligible sender |
| TM-009 | Rogue or compromised claim issuer | 12 High | Untrusted issuer, topic limits, de-listing |
| TM-010 | Unauthorised modification of identity records | 12 High | Role checks, no silent re-linking |
| TM-011 | Personal data written on-chain | 12 High | Calldata scan, enumeration attack on unsalted ids, Semgrep rule |
| TM-045 | Lost investor wallet strands entitlement | 9 Medium | Governed recovery tests |
| TM-044 | On-chain balance diverges from legal register | 15 High | Recovery re-checks identity; register aggregates per investor (Module 02) |

## 6. Security Assumptions

1. The registrar verifies off-chain that a wallet belongs to the investor before linking it.
2. The KYC provider performs real checks; the chain can only enforce that its claims are current and that it is
   still trusted.
3. Identity salts and the investor database are protected off-chain (field encryption is a Module 09 control).
4. Role holders are distinct accounts. Phase 2 tests separated roles; enforcing separation through governance is
   Module 05.
5. Country codes are fictional ISO-style numeric codes (901 Examplia, 902 Sampleland, 999 Restrictia).

## 7. Security Controls

| Control | Status | What was built | Evidence |
|---|---|---|---|
| CTL-08 Identity registry, trusted issuers, expiry, revocation | **implemented** | Evaluation on use; topic bitmask per issuer; claim lifetime capped at 400 days; claims only for known identities | ID-SC-01..13, F1..F2; TOK-SC-09..11; MUT-08, MUT-09; E2E-P2-05 |
| CTL-09 Compliance on every balance-changing path | **implemented** | Single `_update` hook; sender and receiver checks; countries; holding limit; freeze; pause | TOK-SC-05..15, F1; INV-01, INV-03; MUT-02, MUT-03; E2E-P2-07 |
| CTL-10 No personal data on-chain | **implemented** | Salted `identityRef`, opaque `claimRef`, numeric country only; Semgrep rule `rwa-lab-solidity-no-string-pii` | ID-SC-13; ID-PY-01..03; SEC-SG-01 |
| CTL-37 Governed recovery and forced transfer | partial | Compliance proposes, recovery agent executes after 2 days, same identity re-checked at execution, lost wallet frozen, events | TOK-SC-16..20; MUT-10. Timelock and M-of-N: Module 05 |

## 8. Test Environment

Same as [Module 02 section 8](../02-proof-of-reserve/README.md#8-test-environment): Foundry v1.10.1, solc 0.8.39,
OpenZeppelin v5.7.0, CI profile with 1024 fuzz runs and 256 x 32 invariant calls, Python 3.13 with hypothesis,
local Anvil (31337). Run in the cloud sandbox on 2026-12-20; not yet on Lex's Windows machine.

## 9. Security Test Cases

| Test ID | Security objective | Threat | Preconditions | Expected behaviour | Actual behaviour | Evidence | Status | Remediation recommendation |
|---|---|---|---|---|---|---|---|---|
| ID-SC-01/02 | Verified iff registered with valid claims | TM-007 | alice, bob onboarded; carol claimless; dave unknown | true / false | As expected | [forge-test.txt](../docs/reports/phase-2-evidence/forge-test.txt) | Pass | - |
| ID-SC-03 | Every required topic needed | TM-007 | KYC only | Not verified | As expected | same | Pass | - |
| ID-SC-04 | Expiry exact at `expiresAt` | TM-008 | Claim | Valid at t-1, invalid at t | As expected | same | Pass | - |
| ID-SC-05 | Revocation by issuer/admin only | TM-008 | Claim | Attacker refused; admin revokes | As expected | same | Pass | - |
| ID-SC-06/07 | Untrusted issuer refused; issuer limited to its topics | TM-009 | Rogue issuer | `IssuerNotTrusted` | As expected | same | Pass | - |
| ID-SC-08 | De-listing an issuer voids its claims | TM-009 | Mask 0 | Nobody it vouched for is verified | As expected | same | Pass | Playbook for mass re-KYC |
| ID-SC-09 | Claim lifetime bounded | TM-008 | - | > 400 days or past expiry refused | As expected | same | Pass | - |
| ID-SC-10/11 | Only registrar links; no silent re-link | TM-010 | Attacker | Unauthorised / `AlreadyRegistered` | As expected | same | Pass | - |
| ID-SC-12 | No claims for unknown identities | TM-009 | Ghost ref | `UnknownIdentity` | As expected | same | Pass | - |
| ID-SC-13 | Only opaque references stored | TM-011 | - | bytes32 refs, numeric country | As expected | same | Pass | - |
| ID-SC-F1/F2 | Fuzz: verification follows expiry; mask alone governs issuance | TM-008/009 | 1024 runs | No counter-example | None | same | Pass | - |
| TOK-SC-05..08 | Mint, transfer, transferFrom to unverified / claimless refused | TM-007 | Token | `TransferNotCompliant(1)` | As expected | same | Pass | - |
| TOK-SC-09..12 | Expired, revoked, de-listed issuer, ineligible sender | TM-008/009 | Holders | Refused (reason 1 or 2) | As expected | same | Pass | - |
| TOK-SC-13 | Blocked country, holding limit | TM-007 | Rules set | Reasons 3 and 5 | As expected | same | Pass | Done in Phase 5: per-identity limit (IDL-SC) |
| TOK-SC-14 | Freeze both directions; pause; pauser cannot unpause | TM-007 | - | Reverts | As expected | same | Pass | - |
| TOK-SC-15 | Redemption burn still works for an ineligible holder | TM-045 | Revoked claim | Burn succeeds | As expected | same | Pass | - |
| TOK-SC-16..20 | Recovery: delay, same identity, roles separated, cancel/close, re-check at execution | TM-045, TM-044 | Second wallet for alice | As specified | As expected | same | Pass | Add timelock + M-of-N (Module 05) |
| TOK-SC-F1 | Fuzz: any receiver succeeds iff verified | TM-007 | 1024 runs | Holds | Holds | same | Pass | - |
| INV-01 | No wallet ever gains tokens while unverified, on any path | TM-007/008 | 256 x 32 random calls incl. revocations, de-listing, time jumps | 0 violations | 0 | same | Pass | - |
| INV-03 | Never-verified wallets never hold | TM-007 | Same run | 0 balance | 0 | same | Pass | - |
| ID-PY-01/02 | Salted refs unlinkable; unsalted ids reversed by enumeration, salted not | TM-011 | 10,000 guesses | Unsalted found, salted not | As expected | [pytest-backend.txt](../docs/reports/phase-2-evidence/pytest-backend.txt) | Pass | - |
| ID-PY-03 | No name, DOB, investor id or KYC case id in on-chain calldata | TM-011 | 4 fictional investors | Absent | Absent | same | Pass | - |
| ID-PY-04..08 | Retail gets KYC only; validity bounded; salt length; claimRef binds every input; fictional data | TM-007/008 | - | As specified | As expected | same | Pass | - |
| IDL-SC-01..06, F1 | Holding limit per identity: counts all wallets, own-wallet moves and recovery do not count, exemption, wallet cap | TM-007 | Limit set, several wallets | Reason 6 above the limit | As expected | [forge-test.txt](../docs/reports/phase-5-evidence/forge-test.txt) | Pass | - |
| SEC-SG-01 | PII rule fires on a `string` field in a contract | TM-011 | Bad fixture | Rule fires | Fires | [semgrep-rule-selftest.txt](../docs/reports/phase-2-evidence/semgrep-rule-selftest.txt) | Pass | - |
| E2E-P2-05/07 | On Anvil: professionals verified, retail not; transfer to retail refused | TM-007 | Local chain | As specified | As expected | [e2e-phase2.txt](../docs/reports/phase-2-evidence/e2e-phase2.txt) | Pass | - |
| MUT-02, 03, 08, 09, 10 | Removing compliance, sender, issuer-trust, expiry/revocation or recovery re-check fails tests | All | Mutation script | Killed | 5/5 killed | [mutation-check.txt](../docs/reports/phase-2-evidence/mutation-check.txt) | Pass | - |

## 10. Expected Results

- No path (mint, transfer, transferFrom, recovery) credits a wallet that is not verified at that moment.
- Expiry, revocation and issuer removal take effect without any clean-up transaction.
- Only the roles named in section 2 can change identities, issuers, rules or balances outside normal transfers.
- On-chain data for an investor is limited to a salted reference, opaque claim references and a numeric country.

## 11. Actual Results

Executed on 2026-12-20 in the cloud sandbox.

| Suite | Result |
|---|---|
| IdentityRegistry (forge) | **15 passed** |
| RWAToken (forge, shared with Module 02) | **23 passed** |
| Invariants (CI profile) | **3 invariants, 256 runs x 32 calls, 0 violations**; sanity test passed |
| Module 03 Python (`test_identity_offchain.py`) | **12 passed** |
| End-to-end on Anvil | E2E-P2-05 and E2E-P2-07 passed (10/10 overall) |
| Mutants for this module | MUT-02, 03, 08, 09, 10 killed |
| Semgrep incl. new PII rule | 0 findings; rule self-test passes |

Findings during development (real, not staged):

1. **Reason codes depend on check order.** When an issuer is de-listed, both parties lose eligibility; the
   receiver is checked first, so the refusal reads `RECEIVER_NOT_VERIFIED`, not `SENDER_NOT_VERIFIED`. The test
   expectation was corrected and now also asserts that the sender is unverified. Worth knowing when support staff
   explain refusals.
2. **Forge lint flagged `_issuerTopics` as an access-control change without an event**; the event was already
   emitted, so it is a false positive and is annotated as such.

## 12. Residual Risks

- ~~Holding limit is per wallet, not per identity.~~ **Closed in Phase 5 (2026-12-29).** `Compliance` now also has a
  limit per identity across all its wallets (`IDENTITY_LIMIT_EXCEEDED`; tests IDL-SC-01..06, IDL-SC-F1; mutants
  MUT-37..39). It is cheap only because an identity can have at most 10 wallets, and it cannot see one person who
  holds two identities: that remains a KYC question. Setting a limit exempts nobody by default, so custody or escrow
  identities need `setLimitExempt`.
- **Evaluation on use is unforgiving.** A KYC provider outage or late renewal freezes affected investors' ability
  to transfer. Needs monitoring of upcoming expiries (Module 10) and a renewal runbook.
- **Claims are trusted by sender, not by signature.** A compromised KYC provider key can write claims until it is
  de-listed. Off-chain signed claims and an issuer key policy are Module 04 topics.
- **Registrar is a single role** that could link an attacker's wallet to a real identity reference; separation of
  duties and four-eyes approval arrive with the role matrix (Module 05).
- **Recovery has a fixed 2-day delay but no governance timelock or quorum** (CTL-37 partial).
- **Admins can grant every role to one account.** Tests use separate accounts; enforcement is Module 05.
- Personal data in the off-chain database is encrypted at field level since Phase 5 ([Module 09](../09-web-api-security/README.md)).

## 13. Financial Institution Implications

- On-chain enforcement turns compliance rules into **preventive** controls. That shifts the operational burden to
  keeping claims current: expiry calendars, renewal SLAs and incident playbooks for de-listing a KYC provider.
- **Privacy by design is testable.** Salted references and a static rule against string storage are cheap; an
  enumeration test shows why unsalted hashes of customer ids are not anonymisation.
- Wallet recovery is a **forced transfer** in legal terms. It needs the same governance as any other corporate
  action: documented request, independent approval, delay, audit trail.
- An "ERC-3643-like" label is not conformance. Vendors' implementations should be reviewed against the threats in
  this module, not against the name of a standard.

## 14. References

- ERC-3643 (T-REX) and ONCHAINID (ERC-734/735) - basis for the approximation in ADR-0007
- OpenZeppelin Contracts v5.7.0 (`ERC20._update`, `AccessControl`, `Pausable`)
- GDPR Art. 25 (data protection by design) and the general principle of keeping personal data off immutable ledgers
- ISO/IEC 27001:2022 Annex A 5.15, 5.16, 5.34, 8.11; NIST CSF 2.0 PR.AA, PR.DS; OWASP SCSVS (AUTH, GOV)
- Lab: [ADR-0007](../docs/architecture/adr/ADR-0007-erc3643-approximation.md), [threat model](../THREAT_MODEL.md)

## 15. LinkedIn Article Draft

See [docs/articles/03-identity-security.md](../docs/articles/03-identity-security.md) (300-500 words, length
checked by REPO-11).
