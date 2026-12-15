<!-- GENERATED FILE - do not edit by hand. Source: 01-threat-modeling/model/*.yaml. Regenerate with `make threat-model`. -->
# Threat Catalogue (STRIDE)

## Spoofing (8)

### TM-003 - Forged or altered custodian holdings statement

- **Component:** SVC-CUSTODIAN  |  **Flows:** DF-05  |  **Trust boundaries:** TB-06
- **Assets:** A-CUSTODY-RECORDS  |  **Impact:** Integrity, Ownership records
- **Inherent:** L3 x I5 = 15 (High)  |  **Target residual:** 4 (Low)
- **Controls:** CTL-12, CTL-13, CTL-28  |  **Validated in:** Module 02

An attacker or faulty integration injects a statement that appears to come from the custodian, inflating reported reserves.

### TM-009 - Rogue or compromised claim issuer

- **Component:** CT-IDENTITY-REGISTRY  |  **Flows:** DF-04  |  **Trust boundaries:** TB-08
- **Assets:** A-KYC-CLAIMS  |  **Impact:** Integrity, Ownership records
- **Inherent:** L3 x I4 = 12 (High)  |  **Target residual:** 4 (Low)
- **Controls:** CTL-08, CTL-01, CTL-29  |  **Validated in:** Module 03

A claim issuer key that is not (or no longer) trusted issues eligibility claims for attacker-controlled wallets.

### TM-012 - Forged KYC provider webhook

- **Component:** SVC-KYC  |  **Flows:** DF-03  |  **Trust boundaries:** TB-06
- **Assets:** A-KYC-CLAIMS  |  **Impact:** Integrity
- **Inherent:** L4 x I4 = 16 (High)  |  **Target residual:** 3 (Low)
- **Controls:** CTL-25, CTL-23, CTL-28  |  **Validated in:** Module 09

An attacker posts a fake "KYC approved" webhook to the platform, causing an eligibility claim to be issued without verification.

### TM-013 - Signature replay across transactions, chains or contracts

- **Component:** SVC-SIGNER  |  **Flows:** DF-10, DF-11  |  **Trust boundaries:** TB-05
- **Assets:** A-APPROVAL-RECORDS, A-TOKEN-LEDGER  |  **Impact:** Integrity, Ownership records
- **Inherent:** L3 x I5 = 15 (High)  |  **Target residual:** 4 (Low)
- **Controls:** CTL-04, CTL-28  |  **Validated in:** Module 04

A valid approval signature is replayed with a reused nonce, after expiry, on a different chain id or against a different contract address.

### TM-030 - Replayed or duplicated cross-chain settlement message

- **Component:** CT-SETTLEMENT  |  **Flows:** DF-15  |  **Trust boundaries:** TB-09
- **Assets:** A-XCHAIN-MESSAGES, A-TOKEN-LEDGER  |  **Impact:** Integrity, Ownership records
- **Inherent:** L3 x I5 = 15 (High)  |  **Target residual:** 4 (Low)
- **Controls:** CTL-19, CTL-20  |  **Validated in:** Module 08

The same lock or burn message is delivered twice, minting twice on the destination chain.

### TM-031 - Forged cross-chain message from an unauthorised relayer

- **Component:** SVC-RELAYER  |  **Flows:** DF-15  |  **Trust boundaries:** TB-09
- **Assets:** A-XCHAIN-MESSAGES, A-TOKEN-LEDGER  |  **Impact:** Integrity, Ownership records
- **Inherent:** L3 x I5 = 15 (High)  |  **Target residual:** 4 (Low)
- **Controls:** CTL-19, CTL-04, CTL-20  |  **Validated in:** Module 08

Destination contract accepts a message that was never emitted on the source chain, creating unbacked tokens.

### TM-036 - Session hijacking or credential stuffing

- **Component:** SVC-API  |  **Flows:** DF-01  |  **Trust boundaries:** TB-01, TB-02
- **Assets:** A-SESSION  |  **Impact:** Confidentiality, Integrity
- **Inherent:** L4 x I4 = 16 (High)  |  **Target residual:** 6 (Medium)
- **Controls:** CTL-21, CTL-24, CTL-29  |  **Validated in:** Module 09

Long-lived or predictable sessions and password-only login let attackers impersonate investors or staff.

### TM-042 - Tampered or wrong RPC data drives off-chain decisions

- **Component:** INF-NODE  |  **Flows:** DF-16  |  **Trust boundaries:** TB-04
- **Assets:** A-TOKEN-LEDGER, A-AUDIT-LOGS  |  **Impact:** Integrity
- **Inherent:** L2 x I4 = 8 (Medium)  |  **Target residual:** 3 (Low)
- **Controls:** CTL-38, CTL-13  |  **Validated in:** Module 10

A malicious or faulty RPC endpoint reports false balances or events, causing reconciliation and monitoring to reach wrong conclusions.

## Tampering (15)

### TM-002 - Issuance not backed by eligible reserves

- **Component:** SVC-RECON  |  **Flows:** DF-06, DF-11  |  **Trust boundaries:** TB-04
- **Assets:** A-TOKEN-LEDGER, A-CUSTODY-RECORDS, A-RESERVE-ATTESTATION  |  **Impact:** Integrity, Ownership records
- **Inherent:** L3 x I5 = 15 (High)  |  **Target residual:** 4 (Low)
- **Controls:** CTL-11, CTL-12, CTL-13, CTL-29  |  **Validated in:** Module 02

Tokens are issued against reserves that are ineligible, already pledged or not yet settled at the custodian, so supply exceeds backing.

### TM-004 - Stale reserve attestation accepted as current

- **Component:** CT-RESERVE  |  **Flows:** DF-06  |  **Trust boundaries:** TB-04
- **Assets:** A-RESERVE-ATTESTATION  |  **Impact:** Integrity, Ownership records
- **Inherent:** L4 x I4 = 16 (High)  |  **Target residual:** 6 (Medium)
- **Controls:** CTL-12, CTL-11, CTL-29  |  **Validated in:** Module 02

An old Merkle root continues to authorise issuance after reserves have been reduced, because freshness is not enforced.

### TM-005 - Duplicate or double-counted reserve records

- **Component:** SVC-ASSET-REGISTRY  |  **Flows:** DF-05, DF-06  |  **Trust boundaries:** TB-06
- **Assets:** A-CUSTODY-RECORDS, A-RESERVE-ATTESTATION  |  **Impact:** Integrity, Ownership records
- **Inherent:** L3 x I4 = 12 (High)  |  **Target residual:** 3 (Low)
- **Controls:** CTL-13, CTL-12  |  **Validated in:** Module 02

The same bond position appears twice (or under two programmes), so reserve totals are overstated while every individual record looks valid.

### TM-010 - Unauthorised modification of identity records

- **Component:** CT-IDENTITY-REGISTRY  |  **Flows:** DF-04  |  **Trust boundaries:** TB-07, TB-08
- **Assets:** A-KYC-CLAIMS, A-TOKEN-LEDGER  |  **Impact:** Integrity, Ownership records, Availability
- **Inherent:** L3 x I4 = 12 (High)  |  **Target residual:** 3 (Low)
- **Controls:** CTL-01, CTL-02, CTL-28  |  **Validated in:** Module 03

An account without the registry agent role binds, re-binds or deletes wallet-to-identity links, enabling ownership hijack or denial of service against an investor.

### TM-014 - Approver signs a different transaction than displayed (blind signing)

- **Component:** SVC-APPROVAL  |  **Flows:** DF-09, DF-10  |  **Trust boundaries:** TB-02, TB-05
- **Assets:** A-APPROVAL-RECORDS, A-PRIVILEGED-KEYS  |  **Impact:** Integrity, Ownership records
- **Inherent:** L3 x I5 = 15 (High)  |  **Target residual:** 8 (Medium)
- **Controls:** CTL-05, CTL-03, CTL-36, CTL-28  |  **Validated in:** Module 04

A compromised front end or service shows approvers a benign payload while the signer receives a malicious one (changed recipient, amount or target function).

### TM-019 - Malicious or faulty contract upgrade

- **Component:** CT-GOVERNANCE  |  **Flows:** DF-14, DF-19  |  **Trust boundaries:** TB-08, TB-11
- **Assets:** A-CONTRACT-AUTHORITY, A-TOKEN-LEDGER  |  **Impact:** Integrity, Ownership records, Availability
- **Inherent:** L3 x I5 = 15 (High)  |  **Target residual:** 4 (Low)
- **Controls:** CTL-06, CTL-35, CTL-03, CTL-31  |  **Validated in:** Module 05

An upgrade replaces logic or corrupts the storage layout, changing balances or removing compliance checks, with no time for holders or the issuer's control functions to react.

### TM-022 - Stale NAV used for issuance or redemption pricing

- **Component:** CT-ORACLE-ADAPTER  |  **Flows:** DF-08  |  **Trust boundaries:** TB-04
- **Assets:** A-VALUATION, A-REDEMPTIONS  |  **Impact:** Integrity
- **Inherent:** L4 x I4 = 16 (High)  |  **Target residual:** 6 (Medium)
- **Controls:** CTL-14, CTL-15, CTL-29  |  **Validated in:** Module 06

The oracle stops updating and the last value keeps being used, so investors redeem or subscribe at a wrong price.

### TM-023 - Manipulated or erroneous valuation update

- **Component:** SVC-VALUATION  |  **Flows:** DF-07, DF-08  |  **Trust boundaries:** TB-06, TB-08
- **Assets:** A-VALUATION  |  **Impact:** Integrity
- **Inherent:** L3 x I5 = 15 (High)  |  **Target residual:** 4 (Low)
- **Controls:** CTL-14, CTL-15, CTL-03, CTL-29  |  **Validated in:** Module 06

A compromised oracle operator or bad source price pushes a NAV far outside plausible bounds (fat-finger, decimal error, malicious).

### TM-024 - Decimal or unit mismatch in valuation

- **Component:** CT-ORACLE-ADAPTER  |  **Flows:** DF-08  |  **Trust boundaries:** TB-04
- **Assets:** A-VALUATION, A-TOKEN-LEDGER  |  **Impact:** Integrity
- **Inherent:** L3 x I5 = 15 (High)  |  **Target residual:** 4 (Low)
- **Controls:** CTL-14, CTL-18  |  **Validated in:** Module 06

Price feeds with 8 decimals are combined with 18-decimal tokens without normalisation, mis-pricing by orders of magnitude.

### TM-026 - Redemption settled twice

- **Component:** CT-VAULT  |  **Flows:** DF-13  |  **Trust boundaries:** TB-07
- **Assets:** A-REDEMPTIONS, A-TOKEN-LEDGER  |  **Impact:** Integrity, Ownership records
- **Inherent:** L3 x I5 = 15 (High)  |  **Target residual:** 4 (Low)
- **Controls:** CTL-16, CTL-18, CTL-28  |  **Validated in:** Module 07

A redemption request is claimed or settled more than once (reentrancy, missing state transition, replayed off-chain approval), paying out assets twice.

### TM-027 - Share price manipulation through donation or rounding

- **Component:** CT-VAULT  |  **Flows:** DF-13  |  **Trust boundaries:** TB-07
- **Assets:** A-TOKEN-LEDGER  |  **Impact:** Integrity
- **Inherent:** L3 x I4 = 12 (High)  |  **Target residual:** 3 (Low)
- **Controls:** CTL-18, CTL-09  |  **Validated in:** Module 07

Classic ERC-4626 inflation attack or rounding in the wrong direction lets an attacker extract value from other depositors.

### TM-032 - Settlement acted on before source-chain finality

- **Component:** SVC-RELAYER  |  **Flows:** DF-15, DF-16  |  **Trust boundaries:** TB-09, TB-04
- **Assets:** A-XCHAIN-MESSAGES  |  **Impact:** Integrity, Ownership records
- **Inherent:** L2 x I5 = 10 (High)  |  **Target residual:** 4 (Low)
- **Controls:** CTL-20, CTL-38  |  **Validated in:** Module 08

A reorganisation removes the source lock after the destination mint, leaving supply on both chains.

### TM-040 - Compromised dependency, compiler or CI action

- **Component:** INF-CICD  |  **Flows:** DF-19  |  **Trust boundaries:** TB-11
- **Assets:** A-SOURCE-AND-PIPELINE, A-CONTRACT-AUTHORITY  |  **Impact:** Integrity, Confidentiality, Ownership records
- **Inherent:** L3 x I5 = 15 (High)  |  **Target residual:** 8 (Medium)
- **Controls:** CTL-32, CTL-31, CTL-27  |  **Validated in:** Module 10

A malicious package version, unpinned GitHub Action or tampered toolchain binary injects code into deployed contracts or services.

### TM-044 - On-chain balance diverges from legal ownership register

- **Component:** LEGAL-REGISTER  |  **Flows:** DF-20  |  **Trust boundaries:** TB-10
- **Assets:** A-LEGAL-ENTITLEMENT, A-TOKEN-LEDGER  |  **Impact:** Integrity, Ownership records
- **Inherent:** L3 x I5 = 15 (High)  |  **Target residual:** 8 (Medium)
- **Controls:** CTL-34, CTL-37, CTL-28, CTL-42  |  **Validated in:** Module 02

A court order, lost wallet or operational error changes entitlement off-chain but not on-chain (or vice versa), leaving two conflicting "truths".

### TM-047 - SQL injection or over-privileged database access

- **Component:** DS-POSTGRES  |  **Flows:** DF-18  |  **Trust boundaries:** TB-03
- **Assets:** A-INVESTOR-PII, A-APPROVAL-RECORDS  |  **Impact:** Confidentiality, Integrity
- **Inherent:** L3 x I5 = 15 (High)  |  **Target residual:** 4 (Low)
- **Controls:** CTL-23, CTL-22, CTL-26, CTL-29  |  **Validated in:** Module 09

Unparameterised queries or a superuser application role let an attacker read KYC data or alter approval records directly in the database.

## Repudiation (5)

### TM-006 - Overstated assurance from proof-of-reserve

- **Component:** CT-RESERVE  |  **Flows:** DF-06  |  **Trust boundaries:** TB-10
- **Assets:** A-RESERVE-ATTESTATION, A-LEGAL-ENTITLEMENT  |  **Impact:** Integrity, Ownership records
- **Inherent:** L4 x I3 = 12 (High)  |  **Target residual:** 6 (Medium)
- **Controls:** CTL-34, CTL-13, CTL-12  |  **Validated in:** Module 02

Stakeholders treat a Merkle attestation as proof of solvency, although it only proves inclusion in a dataset the custodian chose to publish; liabilities and encumbrances are not covered.

### TM-021 - Privileged action without attributable record

- **Component:** CT-GOVERNANCE  |  **Flows:** DF-14, DF-17  |  **Trust boundaries:** TB-02, TB-08
- **Assets:** A-AUDIT-LOGS, A-CONTRACT-AUTHORITY  |  **Impact:** Integrity
- **Inherent:** L3 x I3 = 9 (Medium)  |  **Target residual:** 3 (Low)
- **Controls:** CTL-28, CTL-02, CTL-29, CTL-41  |  **Validated in:** Module 05

Role grants, parameter changes or forced transfers happen through shared accounts or without events, so no one can be held accountable.

### TM-029 - Pending redemption requests not traceable

- **Component:** CT-VAULT  |  **Flows:** DF-13  |  **Trust boundaries:** TB-07
- **Assets:** A-REDEMPTIONS, A-AUDIT-LOGS  |  **Impact:** Integrity
- **Inherent:** L3 x I3 = 9 (Medium)  |  **Target residual:** 2 (Low)
- **Controls:** CTL-16, CTL-28  |  **Validated in:** Module 07

Requests lack unique identifiers and lifecycle events, so disputes about whether an investor asked to redeem cannot be resolved.

### TM-039 - Audit log tampering or deletion

- **Component:** SVC-AUDIT  |  **Flows:** DF-17  |  **Trust boundaries:** TB-03
- **Assets:** A-AUDIT-LOGS  |  **Impact:** Integrity
- **Inherent:** L3 x I4 = 12 (High)  |  **Target residual:** 3 (Low)
- **Controls:** CTL-28, CTL-29, CTL-40  |  **Validated in:** Module 10

An insider deletes or edits log entries to hide unauthorised issuance or data access.

### TM-041 - Undetected suspicious on-chain activity

- **Component:** SVC-MONITOR  |  **Flows:** DF-16  |  **Trust boundaries:** TB-04
- **Assets:** A-AUDIT-LOGS, A-TOKEN-LEDGER  |  **Impact:** Integrity, Availability
- **Inherent:** L4 x I4 = 16 (High)  |  **Target residual:** 6 (Medium)
- **Controls:** CTL-29, CTL-30, CTL-28, CTL-41  |  **Validated in:** Module 10

Unusual issuance, role changes or failed signature attempts are not alerted on, so incidents are discovered late.

## Information Disclosure (5)

### TM-011 - Personal data written on-chain

- **Component:** CT-IDENTITY-REGISTRY  |  **Flows:** DF-04  |  **Trust boundaries:** TB-04
- **Assets:** A-INVESTOR-PII  |  **Impact:** Confidentiality
- **Inherent:** L3 x I4 = 12 (High)  |  **Target residual:** 4 (Low)
- **Controls:** CTL-10, CTL-31  |  **Validated in:** Module 03

Names, dates of birth or document numbers (or unsalted hashes of them) are stored on an immutable public ledger and cannot be erased.

### TM-016 - Extraction of signing keys from the signer

- **Component:** SVC-SIGNER  |  **Flows:** DF-10  |  **Trust boundaries:** TB-05
- **Assets:** A-PRIVILEGED-KEYS  |  **Impact:** Confidentiality, Integrity, Ownership records
- **Inherent:** L3 x I5 = 15 (High)  |  **Target residual:** 8 (Medium)
- **Controls:** CTL-36, CTL-27, CTL-02, CTL-29, CTL-30  |  **Validated in:** Module 04

Keys stored in software (environment variables, files, memory dumps) are exfiltrated, giving the attacker every role the key holds.

### TM-034 - Broken object-level authorisation exposes another investor's holdings or KYC data

- **Component:** SVC-API  |  **Flows:** DF-01, DF-18  |  **Trust boundaries:** TB-01, TB-03
- **Assets:** A-INVESTOR-PII  |  **Impact:** Confidentiality
- **Inherent:** L4 x I4 = 16 (High)  |  **Target residual:** 3 (Low)
- **Controls:** CTL-22, CTL-26, CTL-28  |  **Validated in:** Module 09

Changing an identifier in the URL returns another investor's or another organisation's records (OWASP API1:2023).

### TM-038 - Secrets committed to the repository or leaked in logs

- **Component:** INF-CICD  |  **Flows:** DF-19  |  **Trust boundaries:** TB-11
- **Assets:** A-SECRETS-CONFIG, A-PRIVILEGED-KEYS  |  **Impact:** Confidentiality, Integrity
- **Inherent:** L4 x I5 = 20 (Critical)  |  **Target residual:** 4 (Low)
- **Controls:** CTL-27, CTL-26, CTL-31  |  **Validated in:** Module 10

Private keys, database passwords or API tokens are hardcoded, committed or printed, giving immediate privileged access.

### TM-046 - KYC documents exposed in transit or over-collected

- **Component:** SVC-KYC  |  **Flows:** DF-02  |  **Trust boundaries:** TB-01
- **Assets:** A-INVESTOR-PII  |  **Impact:** Confidentiality
- **Inherent:** L3 x I4 = 12 (High)  |  **Target residual:** 3 (Low)
- **Controls:** CTL-26, CTL-23, CTL-29  |  **Validated in:** Module 09

Identity documents are uploaded over weak channels, collected beyond what eligibility requires, or kept longer than needed, enlarging the impact of any breach.

## Denial of Service (6)

### TM-020 - Pause function abused or unavailable

- **Component:** CT-GOVERNANCE  |  **Flows:** DF-14  |  **Trust boundaries:** TB-08
- **Assets:** A-TOKEN-LEDGER, A-REDEMPTIONS  |  **Impact:** Availability
- **Inherent:** L3 x I4 = 12 (High)  |  **Target residual:** 6 (Medium)
- **Controls:** CTL-07, CTL-02, CTL-30  |  **Validated in:** Module 05

A compromised pauser freezes transfers and redemptions indefinitely, or the pause cannot be triggered quickly during an incident because it sits behind the timelock.

### TM-025 - Oracle unavailability halts operations without a safe state

- **Component:** CT-ORACLE-ADAPTER  |  **Flows:** DF-08  |  **Trust boundaries:** TB-04
- **Assets:** A-VALUATION, A-REDEMPTIONS  |  **Impact:** Availability, Integrity
- **Inherent:** L3 x I3 = 9 (Medium)  |  **Target residual:** 4 (Low)
- **Controls:** CTL-15, CTL-30  |  **Validated in:** Module 06

When valuation is missing the system either reverts unpredictably or, worse, continues with defaults, instead of entering a documented safe state.

### TM-028 - Redemption run exceeding available liquidity

- **Component:** CT-VAULT  |  **Flows:** DF-13  |  **Trust boundaries:** TB-07, TB-10
- **Assets:** A-REDEMPTIONS  |  **Impact:** Availability, Ownership records
- **Inherent:** L3 x I4 = 12 (High)  |  **Target residual:** 6 (Medium)
- **Controls:** CTL-17, CTL-16, CTL-29  |  **Validated in:** Module 07

Requests exceed the liquid portion of reserves; without caps and queuing the vault becomes insolvent for late redeemers.

### TM-033 - Partial DvP settlement leaves one leg executed

- **Component:** CT-SETTLEMENT  |  **Flows:** DF-15  |  **Trust boundaries:** TB-09
- **Assets:** A-XCHAIN-MESSAGES, A-TOKEN-LEDGER  |  **Impact:** Integrity, Availability, Ownership records
- **Inherent:** L3 x I4 = 12 (High)  |  **Target residual:** 6 (Medium)
- **Controls:** CTL-20, CTL-29, CTL-30, CTL-39  |  **Validated in:** Module 08

The asset leg settles but the payment leg fails (or vice versa) and the inconsistency is neither recorded nor reconciled.

### TM-037 - API resource exhaustion

- **Component:** SVC-API  |  **Flows:** DF-01  |  **Trust boundaries:** TB-01
- **Assets:** A-SESSION  |  **Impact:** Availability
- **Inherent:** L4 x I2 = 8 (Medium)  |  **Target residual:** 4 (Low)
- **Controls:** CTL-24, CTL-23  |  **Validated in:** Module 09

Unbounded requests or expensive queries degrade the investor portal and delay redemptions (OWASP API4:2023).

### TM-045 - Lost investor wallet strands entitlement

- **Component:** EXT-WALLET  |  **Flows:** DF-12  |  **Trust boundaries:** TB-07, TB-10
- **Assets:** A-INVESTOR-KEYS, A-TOKEN-LEDGER  |  **Impact:** Availability, Ownership records
- **Inherent:** L3 x I3 = 9 (Medium)  |  **Target residual:** 4 (Low)
- **Controls:** CTL-37, CTL-03, CTL-28  |  **Validated in:** Module 03

An investor loses their key; without a governed recovery process the tokens are frozen forever, or an ad-hoc recovery becomes an abuse path.

## Elevation of Privilege (8)

### TM-001 - Unauthorised minting through a compromised minter key

- **Component:** CT-TOKEN  |  **Flows:** DF-11  |  **Trust boundaries:** TB-05, TB-08
- **Assets:** A-TOKEN-LEDGER, A-PRIVILEGED-KEYS  |  **Impact:** Integrity, Ownership records
- **Inherent:** L3 x I5 = 15 (High)  |  **Target residual:** 4 (Low)
- **Controls:** CTL-36, CTL-03, CTL-11, CTL-29, CTL-07, CTL-41  |  **Validated in:** Module 05

An attacker who obtains the minter key mints tokens with no underlying bond, diluting all holders and breaking the 1:1 claim on reserves.

### TM-007 - Transfer to an unverified or ineligible investor

- **Component:** CT-COMPLIANCE  |  **Flows:** DF-12  |  **Trust boundaries:** TB-07
- **Assets:** A-TOKEN-LEDGER, A-KYC-CLAIMS  |  **Impact:** Integrity, Ownership records
- **Inherent:** L4 x I4 = 16 (High)  |  **Target residual:** 4 (Low)
- **Controls:** CTL-09, CTL-08, CTL-29  |  **Validated in:** Module 03

A holder sends restricted tokens to an address with no valid identity or from a prohibited jurisdiction because the receive-side check is missing or bypassable (e.g. via transferFrom, mint or vault share paths).

### TM-008 - Expired or revoked KYC claim still grants eligibility

- **Component:** CT-IDENTITY-REGISTRY  |  **Flows:** DF-04, DF-12  |  **Trust boundaries:** TB-07
- **Assets:** A-KYC-CLAIMS  |  **Impact:** Integrity
- **Inherent:** L4 x I3 = 12 (High)  |  **Target residual:** 3 (Low)
- **Controls:** CTL-08, CTL-09, CTL-29  |  **Validated in:** Module 03

Claims are checked for existence but not expiry or revocation, so an investor whose eligibility lapsed keeps receiving tokens.

### TM-015 - Insufficient or duplicate approvals counted as quorum

- **Component:** SVC-APPROVAL  |  **Flows:** DF-09  |  **Trust boundaries:** TB-02
- **Assets:** A-APPROVAL-RECORDS  |  **Impact:** Integrity
- **Inherent:** L3 x I4 = 12 (High)  |  **Target residual:** 3 (Low)
- **Controls:** CTL-03, CTL-02, CTL-28  |  **Validated in:** Module 04

The same approver is counted twice, the requester approves their own request, or a quorum threshold can be lowered by one person.

### TM-017 - Signer used as an oracle to sign arbitrary payloads

- **Component:** SVC-SIGNER  |  **Flows:** DF-10  |  **Trust boundaries:** TB-05
- **Assets:** A-PRIVILEGED-KEYS  |  **Impact:** Integrity, Ownership records
- **Inherent:** L3 x I5 = 15 (High)  |  **Target residual:** 4 (Low)
- **Controls:** CTL-36, CTL-05, CTL-03, CTL-28  |  **Validated in:** Module 04

Any internal service can ask the signer to sign anything, so compromise of one low-value service yields privileged transactions.

### TM-018 - Single administrator holds all roles

- **Component:** CT-GOVERNANCE  |  **Flows:** DF-14  |  **Trust boundaries:** TB-08
- **Assets:** A-CONTRACT-AUTHORITY  |  **Impact:** Integrity, Ownership records
- **Inherent:** L4 x I5 = 20 (Critical)  |  **Target residual:** 4 (Low)
- **Controls:** CTL-02, CTL-01, CTL-06, CTL-29  |  **Validated in:** Module 05

DEFAULT_ADMIN_ROLE (or one EOA) can grant itself minter, pauser and oracle roles, defeating separation of duties.

### TM-035 - Investor reaches administrative functions

- **Component:** SVC-API  |  **Flows:** DF-01, DF-09  |  **Trust boundaries:** TB-01, TB-02
- **Assets:** A-APPROVAL-RECORDS, A-CUSTODY-RECORDS  |  **Impact:** Integrity, Ownership records
- **Inherent:** L3 x I5 = 15 (High)  |  **Target residual:** 4 (Low)
- **Controls:** CTL-22, CTL-21, CTL-03, CTL-28, CTL-29  |  **Validated in:** Module 09

Admin endpoints rely on hidden UI rather than server-side checks, so an investor token can approve issuance or edit asset records (OWASP API5:2023).

### TM-043 - Lab code or keys used against a public network

- **Component:** INF-NODE  |  **Flows:** DF-19  |  **Trust boundaries:** TB-11
- **Assets:** A-PRIVILEGED-KEYS, A-SECRETS-CONFIG  |  **Impact:** Integrity, Confidentiality
- **Inherent:** L3 x I4 = 12 (High)  |  **Target residual:** 3 (Low)
- **Controls:** CTL-33, CTL-27, CTL-31  |  **Validated in:** Module 01

Unaudited lab contracts or well-known Anvil keys are deployed or used on a public chain, or tooling is pointed at real infrastructure.
